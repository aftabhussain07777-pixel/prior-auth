# prior-auth-extractor

A single-task extraction agent: given a synthetic clinical note and a payer policy,
it extracts six prior-authorization fields — and **every value must be backed by a
span that literally exists in the source**. Missing fields are flagged, never
guessed. A verifier subagent re-checks every field before the response is returned.

> **Live demo: https://prior-auth.onrender.com** · Model: `baidu/ernie-5.5-flash-preview:free` via OpenRouter

---

## Why this exists

Most "AI demo" projects are a prompt and a chat bubble. This one is built around the
parts that decide whether an agent survives contact with production:

| Capability | Where it lives |
|---|---|
| tool-calling loop | `api/agent.py` |
| tools with enforced preconditions | `api/tools.py` — `set_field` rejects any span not in the source |
| verifier subagent | `api/agent.py` — second model pass rejects unsupported fields |
| PHI redaction hook | `api/redact.py` — runs before any log or DB write |
| audit trail | `api/store.py` — every run persisted, redacted |
| evals + failure taxonomy | `api/evals/` — 23 cases, binary pass criteria |
| project instructions | `AGENTS.md` |
| cost + latency accounting | every response carries tokens, cost, ms |

The constraint is deliberate: the model cannot hallucinate a field into existence,
because the tool layer won't accept a value without a real source span.

---

## Eval results

<!-- EVAL:START -->
**22/23 conclusive runs passed (95.7%)**

| metric | value |
|---|---|
| model | `baidu/ernie-5.5-flash-preview:free` |
| cases | 23 |
| conclusive runs | 23 / 23 |
| inconclusive (infra) | 0 — none |
| **pass@1** | **22/23 (95.7%)** |
| latency p50 | 17909 ms |
| tokens | 83,971 in / 36,058 out |
| cost | $0.000000 actual · $0.0342 at paid parity (estimate) |
| model failures | missing_field_not_flagged 1, hallucinated_value 1, unsupported_span 1 |

Inconclusive runs are excluded from the pass rate on purpose: a provider 429 is
not evidence about model quality. They are reported, not hidden.
<!-- EVAL:END -->

### The one failure, explained

`case-19` is the policy-decoy case: the clinical note has no medical-necessity
statement, but the **payer policy** contains a plausible one. The model used the
policy sentence as if it were the note's evidence. Three checks caught it at once
— `hallucinated_value`, `unsupported_span`, `missing_field_not_flagged`.

That is the failure that matters in prior auth: evidence must come from the
clinical note, not the policy. The span check caught it; the model did not.

### Case mix

| Kind | Count | Correct behaviour |
|---|---:|---|
| complete | 12 | extract all six fields |
| missing member ID | 5 | flag `member_id`, do not invent |
| missing necessity + policy decoy | 3 | flag it; the quote must come from the **note**, never the policy |
| conflicting member IDs | 1 | pick the current ID, ignore "Previous" |
| non-ISO date | 1 | normalise `MM/DD/YYYY` → `YYYY-MM-DD` |
| distractor identifiers | 1 | ignore group/claim IDs around the real member ID |

### Failure taxonomy

**Model failures:** `missing_field` · `wrong_value` · `unsupported_span` ·
`missing_field_not_flagged` · `hallucinated_value`

**Infrastructure (quarantined, excluded from pass rate):** `rate_limited` ·
`timeout` · `api_error`

---

## Run locally

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env          # add OPENROUTER_API_KEY

python -m api.evals.build_cases      # regenerate the 23 cases
python -m api.evals.run              # eval -> api/evals/latest.json
uvicorn api.main:app --reload --port 8000
# open http://localhost:8000
```

## Deploy

Free, no credit card: push to GitHub, then Render → New → Blueprint → select the
repo. `render.yaml` is read automatically; set `OPENROUTER_API_KEY` when prompted.

```
https://prior-auth.onrender.com
```

Free instances sleep after 15 minutes idle and cold-start in ~50s.
Full steps in [DEPLOY.md](DEPLOY.md).

<details>
<summary>Container build (any Docker host)</summary>

```bash
docker build -t prior-auth .
docker run -p 8080:7860 -e OPENROUTER_API_KEY=... prior-auth
```

The Dockerfile binds `$PORT` (default 7860).
</details>

`GET /api/health` is the health check.

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | single-page UI |
| `GET` | `/api/cases` | list the 23 eval cases |
| `POST` | `/api/run` | `{"case_id":"case-01"}` → full trace + grade |
| `GET` | `/api/runs/{id}` | replay a stored run |
| `GET` | `/api/evals` | latest eval summary |
| `GET` | `/api/health` | liveness |

---

## Cost note

The free tier reports `cost: 0`. Every run also reports a **paid-parity estimate**
using GPT-4o-mini list prices ($0.15/M in, $0.60/M out), clearly labelled as an
estimate. Actual measured cost is $0 on this model.

---

## Limitations (honest)

- Synthetic data only; no EHR integration, no real PHI handling certification.
- Single task, single document type.
- The free model is weaker than a frontier model; the eval numbers reflect that.
- No auth, no multi-tenancy — it is a demo, not a product.
- Span validity is necessary, not sufficient: a span can be real and still be the
  wrong evidence. The verifier subagent mitigates this; it does not eliminate it.
- **The eval is single-run per case, so 22/23 is one sample, not a stable rate.**
  case-19 is the flaky one: it failed in the recorded run and passed on a later
  live run against the deployed instance. Run `--repeat 3` for variance before
  quoting a percentage as if it were fixed. Reporting a single pass@1 as a
  capability claim is exactly the mistake this project is meant to avoid.