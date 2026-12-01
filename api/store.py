"""SQLite persistence. Stores redacted traces only."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import time
import uuid
from typing import Any

# Container hosts (HF Spaces, Render) may run as a non-root user, so never
# default to a path next to the code. /tmp is writable everywhere.
DB_PATH = os.getenv("DB_PATH") or os.path.join(tempfile.gettempdir(), "prior_auth.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  case_id TEXT,
  model TEXT,
  passed INTEGER,
  payload TEXT,
  created_at INTEGER
);
CREATE TABLE IF NOT EXISTS audit (
  id TEXT PRIMARY KEY,
  event TEXT,
  detail TEXT,
  created_at INTEGER
);
"""


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init() -> None:
    with _conn() as c:
        c.executescript(SCHEMA)


def save_run(trace: dict[str, Any], passed: bool | None = None) -> str:
    run_id = trace.get("run_id") or uuid.uuid4().hex[:12]
    trace["run_id"] = run_id
    with _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO runs (run_id, case_id, model, passed, payload, created_at) VALUES (?,?,?,?,?,?)",
            (
                run_id,
                trace.get("case_id"),
                trace.get("model"),
                None if passed is None else int(passed),
                json.dumps(trace),
                int(time.time()),
            ),
        )
        c.execute(
            "INSERT INTO audit (id, event, detail, created_at) VALUES (?,?,?,?)",
            (uuid.uuid4().hex, "run.saved", run_id, int(time.time())),
        )
    return run_id


def get_run(run_id: str) -> dict[str, Any] | None:
    with _conn() as c:
        row = c.execute("SELECT payload FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return json.loads(row["payload"]) if row else None


def recent_runs(limit: int = 10) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT run_id, case_id, passed, created_at FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def audit_tail(limit: int = 20) -> list[dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT event, detail, created_at FROM audit ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]