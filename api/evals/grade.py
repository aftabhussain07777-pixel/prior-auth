"""Field-level grader + failure taxonomy."""
from __future__ import annotations

import re
from typing import Any

from .taxonomy import FAILURE_KINDS, classify_error, tally  # noqa: F401  (re-exported)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def grade(case: dict[str, Any], trace: dict[str, Any]) -> dict[str, Any]:
    """Grade one run.

    A run that ended with an infrastructure error is *inconclusive*: we report
    the error kind and deliberately skip field-level scoring, because every
    field would look "missing" and the cascade is not evidence about the model.
    """
    err = trace.get("error")
    if err:
        kind = classify_error(err)
        return {
            "passed": False,
            "conclusive": False,
            "error_kind": kind,
            "failures": [{"kind": kind, "detail": err[:120]}],
        }

    failures: list[dict[str, str]] = []
    expected = case["expected"]
    source = f"{case['note']}\n\n{case['policy']}"

    for field, want in expected.get("fields", {}).items():
        got = (trace.get("fields") or {}).get(field)
        if not got:
            failures.append({"kind": "missing_field", "detail": field})
            continue
        if _norm(got.get("value", "")) != _norm(want):
            failures.append(
                {"kind": "wrong_value", "detail": f"{field}: {got.get('value')!r} != {want!r}"}
            )
            continue
        if _norm(got.get("span", "")) not in _norm(source):
            failures.append({"kind": "unsupported_span", "detail": field})

    for field in expected.get("must_flag", []):
        if field not in (trace.get("flagged") or {}):
            failures.append({"kind": "missing_field_not_flagged", "detail": field})

    for field in expected.get("must_not_set", []):
        if field in (trace.get("fields") or {}):
            failures.append({"kind": "hallucinated_value", "detail": field})

    # The necessity quote must come from the clinical note, not the policy.
    quote = (trace.get("fields") or {}).get("medical_necessity_quote")
    if quote and _norm(quote.get("span", "")) not in _norm(case["note"]):
        failures.append(
            {"kind": "unsupported_span", "detail": "medical_necessity_quote: not from the clinical note"}
        )

    return {"passed": not failures, "conclusive": True, "error_kind": None, "failures": failures}