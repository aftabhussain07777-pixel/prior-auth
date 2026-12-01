"""PHI redaction.

Runs before anything is written to a log, the DB, or a trace response.
We keep the redaction deliberately blunt: identifiers are replaced, clinical
text is kept (the extraction needs it). Anything that looks like a direct
identifier never reaches storage.
"""
from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("MEMBER_ID", re.compile(r"\b(?:[A-Z]{2,4}[- ]?)?\d{8,12}\b")),
    ("MRN", re.compile(r"\bMRN[:\s#-]*[A-Z0-9-]{4,}\b", re.IGNORECASE)),
    ("PHONE", re.compile(r"\b\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("DOB", re.compile(r"\b(?:DOB|date of birth)[:\s]*\d{1,2}/\d{1,2}/\d{2,4}\b", re.IGNORECASE)),
    ("ZIP", re.compile(r"\b(?:ZIP|postal code)[:\s#]*\d{5}(?:-\d{4})?\b", re.IGNORECASE)),
]


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Return (redacted_text, counts_by_kind)."""
    counts: dict[str, int] = {}
    out = text
    for kind, pat in PATTERNS:
        out, n = pat.subn(f"[REDACTED:{kind}]", out)
        if n:
            counts[kind] = counts.get(kind, 0) + n
    return out, counts


def redact_obj(value):
    """Recursively redact strings inside a JSON-able structure."""
    if isinstance(value, str):
        return redact(value)[0]
    if isinstance(value, list):
        return [redact_obj(v) for v in value]
    if isinstance(value, dict):
        return {k: redact_obj(v) for k, v in value.items()}
    return value