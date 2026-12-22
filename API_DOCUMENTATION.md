# API Documentation

The LiftLab backend is a FastAPI app (`api/main.py`) over the DuckDB warehouse.
Interactive OpenAPI docs are always live at **`http://localhost:8000/docs`**;
this file is the human-readable companion.

- **Base URL:** `http://localhost:8000` (configurable; the frontend reads `NEXT_PUBLIC_API_URL`).
- **CORS:** `http://localhost:3000` / `127.0.0.1:3000` by default (env `LIFTLAB_CORS`).
- **Design:** `GET` endpoints stream precomputed marts (fast, no heavy compute in the request path); the two `POST` endpoints compute live. Missing warehouse → clean `503` or `{warehouse:false}`, never a crash.
- **Every request** is logged as one structured JSON line (method, path, status, duration). Uncaught errors return a uniform `{"error":{"type","detail"}}` with status 500.

## Conventions

- All responses are JSON. Non-finite numbers are sent as `null`.
- The `model` query parameter takes a short key (`S-learner`, `T-learner`, `X-learner`, `Treatment-only`, `Random`); it is **prefix-matched** to the stored long name (so `S-learner` never matches `Random`).
- `503` = warehouse not built (run the pipeline). `404` = resource absent for the given params. `422` = invalid input (FastAPI validation).

---

## Meta & system

| Method | Path | Returns |
|---|---|---|
| GET | `/api/health` | `{status, warehouse, db_path, uptime_s, version}` — liveness + DB reachable |
| GET | `/api/system` | Platform health: `api`, `database` (size, marts), `datasets` (version, freshness), `models` (versions, Qini/AUUC), `last_run` (config fingerprint, git commit, step durations), `validation` (live SLA checks), `recent_errors`, `health` |
| GET | `/api/provenance` | Current `datasets`, `models`, `run` version snapshot (nested JSON parsed) |

## Overview & data

| Method | Path | Returns |
|---|---|---|
| GET | `/api/overview` | KPI tiles, experiment list, data-grounded recommendations, recent activity |
| GET | `/api/datasets` | Dataset schemas + row counts + live data-quality checks |

## A/B analysis

| Method | Path | Returns |
|---|---|---|
| GET | `/api/analysis/hillstrom` | `arm_summary`, `results` (Welch/bootstrap/CUPED), `segments`, `guardrail`, `segment_lift` |
| GET | `/api/analysis/criteo` | `criteo_arm_summary` (full-scale visit/conversion rates) |

## Uplift intelligence

| Method | Path | Params | Returns |
|---|---|---|---|
| GET | `/api/uplift/models` | — | Five models with Qini AUC, AUUC, train Qini, CI, top-30 metrics |
| GET | `/api/uplift/qini` | `model?` | Qini-curve points (users targeted → incremental visits) |
| GET | `/api/uplift/deciles` | `model?` | Observed + predicted uplift by decile, with CIs and reliability flags |
| GET | `/api/uplift/targeting` | `model`, `fraction` (0–1] | Held-out policy stats at an arbitrary targeting fraction, interpolated from the real Qini curve — what the slider calls |
| GET | `/api/uplift/importance` | `model?` | Permutation importance on the real CATE (predictive, not causal — note included) |
| GET | `/api/uplift/shap` | `model` | Global mean\|SHAP\| + local example explanations (tree-surrogate note) |
| GET | `/api/uplift/distribution` | `model` | Histogram of per-user predicted treatment effects |
| GET | `/api/uplift/contrast` | `model` | Top- vs bottom-decile feature means (gap in SDs) |
| GET | `/api/uplift/uncertainty` | `model?` | Bootstrap CIs for Qini AUC and uplift-at-top-k |

## Monitoring

| Method | Path | Returns |
|---|---|---|
| GET | `/api/sequential` | Peeking-simulation results (false-positive rate per stopping rule) |
| GET | `/api/monitoring` | Data-quality gate, SRM, guardrails, sequential summary, alerts (each with an explanation), overall `health` |

## Live compute (POST)

### `POST /api/design/plan`
Body (`DesignRequest`): `metric_type` (`proportion`|`mean`), `baseline_rate` **or** `baseline_sd`, `expected_abs_effect`, `alpha`, `power`, `n_arms`, `allocation?`, `daily_traffic?`, metric names, hypotheses, `name`.
Returns `{input, plan, registration_markdown}`. `422` if the baseline for the metric type is missing.

```bash
curl -s localhost:8000/api/design/plan -H 'Content-Type: application/json' -d '{
  "metric_type":"proportion","baseline_rate":0.0057,
  "expected_abs_effect":0.003,"name":"Men email"}'
```

### `POST /api/simulator`
Body (`SimulatorRequest`): `n_audience`, `cost_per_customer`, `value_per_conversion`, `gross_margin`, `strategies[]` (`{name, fraction, incremental_rate}`), `run_sensitivity?`, `measured_outcome?`.
Returns `{scenarios, assumptions, sensitivity?, breakeven_value_per_conversion?}`. Every assumption is echoed back; `incremental_rate` is labelled measured, revenue/profit as projections.

```bash
curl -s localhost:8000/api/simulator -H 'Content-Type: application/json' -d '{
  "n_audience":1000000,"cost_per_customer":0.5,"value_per_conversion":40,"gross_margin":0.5,
  "strategies":[{"name":"Top 30%","fraction":0.3,"incremental_rate":0.026},
                {"name":"All","fraction":1.0,"incremental_rate":0.0095}]}'
```

---

## Errors

| Status | Meaning | Body |
|---|---|---|
| 422 | Invalid input | FastAPI validation detail |
| 404 | No data for params (e.g. no Qini curve for a model) | `{detail}` |
| 503 | Warehouse not built | `{detail}` — run `python scripts/run_pipeline.py` |
| 500 | Unexpected | `{"error":{"type","detail}}` (also logged with a stack line) |

Run the API: `uvicorn api.main:app --reload --port 8000` (see `DEPLOYMENT_GUIDE.md`).
