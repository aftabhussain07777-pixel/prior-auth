"""Tool layer for the prior-auth extractor.

Three tools, each with a JSON schema the model sees. The point of the tool
layer is that a field cannot be set without a span that actually exists in
the source document — the constraint is enforced in code, not in the prompt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Mock code tables. Real system would query a payer/coding API.
PROCEDURE_CODES: dict[str, str] = {
    "97151": "Behavior identification assessment",
    "97153": "Adaptive behavior treatment, technician",
    "97155": "Adaptive behavior treatment, protocol modification",
    "97156": "Family adaptive behavior guidance",
    "99213": "Office visit, established patient",
    "90837": "Psychotherapy, 60 minutes",
    "92507": "Speech/language treatment",
}

DIAGNOSIS_CODES: dict[str, str] = {
    "F84.0": "Autistic disorder",
    "F84.5": "Asperger syndrome",
    "F90.0": "ADHD, predominantly inattentive",
    "F41.1": "Generalized anxiety disorder",
    "F33.1": "Major depressive disorder, recurrent, moderate",
    "R62.50": "Unspecified lack of expected normal development",
}

REQUIRED_FIELDS = [
    "payer",
    "member_id",
    "procedure_code",
    "diagnosis_code",
    "service_date",
    "medical_necessity_quote",
]

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "set_field",
            "description": (
                "Record one extracted field. The span MUST be an exact substring "
                "of the source note or policy. If you cannot find an exact span, "
                "do not call this tool — call flag_missing instead."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "field": {"type": "string", "enum": REQUIRED_FIELDS},
                    "value": {"type": "string"},
                    "span": {"type": "string", "description": "exact substring from the source"},
                },
                "required": ["field", "value", "span"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_code",
            "description": "Validate a procedure (CPT) or diagnosis (ICD-10) code against the payer table.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "kind": {"type": "string", "enum": ["procedure", "diagnosis"]},
                },
                "required": ["code", "kind"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "flag_missing",
            "description": "Mark a required field as absent from the source. Never guess a value.",
            "parameters": {
                "type": "object",
                "properties": {
                    "field": {"type": "string", "enum": REQUIRED_FIELDS},
                    "reason": {"type": "string"},
                },
                "required": ["field", "reason"],
            },
        },
    },
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


@dataclass
class ToolState:
    fields: dict[str, dict[str, str]] = field(default_factory=dict)
    flagged: dict[str, str] = field(default_factory=dict)
    rejected: list[dict[str, str]] = field(default_factory=list)
    calls: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "fields": self.fields,
            "flagged": self.flagged,
            "rejected": self.rejected,
            "calls": self.calls,
        }


def dispatch(name: str, args: dict[str, Any], state: ToolState, source: str) -> dict[str, Any]:
    """Execute a tool call. Returns a JSON-able result the model sees."""
    state.calls.append({"tool": name, "args": args})

    if name == "set_field":
        f = args.get("field", "")
        v = (args.get("value") or "").strip()
        span = (args.get("span") or "").strip()
        if f not in REQUIRED_FIELDS:
            return {"ok": False, "error": f"unknown field {f!r}"}
        if not v:
            return {"ok": False, "error": "empty value"}
        if not span or _norm(span) not in _norm(source):
            state.rejected.append({"field": f, "reason": "span_not_in_source", "span": span})
            return {
                "ok": False,
                "error": "span is not an exact substring of the source. Find the literal text or call flag_missing.",
            }
        state.fields[f] = {"value": v, "span": span}
        return {"ok": True, "field": f}

    if name == "lookup_code":
        code = (args.get("code") or "").strip().upper()
        kind = args.get("kind")
        table = PROCEDURE_CODES if kind == "procedure" else DIAGNOSIS_CODES
        if code in table:
            return {"ok": True, "code": code, "description": table[code]}
        return {"ok": False, "code": code, "error": f"{code} not in payer {kind} table"}

    if name == "flag_missing":
        f = args.get("field", "")
        state.flagged[f] = args.get("reason", "not found in source")
        return {"ok": True, "flagged": f}

    return {"ok": False, "error": f"unknown tool {name!r}"}