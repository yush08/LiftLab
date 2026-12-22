# Architecture

LiftLab is a marketing-experimentation platform in three layers: a Python
analytics **engine**, a DuckDB **warehouse**, and a FastAPI + Next.js **app**.
The guiding rule is a one-way data flow — the engine computes, the warehouse
stores, the API reads, the browser renders — so no analytical result is ever
computed in a request handler or hardcoded in the UI.

```
 datasets            engine (liftlab/)              warehouse            app
 ────────            ─────────────────              ─────────            ───
 Hillstrom  ─┐       data / readout / stats         DuckDB              FastAPI (api/)
 (sklift)    ├─────▶ uplift / explain       ─────▶  schemas:    ◀─────  read-only marts
 Criteo      │       sequential / sla               raw             +   live compute
 (sklift)   ─┘       simulator / design             staging            (design, ROI)
                     provenance / config             marts                 │
                     logging_setup                 (21 tables)             ▼
                                                                     Next.js (web/)
                                                                     9 pages, Recharts
```

## Layers

### 1. Engine — `liftlab/`

Pure Python, each module testable on arrays/frames with no warehouse:

| Module | Responsibility |
|---|---|
| `data.py` | Load Hillstrom, build `raw`/`staging`/`marts` via `sql/` |
| `stats.py` | Welch test, percentile bootstrap, CUPED, Holm, delta-method ratio test, SRM, power/MDE |
| `readout.py` | Orchestrate the Hillstrom A/B readout and persist results |
| `uplift.py` | Load/sample Criteo, fit 5 rankers (S/T/X-learner, Treatment-only, Random), Qini/AUUC, bootstrap + decile CIs |
| `explain.py` | Permutation importance, SHAP surrogate, treatment-effect distribution, feature contrast |
| `sequential.py` | Peeking simulation + O'Brien-Fleming-style boundary calibration |
| `simulator.py` | Campaign ROI projection + two-way sensitivity + break-even |
| `design.py` | Sample-size / power / MDE planning + pre-registration generator |
| `sla.py` | Freshness + quality gates on the marts |
| `export.py`, `charts.py` | Tableau CSV extracts, matplotlib figures |
| `config.py` | `RunConfig` — every seed and hyperparameter, with a fingerprint |
| `logging_setup.py` | Structured JSON-lines logging (`event`, `timed`) |
| `provenance.py` | Dataset/model/run versioning and the run manifest |

### 2. Warehouse — DuckDB (`data/liftlab.duckdb`)

A single embedded file, three schemas:

- **`raw`** — `hillstrom`, `criteo` as ingested.
- **`staging`** — `stg_customers`, `stg_criteo` (typed, cleaned; see `sql/01_staging.sql`, `sql/03_criteo.sql`).
- **`marts`** — 21 analysis-ready tables the API serves directly: `arm_summary`, `readout_results`, `readout_segments`, `readout_guardrail`, `segment_lift`, `campaign_cube`, `criteo_arm_summary`, `uplift_models`, `uplift_qini`, `uplift_deciles`, `uplift_uncertainty`, `uplift_importance`, `uplift_shap`, `uplift_shap_local`, `uplift_shap_examples`, `uplift_distribution`, `uplift_feature_contrast`, `peeking_simulation`, plus the Phase-9 provenance marts `dataset_versions`, `model_versions`, `run_manifest`.

Every mart carries a `built_at` timestamp so freshness is checkable.

### 3. App

- **Backend — `api/`** (FastAPI). `db.py` is the only reader (read-only connection, missing tables degrade to empty states, non-finite floats → `null`). `main.py` exposes 20 endpoints: GET endpoints stream precomputed marts; the two POST endpoints (`/api/design/plan`, `/api/simulator`) call the engine live because they are cheap and parameter-driven. A request-logging middleware and a uniform `{error:{…}}` 500 handler wrap everything.
- **Frontend — `web/`** (Next.js App Router + TypeScript + Tailwind + Recharts). Nine pages, a typed client (`lib/api.ts`), a validated `dataviz` colour system, light/dark themes. The browser holds no analytics — it only fetches and draws.

## Data flow for one number

The Overview page's "men's email lift +0.68 pts" traces back as:
`sql/01_staging.sql` → `readout.run()` (Welch on `stg_customers`) → `marts.readout_results` → `GET /api/overview` → `web/app/overview`. Nothing in that chain invents or rounds the value for display beyond formatting.

## Why these choices

- **DuckDB, not a server DB** — a 14M-row columnar readout runs in-process in seconds, zero infrastructure, and the warehouse is one portable file. No paid service.
- **Precompute marts, compute design/ROI live** — heavy ML/SQL (minutes) must never sit in a request; parameter math (power, ROI) is sub-millisecond and belongs live so the sliders feel instant.
- **Engine independent of the API** — every statistical function takes plain arrays, so the whole methodology is unit-tested (62 tests) without standing up a server or downloading 14M rows.

## Reproducibility & provenance (Phase 9)

A run records its `RunConfig` (seeds + hyperparameters), the content-hash **version** of each dataset and model, step durations, git commit and any errors into `reports/manifest.json`, append-only `reports/versions/*.jsonl`, and the `marts` snapshot surfaced by `/api/system` and the System Health page. Identical inputs reproduce identical version ids; see `UPLIFT_MODELING_GUIDE.md` for the model side.

## Testing & automation

`tests/` mirrors the engine (stats, pipeline, uplift+explain, simulator, design, API, provenance). CI (`.github/workflows/`) runs the suite without downloads by building a small synthetic warehouse in a temp dir. See `DEPLOYMENT_GUIDE.md` for running and shipping each layer.
