# LiftLab 2.0 — Vercel + FastAPI Deployment Guide

This deploys the **Next.js front end on Vercel** and the **FastAPI back end on a
separate free host**. It reflects the project as it actually is — audited, built
and tested — not an aspirational setup.

> **The FastAPI backend cannot run on Vercel.** It opens a DuckDB *file* and
> reads it on every request; Vercel's serverless functions are ephemeral, size-
> limited and ill-suited to a persistent analytical DB. Host the API somewhere
> that runs a long-lived process (Render, Railway, Fly.io — all have a free
> tier). The front end goes on Vercel and calls the API over HTTPS.

---

## 1. Architecture

```
  Browser ──> Vercel (Next.js, static)  ──HTTPS──>  FastAPI (Render/Railway/Fly)
                 reads NEXT_PUBLIC_API_URL             reads marts from a DuckDB file
```

- The nine pages are **statically prerendered** and fetch the API **client-side**
  (`cache: "no-store"`), so the Vercel build needs **no** backend and bakes in no
  data. Every chart loads live from the API in the browser.
- The API is **read-only**: it serves precomputed marts and computes only power /
  MDE and ROI live. It never writes the warehouse and runs **no pipeline at
  startup** — if the DB is missing it returns clean `503`/empty states, not 500s.

## 2. The one real blocker, and the fix

The development warehouse `data/liftlab.duckdb` is **~997 MB** — but that is
99.99% Criteo *raw + staging* rows (28M) that the API **never** reads. Every
endpoint reads the **`marts`** schema (~2,000 rows total).

**Fix:** ship a slim, marts-only database.

```bash
python scripts/build_api_db.py        # -> deploy/liftlab.duckdb  (~6 MB, all 21 marts)
```

`deploy/liftlab.duckdb` is committed (it is public-dataset aggregates, no raw
rows, no PII) so the backend host gets it straight from the repo — no 1 GB
download, no build step. Rebuild and re-commit it after a data change.

> Why not rebuild marts from the committed `exports/*.csv`? Those cover 12 marts;
> the slim DB has all 21 (including the provenance marts behind `/api/system`
> and `/api/provenance`), so it keeps full fidelity.

## 3. Deploy the backend (example: Render free Web Service)

The repo already contains everything needed:

| File | Purpose |
|---|---|
| `Procfile` | `web: uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}` |
| `api/requirements.txt` | lean runtime deps (fastapi, uvicorn, pydantic, duckdb, numpy, scipy, pandas) |
| `deploy/liftlab.duckdb` | the ~6 MB marts-only database |

Steps:

1. New → **Web Service**, connect the repo.
2. **Runtime** Python 3.12. **Build command** `pip install -r api/requirements.txt`
   (or the root `requirements.txt`). **Start command** is read from the `Procfile`,
   or set it explicitly: `uvicorn api.main:app --host 0.0.0.0 --port $PORT`.
3. **Environment variables** (see §5): set `LIFTLAB_DATA` to the directory holding
   the DB, and `LIFTLAB_CORS` to your Vercel URL.
4. Deploy. Check `https://<your-api>.onrender.com/api/health` → `{"status":"ok",…}`.

`LIFTLAB_DATA` must point at the folder that contains `liftlab.duckdb`. With the
committed file that is the repo's `deploy/` directory, so set
`LIFTLAB_DATA=/opt/render/project/src/deploy` (Render) or the equivalent absolute
path on your host. Railway/Fly work the same way with this `Procfile`.

> **Free-tier caveat:** free instances sleep when idle and cold-start in ~30–60 s,
> so the first request after a nap is slow. The front end already shows a "cannot
> reach the API" state and retries cleanly. This is a latency caveat, not a paid
> requirement.

## 4. Deploy the front end on Vercel

1. **Import** the repo in Vercel. Set **Root Directory = `web`** (the Next.js app
   lives there). Framework preset **Next.js** is auto-detected; no `vercel.json`
   needed.
2. **Environment variable:** `NEXT_PUBLIC_API_URL = https://<your-api>.onrender.com`
   (no trailing slash; the client strips one anyway). Set it for Production (and
   Preview if you want previews to hit the API).
3. Deploy. Vercel runs `npm run build` (verified to pass) and serves the static
   pages; they call your API from the browser.

> `NEXT_PUBLIC_*` values are **embedded in the browser bundle at build time**, so
> after changing `NEXT_PUBLIC_API_URL` you must **redeploy** for it to take effect.

