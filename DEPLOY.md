# Deploy

The app is one container serving both the API and the page. Two accounts are
worth creating; pick one.

---

## Option A — Hugging Face Spaces  ← recommended

Free, no credit card, permanent public URL, works from any country.

### 1. Create the account
https://huggingface.co/join — email + password, verify the email.

### 2. Create an access token
https://huggingface.co/settings/tokens → **New token** → type **Write** → copy it
(starts with `hf_`). This is the password for `git push`.

### 3. Create the Space
https://huggingface.co/new-space

| field | value |
|---|---|
| Space name | `prior-auth` |
| License | MIT |
| SDK | **Docker** |
| Docker template | **Blank** |
| Hardware | CPU basic — free |
| Visibility | **Public** |

### 4. Add the API key as a secret
Space → **Settings** → **Variables and secrets** → **New secret**

- Name: `OPENROUTER_API_KEY`
- Value: your `sk-or-v1-...` key

### 5. Push the code
Clone the Space (it already contains a `README.md` with the Docker metadata — keep
it), then copy this project's files in:

```bash
cd ~/Documents
git clone https://huggingface.co/spaces/<YOUR_HF_USER>/prior-auth hf-space
cd hf-space
cp -r ../prior-auth/api ../prior-auth/web ../prior-auth/Dockerfile \
      ../prior-auth/requirements.txt ../prior-auth/.dockerignore .
git add -A
git commit -m "prior-auth extractor"
git push          # username = HF username, password = the hf_ token
```

### 6. Wait, then open
Build takes ~2–3 minutes. The URL is:

```
https://<YOUR_HF_USER>-prior-auth.hf.space
```

Free Spaces sleep after ~48h idle; the first request afterwards takes ~30s.

**Why the port is 7860:** the Dockerfile defaults to 7860 because that is what
Spaces routes to. Render overrides `PORT`, so the same image works there.

---

## Option B — Render

Free tier, but needs a GitHub account and may ask for card verification.

### 1. Accounts
- GitHub: https://github.com/signup
- Render: https://dashboard.render.com/register (sign in with GitHub)

### 2. Push to GitHub
```bash
cd ~/Documents/prior-auth
# create an empty repo first: https://github.com/new  (name: prior-auth)
git remote add origin https://github.com/<YOUR_GH_USER>/prior-auth.git
git branch -M main
git push -u origin main
```

### 3. Deploy
Render → **New** → **Blueprint** → select the repo → **Apply**.
`render.yaml` is read automatically. When prompted, set `OPENROUTER_API_KEY`.

URL: `https://prior-auth-extractor.onrender.com` (or the name Render assigns).

Free instances sleep after 15 minutes idle; cold start is ~50s.

---

## Option C — local tunnel (demo only)

```bash
uvicorn api.main:app --port 8000
brew install cloudflared
cloudflared tunnel --url http://localhost:8000
```

Gives a public URL that dies when the process stops. Fine for a live demo,
wrong for an email link.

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