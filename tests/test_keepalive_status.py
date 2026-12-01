"""Tests for the keepalive monitor.

The monitor's one job is to tell you whether pings are landing *before* Render's
15-minute sleep timer. These tests pin that arithmetic, including the warning
path, so a future refactor cannot silently stop reporting missed windows.
"""
from __future__ import annotations

from scripts import keepalive_status as ks

GOOD = """2026-12-01T17:03:58Z keepalive started url=https://prior-auth.onrender.com/api/health interval=600s
2026-12-01T17:04:01Z UP status=200 3.04s
2026-12-01T17:14:02Z UP status=200 0.41s
2026-12-01T17:24:03Z DOWN status=502 90.00s failures=1
"""

GAP = """2026-12-01T17:04:00Z UP status=200 0.4s
2026-12-01T17:24:00Z UP status=200 0.4s
"""


def _log(tmp_path, text: str):
    p = tmp_path / "keepalive.log"
    p.write_text(text, encoding="utf-8")
    return p


def test_parse_classifies_events(tmp_path, monkeypatch):
    monkeypatch.setattr(ks, "LOG", _log(tmp_path, GOOD))
    entries = ks.parse()
    assert [e["status"] for e in entries] == ["INFO", "UP", "UP", "DOWN"]


def test_parse_ignores_unparseable_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(ks, "LOG", _log(tmp_path, GOOD + "Traceback (most recent call last):\n"))
    assert len(ks.parse()) == 4


def test_missing_log_is_empty_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(ks, "LOG", tmp_path / "nope.log")
    assert ks.parse() == []


def test_report_counts_and_does_not_warn_on_10min_cadence(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ks, "LOG", _log(tmp_path, GOOD))
    ks.report()
    out = capsys.readouterr().out
    assert "pings      3  (up 2, down 1)" in out
    assert "gap        min 601s / max 601s" in out
    assert "WARNING" not in out


def test_report_warns_when_a_gap_reaches_the_sleep_threshold(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ks, "LOG", _log(tmp_path, GAP))
    ks.report()
    out = capsys.readouterr().out
    assert "gap        min 1200s / max 1200s" in out
    assert "WARNING" in out
    assert "15-min sleep threshold" in out


def test_first_ping_reports_no_gap_yet(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        ks, "LOG", _log(tmp_path, "2026-12-01T17:04:01Z UP status=200 3.04s\n")
    )
    ks.report()
    out = capsys.readouterr().out
    assert "pings      1  (up 1, down 0)" in out
    assert "\ngap " not in out  # guard against the tmp path containing "gap"