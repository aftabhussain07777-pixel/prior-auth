from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from .agent import run_case  # noqa: E402
from .evals.grade import grade  # noqa: E402
from .llm import LLM, LLMError  # noqa: E402
from .store import get_run, init, recent_runs, save_run  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web" / "index.html"
CASES = ROOT / "api" / "evals" / "cases.jsonl"
EVAL_SUMMARY = ROOT / "api" / "evals" / "latest.json"

app = FastAPI(title="prior-auth-extractor", version="0.1.0")
init()


def load_cases() -> list[dict[str, Any]]:
    if not CASES.exists():
        return []
    return [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]


class RunRequest(BaseModel):
    case_id: str


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "cases": len(load_cases()), "service": "prior-auth-extractor"}


@app.get("/api/cases")
def cases() -> list[dict[str, Any]]:
    return [
        {
            "id": c["id"],
            "kind": c["kind"],
            "note": c["note"],
            "policy": c["policy"],
            "expected_fields": sorted(c["expected"].get("fields", {}).keys()),
        }
        for c in load_cases()
    ]


@app.post("/api/run")
async def run(req: RunRequest) -> JSONResponse:
    case = next((c for c in load_cases() if c["id"] == req.case_id), None)
    if not case:
        raise HTTPException(404, f"unknown case {req.case_id}")

    try:
        trace = await run_case(case, LLM())
    except LLMError as e:
        raise HTTPException(502, f"model error: {e}") from e

    trace["run_id"] = uuid.uuid4().hex[:12]
    result = grade(case, trace)
    trace["grade"] = result
    save_run(trace, passed=result["passed"])
    return JSONResponse(trace)


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str) -> dict[str, Any]:
    t = get_run(run_id)
    if not t:
        raise HTTPException(404, "run not found")
    return t


@app.get("/api/recent")
def recent() -> list[dict[str, Any]]:
    return recent_runs(10)


@app.get("/api/evals")
def evals() -> dict[str, Any]:
    if not EVAL_SUMMARY.exists():
        return {"available": False}
    data = json.loads(EVAL_SUMMARY.read_text(encoding="utf-8"))
    data.pop("results", None)  # keep the payload small
    return {"available": True, **data}


@app.get("/")
def index() -> FileResponse:
    if not WEB.exists():
        raise HTTPException(500, "web/index.html missing")
    return FileResponse(WEB)