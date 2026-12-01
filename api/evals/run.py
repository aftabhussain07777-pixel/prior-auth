"""Eval runner.

  python -m api.evals.run                    # 1 run per case
  python -m api.evals.run --repeat 3         # variance run
  python -m api.evals.run --delay 2.0        # spacing for free-tier rate limits

Infrastructure failures (429, timeouts, API errors) are reported as
**inconclusive** and excluded from the pass-rate denominator. A rate limit is
not evidence about model quality.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from pathlib import Path

from ..agent import run_case
from ..llm import LLM
from .grade import grade
from .taxonomy import INFRA_FAILURES, tally

HERE = Path(__file__).parent
CASES = HERE / "cases.jsonl"
OUT = HERE / "latest.json"


def load_cases() -> list[dict]:
    return [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]


async def main(repeat: int, delay: float) -> None:
    cases = load_cases()
    llm = LLM()
    results = []

    for case in cases:
        for r in range(repeat):
            try:
                trace = await run_case(case, llm)
            except Exception as e:  # noqa: BLE001 — a crashed run is a data point
                trace = {
                    "case_id": case["id"],
                    "fields": {},
                    "flagged": {},
                    "error": f"crash: {e}",
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0},
                    "latency_ms": 0,
                    "turns": 0,
                }
            g = grade(case, trace)
            results.append(
                {
                    "case_id": case["id"],
                    "kind": case["kind"],
                    "run": r + 1,
                    "passed": g["passed"],
                    "conclusive": g["conclusive"],
                    "error_kind": g.get("error_kind"),
                    "failures": g["failures"],
                    "latency_ms": trace.get("latency_ms", 0),
                    "usage": trace.get("usage", {}),
                    "parity_cost_usd": trace.get("parity_cost_usd", 0.0),
                    "turns": trace.get("turns", 0),
                    "flagged": list((trace.get("flagged") or {}).keys()),
                }
            )
            if g["conclusive"]:
                status = "PASS" if g["passed"] else "FAIL"
                kinds = ",".join(f["kind"] for f in g["failures"]) or "-"
            else:
                status = "SKIP"
                kinds = f"inconclusive:{g.get('error_kind')}"
            print(f"  {case['id']}  run {r + 1}  {status}  {kinds}")
            if delay:
                await asyncio.sleep(delay)

    conclusive = [x for x in results if x["conclusive"]]
    passed = sum(1 for x in conclusive if x["passed"])
    inconclusive = [x for x in results if not x["conclusive"]]
    latencies = [x["latency_ms"] for x in conclusive if x["latency_ms"]]
    model_failures = {k: v for k, v in tally(results).items() if k not in INFRA_FAILURES}

    summary = {
        "model": llm.model,
        "cases": len(cases),
        "repeat": repeat,
        "runs": len(results),
        "conclusive": len(conclusive),
        "passed": passed,
        "pass_rate": round(passed / len(conclusive), 4) if conclusive else 0.0,
        "pass_rate_all_runs": round(passed / len(results), 4) if results else 0.0,
        "inconclusive": len(inconclusive),
        "inconclusive_reasons": tally([x for x in results if not x["conclusive"]]),
        "latency_p50_ms": int(statistics.median(latencies)) if latencies else 0,
        "tokens_in": sum(x["usage"].get("prompt_tokens", 0) for x in conclusive),
        "tokens_out": sum(x["usage"].get("completion_tokens", 0) for x in conclusive),
        "cost_usd_actual": round(sum(x["usage"].get("cost_usd", 0.0) for x in conclusive), 6),
        "cost_usd_parity": round(sum(x["parity_cost_usd"] for x in conclusive), 6),
        "failures": model_failures,
        "results": results,
    }
    OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n" + "=" * 60)
    print(f"model         {summary['model']}")
    print(f"pass@1        {passed}/{len(conclusive)} conclusive "
          f"({summary['pass_rate'] * 100:.1f}%)")
    if inconclusive:
        print(f"inconclusive  {len(inconclusive)}  {summary['inconclusive_reasons']}")
    print(f"latency p50   {summary['latency_p50_ms']} ms")
    print(f"tokens        {summary['tokens_in']} in / {summary['tokens_out']} out")
    print(f"cost          ${summary['cost_usd_actual']:.6f} actual (free tier)")
    print(f"              ${summary['cost_usd_parity']:.4f} at paid parity (estimate)")
    print(f"model fails   {model_failures or 'none'}")
    print("=" * 60)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--delay", type=float, default=1.5)
    args = ap.parse_args()
    asyncio.run(main(max(1, args.repeat), max(0.0, args.delay)))