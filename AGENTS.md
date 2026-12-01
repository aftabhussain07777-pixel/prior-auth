# AGENTS.md — prior-auth-extractor

Project instructions for any coding agent working in this repo.

## What this is

A single-task extraction agent: given a synthetic clinical note + payer policy,
extract six prior-authorization fields, each backed by a span that exists in the
source. It is a portfolio artifact, not a product. Keep it small.

## Commands

```bash
python -m api.evals.build_cases      # regenerate the 23-case eval set
python -m api.evals.run              # 1 run per case -> api/evals/latest.json
python -m api.evals.run --repeat 3   # variance run
uvicorn api.main:app --reload --port 8000   # local UI
```

## Non-negotiable invariants

1. **Span enforcement lives in code, not the prompt.** `set_field` must reject any
   span that is not a literal substring of the source. Never relax this to make an
   eval pass — a failing eval is data, a weakened check is a lie.
2. **No invented values.** A missing field is flagged, never guessed.
3. **No PHI in logs or storage.** Everything written by `store.py` passes through
   `redact.py`. If you add a write path, add redaction.
4. **Numbers in README.md come from `api/evals/latest.json`.** Never hand-write a
   pass rate, latency or cost.

## Layout

```
api/llm.py        OpenRouter client, retry/backoff, usage accounting
api/agent.py      turn loop + verifier subagent
api/tools.py      set_field / lookup_code / flag_missing + span check
api/redact.py     PHI redaction (pre-storage hook)
api/store.py      sqlite runs + audit
api/evals/        case builder, grader, taxonomy, runner
web/index.html    single page, no build step
```

## Definition of done

- `python -m api.evals.run` completes and writes `latest.json`
- the UI runs a case end-to-end and shows fields, spans, flags, cost
- `README.md` numbers match `latest.json`

## Style

- Python 3.11+, type hints, no frameworks beyond FastAPI/httpx.
- Prefer explicit code over clever code; this is read by hiring managers.
- Keep the single-file UI dependency-free.