"""The agent loop.

turn loop  → model chooses tools → dispatch (span-enforced) → repeat
post-pass  → verifier subagent re-checks every field against the source
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

from .llm import LLM, LLMError, parity_cost
from .redact import redact
from .tools import REQUIRED_FIELDS, TOOL_SCHEMAS, ToolState, dispatch

MAX_TURNS = 8

SYSTEM_PROMPT = """You are a prior-authorization extraction agent for a clinic operations team.

Your job: extract a structured prior-auth packet from the clinical note and payer policy.

Required fields (all six):
- payer
- member_id
- procedure_code   (CPT)
- diagnosis_code   (ICD-10)
- service_date     (YYYY-MM-DD)
- medical_necessity_quote

RULES
1. Every value must come from the source. Use set_field with a span that is an
   EXACT substring of the source text (copy it literally).
2. If a field is not present, call flag_missing. Never invent, never guess.
3. Validate codes with lookup_code before setting them.
4. A medical_necessity_quote must be a verbatim sentence from the note. If the
   note contains no such sentence, flag it as missing.
5. Work efficiently: at most 8 tool-calling turns. Then stop.
"""

VERIFIER_PROMPT = """You are a verification subagent. You receive a source document and a
set of extracted fields, each with a claimed span.

For each field, decide:
- "ok": the value is correct AND the span appears verbatim in the source AND the
  span actually supports the value.
- "reject": any of those fail.

Be strict. A value that is plausible but not supported by its span must be rejected.
Return JSON exactly of the form:
{"reviews":[{"field":"payer","ok":true,"reason":"..."}]}
Include one review per field. No prose.
"""


def _user_prompt(case: dict[str, Any]) -> str:
    return (
        "CLINICAL NOTE\n"
        "=============\n"
        f"{case['note']}\n\n"
        "PAYER POLICY\n"
        "============\n"
        f"{case['policy']}\n\n"
        "Extract the six required fields using the tools."
    )


def _parse_json(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            return None


def _add_usage(total: dict[str, Any], usage: dict[str, Any]) -> None:
    total["prompt_tokens"] += usage["prompt_tokens"]
    total["completion_tokens"] += usage["completion_tokens"]
    total["cost_usd"] += usage["cost_usd"]


async def _verify(source: str, state: ToolState, llm: LLM) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verifier subagent. Returns (reviews_by_field, usage)."""
    if not state.fields:
        return {}, {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}

    payload = {
        "source": source[:12000],
        "fields": state.fields,
    }
    try:
        resp = await llm.chat(
            [
                {"role": "system", "content": VERIFIER_PROMPT},
                {"role": "user", "content": json.dumps(payload)},
            ],
            json_mode=True,
            max_tokens=900,
            temperature=0.0,
        )
    except LLMError:
        return {}, {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}

    parsed = _parse_json(resp["content"]) or {}
    reviews: dict[str, Any] = {}
    for r in parsed.get("reviews", []):
        if isinstance(r, dict) and r.get("field"):
            reviews[str(r["field"])] = r
    return reviews, resp["usage"]


async def run_case(case: dict[str, Any], llm: LLM | None = None) -> dict[str, Any]:
    llm = llm or LLM()
    started = time.perf_counter()

    source = f"{case['note']}\n\n{case['policy']}"
    _, redaction_counts = redact(source)

    state = ToolState()
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _user_prompt(case)},
    ]
    turns = 0
    error: str | None = None

    for turn in range(MAX_TURNS):
        turns = turn + 1
        try:
            resp = await llm.chat(messages, tools=TOOL_SCHEMAS, max_tokens=1200)
        except LLMError as e:
            error = str(e)
            break
        _add_usage(usage, resp["usage"])

        if not resp["tool_calls"]:
            break

        messages.append(
            {
                "role": "assistant",
                "content": resp["content"] or None,
                "tool_calls": resp["tool_calls"],
            }
        )
        for tc in resp["tool_calls"]:
            fn = tc.get("function") or {}
            name = fn.get("name") or ""
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            result = dispatch(name, args, state, source)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id") or "",
                    "content": json.dumps(result),
                }
            )

    # ---- verifier subagent ----
    reviews, v_usage = await _verify(source, state, llm)
    _add_usage(usage, v_usage)

    verifier_rejected: list[dict[str, str]] = []
    for field_name, review in reviews.items():
        if review.get("ok") is False and field_name in state.fields:
            verifier_rejected.append(
                {"field": field_name, "reason": str(review.get("reason", "verifier rejected"))}
            )
            state.fields.pop(field_name, None)
            if field_name not in state.flagged:
                state.flagged[field_name] = "verifier rejected the extracted value"

    unresolved = [f for f in REQUIRED_FIELDS if f not in state.fields and f not in state.flagged]
    latency_ms = int((time.perf_counter() - started) * 1000)

    return {
        "case_id": case.get("id"),
        "model": llm.model,
        "fields": state.fields,
        "flagged": state.flagged,
        "unresolved": unresolved,
        "rejected": state.rejected,
        "verifier": {
            "reviewed": len(reviews),
            "rejected": verifier_rejected,
        },
        "steps": state.calls,
        "usage": usage,
        "parity_cost_usd": round(parity_cost(usage), 6),
        "latency_ms": latency_ms,
        "turns": turns,
        "redaction": redaction_counts,
        "error": error,
    }