# Prior-Auth Extractor — Build Plan

**Created:** 2026-12-01
**Purpose:** a public, working artifact for AI Product Engineer applications — specifically 3Y Health.
**Model:** `baidu/ernie-5.5-flash-preview:free` via OpenRouter (free tier; supports tool calling + JSON mode)
**Constraint:** lean. One container, one URL, no auth, runnable in 2–3 days.

---

## 1. Why this artifact

The target JD (3Y Health, AI Product Engineer, contract) has three must-haves:

1. "Recent, hands-on experience **using or building AI harnesses** — project instructions, tools and MCP servers, skills, hooks, subagents, evals — not only calls to a model API."
2. "At least one personal project… **live and usable by anyone**… share the link."
3. "Write **evals** for model-facing features."

A market-research agent would satisfy none of them as directly as a prior-authorization extractor, because 3Y Health literally builds insurance verification and prior auth into clinic operations. The artifact should be legible to them in ten seconds.

---

## 2. Scope

**In:**
- One task: extract a structured prior-auth packet from (synthetic clinical note + payer policy)
- Tool-calling agent loop with a verifier subagent
- 23-case eval suite with binary pass criteria and a failure taxonomy
- PHI redaction before logging (hook), audit trail
- Public single-page UI: pick a case → run → fields + citations + cost + trace
- One public URL

**Out (v1):**
- Real EHR integration, real PHI, auth, multi-tenant, fine-tuning, MCP server (stretch)

---

## 3. Architecture

```
web/index.html            single page, no build step
        │  POST /api/run {case_id}
        ▼
api/main.py               FastAPI: /api/run, /api/runs/{id}, /api/health, /api/evals
        ▼
api/agent.py              LOOP
                          1. build messages (AGENTS.md rules + case + tool schemas)
                          2. model → tool_calls (set_field / check_span / flag_missing)
                          3. dispatch tools, feed results back
                          4. verifier subagent: re-check every field against span
                          5. emit structured JSON + trace
        ▼
api/tools.py              lookup_code (mock table), check_span (substring), flag_missing
api/redact.py             PHI redaction before any log/store write
api/store.py              SQLite: runs, steps, audit (redacted only)
```

### Trace format (per run)

```json
{
  "run_id": "...", "case_id": "case-07", "model": "baidu/ernie-5.5-flash-preview:free",
  "fields": {"payer": {"value": "Aetna", "span": "Aetna Better Health"}, ...},
  "flagged": ["member_id missing"],
  "verifier": {"checked": 6, "rejected": 1},
  "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0},
  "latency_ms": 0, "steps": [{"tool": "set_field", "args": {}, "ok": true}]
}
```

---

## 4. Eval design

- **23 cases** in `api/evals/cases.jsonl`. Each: synthetic note, synthetic policy, expected fields, expected flags.
- **Case mix:** 12 clean, 5 with a missing field (must be flagged, not invented), 3 with a quote that is *not* in the source (must be rejected).
- **Pass criterion (binary):**
  1. every expected field present and value matches
  2. every required flag raised
  3. no field value that isn't supported by a span in the source
- **Runs:** 3 per case → report `pass@1` (mean across runs) and variance.
- **Taxonomy:** `hallucinated_value`, `unsupported_span`, `missing_field_not_flagged`, `wrong_value`, `timeout`, `malformed_json`.

Reported metrics:
```
pass@1        x/20
latency p50   ms
tokens/run    in / out
cost/run      $0 actual (free tier) · $X at paid parity
failures      taxonomy counts
```

> Cost note: the free tier reports `cost: 0`, so actual cost per run is $0. We also compute **paid parity** using a reference price (GPT-4o-mini: $0.15/M in, $0.60/M out) and label it as an estimate. Never present parity as measured.

---

## 5. JD → artifact map

| JD requirement | Where it lives |
|---|---|
| project instructions | `AGENTS.md` |
| tools / MCP servers | `api/tools.py` schemas; MCP stub (stretch) |
| skills, hooks | `api/redact.py` pre-log hook; post-run audit hook |
| subagents | verifier pass in `api/agent.py` |
| evals | `api/evals/` |
| "own your services in production" | `/api/health`, latency + cost in every response, trace persistence |
| "no PHI in logs, auditable changes" | redaction hook + audit table |
| Python | entire service layer |
| React | UI is vanilla for v1; React upgrade optional |

---

## 6. Milestones

| # | Deliverable | Done when |
|---|---|---|
| 1 | Plan + scaffold | folder exists, plan written |
| 2 | Agent loop | one case runs end-to-end via CLI |
| 3 | Tools + verifier | fields carry spans; verifier rejects bad ones |
| 4 | 23-case eval | `python -m api.evals.run` prints pass@1 + taxonomy |
| 5 | UI | pick case → run → fields + citations + cost |
| 6 | Deploy | public URL, no auth |
| 7 | README numbers | measured, copy-pasteable into the email |

---

## 7. Risks

| Risk | Mitigation |
|---|---|
| Free model quality too low → pass@1 near zero | report honestly; the taxonomy is the point, not a perfect score. Fall back to a second free model if needed |
| Free tier rate limits during eval | sequential runs with backoff; cache responses |
| Model emits malformed JSON | JSON mode + schema validation + one repair retry |
| Over-scoped | v1 is one task, 23 cases, one page |
| Quoting invented numbers | README numbers generated by `evals/run.py`, never hand-written |