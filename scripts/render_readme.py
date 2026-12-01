"""Fill the README EVAL block from api/evals/latest.json.

Numbers in the README are generated, never hand-written.

  python scripts/render_readme.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "api" / "evals" / "latest.json"
README = ROOT / "README.md"


def build_block(s: dict) -> str:
    concluded = s["conclusive"]
    passed = s["passed"]
    pct = (passed / concluded * 100) if concluded else 0.0
    infra = s.get("inconclusive_reasons") or {}
    infra_line = ", ".join(f"{k} {v}" for k, v in infra.items()) or "none"
    fails = s.get("failures") or {}
    fail_line = ", ".join(f"{k} {v}" for k, v in fails.items()) or "none"

    return f"""<!-- EVAL:START -->
**{passed}/{concluded} conclusive runs passed ({pct:.1f}%)**

| metric | value |
|---|---|
| model | `{s['model']}` |
| cases | {s['cases']} |
| conclusive runs | {concluded} / {s['runs']} |
| inconclusive (infra) | {s.get('inconclusive', 0)} — {infra_line} |
| **pass@1** | **{passed}/{concluded} ({pct:.1f}%)** |
| latency p50 | {s['latency_p50_ms']} ms |
| tokens | {s['tokens_in']:,} in / {s['tokens_out']:,} out |
| cost | ${s['cost_usd_actual']:.6f} actual · ${s['cost_usd_parity']:.4f} at paid parity (estimate) |
| model failures | {fail_line} |

Inconclusive runs are excluded from the pass rate on purpose: a provider 429 is
not evidence about model quality. They are reported, not hidden.
<!-- EVAL:END -->"""


def main() -> None:
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    block = build_block(summary)
    text = README.read_text(encoding="utf-8")
    new = re.sub(r"<!-- EVAL:START -->.*?<!-- EVAL:END -->", block, text, flags=re.S)
    README.write_text(new, encoding="utf-8")
    print(f"README updated from {SUMMARY.name}: {summary['passed']}/{summary['conclusive']} conclusive")


if __name__ == "__main__":
    main()