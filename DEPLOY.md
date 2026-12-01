# Deploy

The app is one container serving both the API and the page. Three options, in
order of how little you have to do.

## A. Render (recommended)

1. Push this folder to a GitHub repo.
2. Render → **New → Blueprint** → select the repo. `render.yaml` is picked up.
3. Set `OPENROUTER_API_KEY` in the dashboard (it is marked `sync: false`, so it is
   never committed).
4. Deploy. Health check is `/api/health`.

Free tier sleeps after inactivity; the first request after sleep takes ~30s.
That is acceptable for a portfolio link but mention it if a recruiter clicks.

## B. Hugging Face Spaces (free, no card)

1. Create a Space → SDK: **Docker** → blank.
2. Copy this folder into the Space repo, or push:
   ```bash
   git remote add space https://huggingface.co/spaces/<user>/prior-auth
   git push space main
   ```
3. In Space settings → **Variables and secrets** → add `OPENROUTER_API_KEY`.
4. The Space exposes port 8000; the Dockerfile already binds it.

Public URL looks like `https://<user>-prior-auth.hf.space`.

## C. Local (for testing only)

```bash
uvicorn api.main:app --port 8000
```

For a temporary public URL, `cloudflared tunnel --url http://localhost:8000`
(not installed on this machine; `brew install cloudflared`). The tunnel dies when
the process stops, so it is fine for a live demo, wrong for an email link.

---

## Post-deploy checklist

- [ ] `GET /api/health` returns `{"ok": true, "cases": 23}`
- [ ] `GET /` renders the page
- [ ] run `case-01` end-to-end from the UI
- [ ] `GET /api/evals` returns the summary (commit `api/evals/latest.json`)
- [ ] put the URL in `README.md` and in the email

## What is verified locally

| | status |
|---|---|
| API boots, endpoints respond | ✅ verified with uvicorn |
| 23 cases run end-to-end | ✅ verified via `api.evals.run` |
| unit tests | ✅ 6 passed |
| Docker build | ⚠️ not verified — Docker daemon was not running on the build machine |

Start Docker Desktop before relying on the container path, or use option A/B
which build from the same Dockerfile on the host's side.