## 5. Environment variables

| Variable | Where | Required | Example | Notes |
|---|---|---|---|---|
| `NEXT_PUBLIC_API_URL` | Vercel (frontend) | yes | `https://liftlab-api.onrender.com` | Public backend URL. Exposed to the browser **by design** — it is just a URL, not a secret. |
| `LIFTLAB_DATA` | backend host | yes (prod) | `/opt/render/project/src/deploy` | Directory containing `liftlab.duckdb`. Defaults to `./data` locally. |
| `LIFTLAB_CORS` | backend host | yes (prod) | `https://liftlab.vercel.app` | Comma-separated allowlist of browser origins. Set it to your Vercel production URL. |
| `LIFTLAB_CORS_REGEX` | backend host | optional | `https://.*\.vercel\.app` | Allow Vercel **preview** deployments (dynamic subdomains) too. Leave unset to allow only the exact origins above. |

Defaults keep local development working unchanged (`LIFTLAB_CORS` defaults to
`http://localhost:3000`). No secrets are involved anywhere in this stack.

## 6. API surface the frontend uses

Twenty endpoints under `/api` (full reference in `API_DOCUMENTATION.md`):

- **GET, serve marts** (fast, no heavy compute): `/health`, `/system`,
  `/provenance`, `/overview`, `/datasets`, `/analysis/hillstrom`,
  `/analysis/criteo`, `/uplift/models|qini|deciles|targeting|importance|shap|`
  `distribution|contrast|uncertainty`, `/sequential`, `/monitoring`.
- **POST, compute live**: `/design/plan` (power/MDE + registration) and
  `/simulator` (ROI + sensitivity). Both validate input with Pydantic and return
  `422` on bad input; unhandled errors return a consistent `500` `{error:{…}}`.

All nine pages were checked against the slim DB: every GET returns `200`, both
POSTs compute, and missing-data paths degrade to empty states.

## 7. Security

- **No secrets reach the browser.** The only client env var is
  `NEXT_PUBLIC_API_URL` (a public URL). No API keys, tokens or credentials exist
  in the frontend or the repo.
- The backend serves **public-dataset aggregates only** (Hillstrom 2008, Criteo
  2018); no PII, no raw rows in the shipped DB.
- The API is read-only and writes nothing to the warehouse.
- `.gitignore` keeps the full warehouse, raw data, `node_modules`, `.next`,
  caches, logs and real `.env*` out of git. The only committed env file is
  `web/.env.local.example` (a localhost template).

## 8. Runtime requirements (what the host actually needs)

Required at runtime: `api/`, the `liftlab/` modules the API imports (`design`,
`simulator`, `sla`, `stats`, `config`, `logging_setup`, and their stdlib/numpy/
scipy/duckdb deps), and **`deploy/liftlab.duckdb`**. **Not** required: the 997 MB
warehouse, raw/staging data, model artifacts, `scikit-learn`, `scikit-uplift`,
`shap`, `statsmodels`, `matplotlib`, or any build/pipeline step at startup.

## 9. Verification performed

- `cd web && npm run build` → **succeeds**, 11 routes, all static.
- `python -m pytest -q` → **63 passed**.
- Whole app exercised against `deploy/liftlab.duckdb` via FastAPI TestClient: all
  9 GET pages `200`, `/design/plan` and `/simulator` compute, bad input `422`.
- CORS: production origin allowed, Vercel preview allowed via regex, unknown
  origin rejected.

## 10. Keeping data fresh

Tableau-style: the published API is a snapshot. To update after a data change:

```bash
python scripts/run_pipeline.py        # rebuild the full warehouse + marts
python scripts/build_api_db.py        # refresh deploy/liftlab.duckdb
git add deploy/liftlab.duckdb && git commit   # then redeploy the backend
```

## 11. Checklist

- [ ] `python scripts/build_api_db.py` run; `deploy/liftlab.duckdb` committed.
- [ ] Backend deployed (Render/Railway/Fly); `/api/health` returns `ok`.
- [ ] `LIFTLAB_DATA` and `LIFTLAB_CORS` set on the backend.
- [ ] Vercel project: Root Directory `web`, `NEXT_PUBLIC_API_URL` set, deployed.
- [ ] Open the site: pages load live data; no CORS errors in the console.

Nothing here is deployed for you, and no paid infrastructure is required.
