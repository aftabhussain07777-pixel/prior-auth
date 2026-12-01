"""Unit tests for the two invariants that matter:

1. a field cannot be set without a span that exists in the source
2. redaction removes identifiers but never clinical codes
"""
from __future__ import annotations

from api.redact import redact
from api.tools import ToolState, dispatch


def test_span_must_exist():
    state = ToolState()
    src = "Payer: Aetna\nMember ID: AET123456789"
    r = dispatch("set_field", {"field": "payer", "value": "Aetna", "span": "Aetna"}, state, src)
    assert r["ok"] is True
    assert state.fields["payer"]["value"] == "Aetna"


def test_span_not_in_source_is_rejected():
    state = ToolState()
    src = "Payer: Aetna"
    r = dispatch("set_field", {"field": "payer", "value": "Cigna", "span": "Cigna"}, state, src)
    assert r["ok"] is False
    assert "payer" not in state.fields
    assert state.rejected and state.rejected[0]["reason"] == "span_not_in_source"


def test_empty_value_rejected():
    state = ToolState()
    r = dispatch("set_field", {"field": "payer", "value": "", "span": "Aetna"}, state, "Aetna")
    assert r["ok"] is False


def test_flag_missing_records_field():
    state = ToolState()
    dispatch("flag_missing", {"field": "member_id", "reason": "not in source"}, state, "")
    assert state.flagged["member_id"] == "not in source"


def test_code_lookup():
    state = ToolState()
    assert dispatch("lookup_code", {"code": "97151", "kind": "procedure"}, state, "")["ok"] is True
    assert dispatch("lookup_code", {"code": "99999", "kind": "procedure"}, state, "")["ok"] is False
    assert dispatch("lookup_code", {"code": "F84.0", "kind": "diagnosis"}, state, "")["ok"] is True


def test_redaction_removes_identifiers_but_keeps_cpt_codes():
    text = "Member ID: AET123456789 phone 555-123-4567 CPT 97151 DOB: 03/14/2015"
    out, counts = redact(text)
    assert "AET123456789" not in out
    assert "555-123-4567" not in out
    assert "03/14/2015" not in out
    assert "97151" in out, "CPT codes must survive redaction"
    assert counts.get("MEMBER_ID") == 1