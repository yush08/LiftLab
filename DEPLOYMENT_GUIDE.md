# Deployment Guide

How to run LiftLab locally and how to ship it on free infrastructure. **No paid
services are required or assumed.** The design target is: backend runs locally
for development and is structured to deploy to a free tier; frontend deploys to
Vercel and calls it.

Commands below are verified on Windows (PowerShell / Git Bash) and portable to
macOS/Linux.

---

## 1. Local development

### Prerequisites
- Python 3.11+ and Node 18+.
- `pip install -r requirements.txt` (installs scikit-uplift, shap, duckdb, fastapi, uvicorn, …).

### Build the warehouse (once)
```bash
make fast     # Hillstrom + peeking + checks + extracts + charts (seconds, no download)
make run      # adds the 14M-row Criteo uplift step (~310 MB download once, then ~minutes)
```
Set `LIFTLAB_DATA=/some/path` to keep `data/` and the DuckDB file outside the repo.
Rebuild just the uplift marts from a built warehouse with `python scripts/build_uplift.py`;
(re)generate provenance with `python scripts/build_provenance.py`.

### Run the two servers
```bash
# backend — thin wrapper over liftlab/* + DuckDB
uvicorn api.main:app --reload --port 8000        # docs at http://localhost:8000/docs

# frontend — in another terminal
cd web && npm install && npm run dev             # http://localhost:3000
```
The frontend reads `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

> The two servers are memory-heavy and long-running. Start them only when you
> need the UI, and stop them when done.

### Verify
```bash
make test                 # 62 Python tests, no downloads
cd web && npm run typecheck && npm run build     # tsc clean + production build
curl -s localhost:8000/api/health                # {"status":"ok", ...}
```

---

## 2. Shipping the frontend (Vercel, free)

1. Push the repo to GitHub.
2. In Vercel, import the project with **root directory `web/`** (Next.js auto-detected).
3. Set the env var **`NEXT_PUBLIC_API_URL`** to your deployed backend URL.
4. Deploy. The build is the same `next build` you ran locally.

> Deployment is only "done" once you've opened the URL and confirmed it renders
> against a reachable backend. LiftLab never claims a deploy succeeded unverified.

## 3. Shipping the backend (free tier)

The API is a standard ASGI app (`api.main:app`) and runs anywhere Python does.
On a free tier (e.g. Render/Fly free, or any small VM):

```bash
pip install -r requirements.txt
uvicorn api.main:app --host 0.0.0.0 --port $PORT
```

It needs the built `data/liftlab.duckdb` on disk. Options, cheapest first:
- **Ship a prebuilt warehouse** alongside the app (the Hillstrom + peeking marts are tiny; the full Criteo warehouse is ~1 GB, so prefer `make fast` for a hosted demo and keep the uplift pages behind a locally-built warehouse).
- **Build on boot** with `make fast` (seconds) in the start command for the non-uplift pages.

Set `LIFTLAB_CORS` to include the deployed frontend origin.

### Serverless note
Heavy ML/DuckDB work fits poorly in serverless function limits (memory + cold
start + the 14M rows). If you must go serverless, serve **only precomputed
marts** and keep model fitting in the offline pipeline — which is exactly how
the architecture already separates concerns (`ARCHITECTURE.md`).

---

## 4. Automation & CI

- **`.github/workflows/ci.yml`** runs `pytest -q` on push — it builds a small synthetic warehouse in a temp dir, so it needs **no 14M download** and stays fast.
- **`.github/workflows/weekly.yml`** is the scheduled refresh.
- Each run records provenance (`reports/manifest.json`, `marts.{dataset,model}_versions`); `/api/system` and the System Health page surface freshness and the last run's config fingerprint + git commit.

## 5. Secrets

There are **no secrets** in this project — both datasets are public and loaded
via `scikit-uplift`. Do not add API keys to the repo; if a deployment needs one,
use the platform's env-var store, never a committed file. `.gitignore` already
excludes `data/`, `*.duckdb`, `reports/logs/`, `node_modules/` and `web/.next/`.

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| API returns `503` | Warehouse not built | `make fast` (or `make run`) |
| Uplift pages empty | Criteo step skipped | `make run` or `python scripts/build_uplift.py` |
| Frontend "Cannot reach the API" | Backend down or wrong URL | start uvicorn; check `NEXT_PUBLIC_API_URL` |
| `/api/system` shows stale datasets | Pipeline hasn't run recently | re-run the pipeline; freshness is real |
