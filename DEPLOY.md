# Deploy

The app is one Python web service. **Render's free tier needs no credit card**
and runs it directly — no Docker required.

> Hugging Face Docker Spaces now require a paid PRO plan ($9/month), so that route
> is listed second as an alternative only.

---

## Option A — Render (free, no card)  ← recommended

### 1. Accounts
- GitHub (free, no card): https://github.com/signup
- Render (sign in with GitHub, no card): https://dashboard.render.com/register

### 2. Push the code to GitHub
Create an empty repo first: https://github.com/new → name `prior-auth` → **Create**.

```bash
cd ~/Documents/prior-auth
git remote add origin https://github.com/<YOUR_GH_USER>/prior-auth.git
git branch -M main
git push -u origin main
```

### 3. Deploy on Render
Render Dashboard → **New** → **Blueprint** → connect the `prior-auth` repo → **Apply**.

`render.yaml` is read automatically. When prompted, set:

- `OPENROUTER_API_KEY` = your `sk-or-v1-...` key

### 4. URL
```
https://prior-auth-extractor.onrender.com
```

The exact name is shown on the service page. Health check: `/api/health`.

### Free-tier behaviour (state this honestly if asked)
- 512 MB RAM, shared CPU — enough for this app
- sleeps after **15 min** idle; first request afterwards takes **~50s**
- 750 instance hours/month, which is a full month for one service

---

## Option B — Hugging Face Spaces (paid)

Docker and Gradio Spaces require PRO ($9/month) for personal accounts; Static
Spaces are free but cannot run a Python backend.

1. https://huggingface.co/join → then upgrade to PRO if you choose this route.
2. Token: https://huggingface.co/settings/tokens (Write).
3. Space: https://huggingface.co/new-space → SDK **Docker**, CPU basic, Public.
4. Space → Settings → Secrets → `OPENROUTER_API_KEY`.
5. Clone the Space, copy `api/`, `web/`, `Dockerfile`, `requirements.txt`,
   `.dockerignore`, commit and push.

The Dockerfile binds `$PORT` (default 7860, which is what Spaces routes to).

---

## Option C — local tunnel (demo only)

```bash
uvicorn api.main:app --port 8000
brew install cloudflared
cloudflared tunnel --url http://localhost:8000
```

The URL dies with the process. Fine for a live demo, wrong for an email link.

---

## Post-deploy checklist

- [ ] `GET /api/health` → `{"ok": true, "cases": 23}`
- [ ] `GET /` renders the page
- [ ] run `case-01` from the UI end-to-end
- [ ] `GET /api/evals` returns the summary
- [ ] put the URL in `README.md` and in the email

## Verification status

| | status |
|---|---|
| API boots, endpoints respond | ✅ verified with uvicorn |
| 23 cases run end-to-end | ✅ verified via `api.evals.run` |
| unit + case tests | ✅ 11 passed |
| `POST /api/run` over HTTP | ✅ verified |
| Docker build | ⚠️ not verified — Docker daemon was not running here |
| Render deploy | ⚠️ needs your account; native Python runtime, no Docker |