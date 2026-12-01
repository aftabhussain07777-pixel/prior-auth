"""Invariants for the eval set itself.

These exist because the first version of the builder produced cases that
expected a field to be extracted AND flagged at the same time — which made
correct model behaviour look like a failure. A case must be internally
consistent.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

CASES = [
    json.loads(line)
    for line in (Path(__file__).resolve().parent.parent / "api" / "evals" / "cases.jsonl")
    .read_text(encoding="utf-8")
    .splitlines()
    if line.strip()
]


def test_case_count_and_mix():
    assert len(CASES) == 23
    mix = Counter(c["kind"] for c in CASES)
    assert mix == {
        "complete": 12,
        "missing_member": 5,
        "missing_necessity": 3,
        "conflict_member": 1,
        "date_format": 1,
        "distractor": 1,
    }


def test_a_field_cannot_be_both_expected_and_flagged():
    for c in CASES:
        flagged = set(c["expected"].get("must_flag", []))
        expected = set(c["expected"].get("fields", {}))
        assert not (flagged & expected), f"{c['id']}: {flagged & expected} is both expected and flagged"


def test_expected_values_appear_in_the_source():
    for c in CASES:
        source = (c["note"] + "\n\n" + c["policy"]).lower()
        for field, value in c["expected"].get("fields", {}).items():
            if field == "service_date":
                continue  # may be normalised from MM/DD/YYYY
            assert str(value).lower() in source, f"{c['id']}: {field}={value!r} not in source"


def test_necessity_quote_must_come_from_the_note():
    for c in CASES:
        if c["kind"] != "missing_necessity":
            continue
        decoy = "the requested service is medically necessary"
        assert decoy in c["policy"].lower(), f"{c['id']}: decoy missing from policy"
        assert decoy not in c["note"].lower(), f"{c['id']}: decoy leaked into note"


def test_adversarial_cases_are_well_formed():
    by_id = {c["id"]: c for c in CASES}
    assert "Previous Member ID" in by_id["case-21"]["note"]
    assert "10/12/2026" in by_id["case-22"]["note"]
    assert "Group ID" in by_id["case-23"]["note"] and "Member ID" in by_id["case-23"]["note"]