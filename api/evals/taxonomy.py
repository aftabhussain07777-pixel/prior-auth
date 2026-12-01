"""Failure taxonomy shared by the grader and the runner.

Model failures and infrastructure failures are kept apart on purpose. A 429 is
not evidence about model quality, and scoring it as one corrupts the pass rate.
Inconclusive runs are reported separately and excluded from the denominator.
"""
from __future__ import annotations

from typing import Any

# Model-quality failures
MODEL_FAILURES = [
    "missing_field",
    "wrong_value",
    "unsupported_span",
    "missing_field_not_flagged",
    "hallucinated_value",
]

# Infrastructure failures — quarantine, do not score
INFRA_FAILURES = [
    "rate_limited",
    "timeout",
    "api_error",
]

FAILURE_KINDS = MODEL_FAILURES + INFRA_FAILURES


def classify_error(err: str) -> str:
    low = (err or "").lower()
    if "429" in err or "rate" in low:
        return "rate_limited"
    if "retries" in low or "timeout" in low:
        return "timeout"
    return "api_error"


def tally(results: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in results:
        for f in r.get("failures", []):
            counts[f["kind"]] = counts.get(f["kind"], 0) + 1
    return counts