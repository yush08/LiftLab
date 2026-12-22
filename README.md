# LiftLab

Marketing experiments, read the way an analytics team would: who to email, who to show ads to, and when a test result can be trusted. Built on two public randomized experiments.

| Data | Size | Question |
|---|---|---|
| Hillstrom email test (MineThatData, 2008) | 64,000 customers, 3 groups | Which email should we send, and to whom? |
| Criteo uplift dataset (Criteo AI Lab) | 13,979,592 users, 85% shown ads | Which users does advertising actually move? |

## Findings

- **The men's email more than doubled conversion**, from 0.57% to 1.25% (+0.68 points, 95% CI 0.50 to 0.86), and added $0.77 per customer. Spend per buyer, the guardrail, did not move.
- **83% of the ads' extra visits come from 30% of users.** An uplift model ranks users so that the top 30% get 26.1 extra visits per 1,000 from the ad, against 9.5 on average (Qini AUC 0.077 vs about 0 for random).
- **Checking a test every day turns 5% false wins into 27%.** A sequential boundary keeps the rate at 4.9% and still stops real wins about a week early.

Read the [memo](reports/memo.md) or the [slide deck](reports/liftlab_deck.pptx).

![Lift by email](reports/figures/arm_lift.png)
![Qini curves](reports/figures/qini.png)
![Peeking](reports/figures/peeking.png)

## What's in it

| Skill | Where |
|---|---|
| Test design: pre-registration, power and minimum detectable effect | `docs/prereg_hillstrom.md`, `liftlab/stats.py` |
| A/B readout: sample ratio check, Welch and bootstrap intervals, CUPED, Holm correction, delta-method guardrail, segment effects | `liftlab/stats.py`, `liftlab/readout.py` |
| SQL modelling: staging, marts, a `GROUP BY CUBE` data cube, a 14M-row readout in DuckDB | `sql/` |
| Uplift modelling: S-, T-, X-learner + response/random baselines, Qini/AUUC, bootstrap CIs, uplift by decile | `liftlab/uplift.py` |
| Uplift explainability: permutation importance, SHAP (surrogate), treatment-effect distribution, segment contrast | `liftlab/explain.py`, `UPLIFT_MODELING_GUIDE.md` |
| Sequential testing: peeking simulation, O'Brien-Fleming style boundary | `liftlab/sequential.py` |
| Data checks with a freshness SLA | `liftlab/sla.py`, `reports/sla.md` |
| Reproducibility: dataset/model/run versioning, structured logging, a live System Health page | `liftlab/provenance.py`, `liftlab/config.py`, `liftlab/logging_setup.py` |
| Tableau extracts and dashboard guide | `exports/`, `docs/tableau_dashboard.md` |
| Stakeholder memo and slide deck | `reports/memo.md`, `reports/liftlab_deck.pptx` |
| CI and a weekly refresh | `.github/workflows/` |

## Run it

```bash
pip install -r requirements.txt
make test     # 62 tests, no downloads
make fast     # email test, peeking study, checks, extracts, charts (seconds)
make run      # adds the 14M-row Criteo test (downloads about 310 MB once, about a minute after that)
```

Set `LIFTLAB_DATA=/some/path` to keep the data and the DuckDB file outside the repo.

### Website (LiftLab 2.0)

A Next.js + FastAPI app turns the engine into an interactive analytics SaaS: experiment
design, A/B readouts, uplift targeting, an ROI simulator and live monitoring.

```bash
# 1. build the warehouse first (make fast, or make run for the uplift pages)
uvicorn api.main:app --reload --port 8000      # backend: thin wrapper over liftlab/* + DuckDB

cd web && npm install && npm run dev            # frontend at http://localhost:3000
```

The backend serves pre-computed marts and computes power/MDE/ROI live; the frontend reads
everything from it (`NEXT_PUBLIC_API_URL`, default `http://localhost:8000`). See
[`API_DOCUMENTATION.md`](API_DOCUMENTATION.md), or the live OpenAPI docs at `http://localhost:8000/docs`.

Pipeline steps (`scripts/run_pipeline.py`):

1. Load Hillstrom into DuckDB and build staging and marts
2. Read out the email test and store results in the warehouse
3. Load Criteo, read it out at full scale in SQL, fit 5 uplift models + explainability on a 2M-row sample
   (rebuild just this step from the built warehouse with `python scripts/build_uplift.py`)
4. Simulate 10,000 tests for the peeking study
5. Run the data checks (the run fails if any check fails)
6. Export CSVs for Tableau
7. Draw the charts
8. Record dataset/model/run provenance (versions, config, durations) to `reports/manifest.json`,
   `reports/versions/*.jsonl` and `marts.{dataset,model}_versions` — rebuild from the
   warehouse alone with `python scripts/build_provenance.py`

Every run is reproducible from its saved `RunConfig` (seeds + hyperparameters in `liftlab/config.py`);
the System Health page and `/api/system` surface status, freshness, versions and the last run live.

## Layout

```
liftlab/   stats, readout, uplift, explain, sequential, sla, export, charts, simulator, design,
           config, logging_setup, provenance
api/       FastAPI app (thin wrapper over liftlab/* + DuckDB; /api/system, /api/provenance)
web/       Next.js + TypeScript + Tailwind app (9 pages, incl. System Health)
sql/       01_staging, 02_marts (cube), 03_criteo
scripts/   run_pipeline.py, build_uplift.py, build_provenance.py, deck_data.py, build_deck.js
reports/   memo, readouts, data checks, figures, deck, manifest.json, versions/, logs/
exports/   CSVs for Tableau
docs/      pre-registration, Tableau guide
tests/     statistics, warehouse, uplift, simulator, design and API tests
```

Both datasets are loaded through `scikit-uplift`'s dataset functions.

## Documentation

| Doc | What it covers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | The three layers, data flow, and why each choice |
| [STATISTICAL_METHODOLOGY.md](STATISTICAL_METHODOLOGY.md) | SRM, Welch, bootstrap, CUPED, delta method, Holm, power/MDE, sequential testing |
| [EXPERIMENT_DESIGN_GUIDE.md](EXPERIMENT_DESIGN_GUIDE.md) | Planning a test and pre-registration |
| [UPLIFT_MODELING_GUIDE.md](UPLIFT_MODELING_GUIDE.md) | The five rankers, Qini/AUUC, explainability, splits |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Every endpoint, params and errors |
| [DASHBOARD_GUIDE.md](DASHBOARD_GUIDE.md) | The 9 web pages and the Tableau workbooks |
| [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | Local run + free-tier deploy, CI |
| [INTERVIEW_PREPARATION.md](INTERVIEW_PREPARATION.md) | 13 defensible Q&As grounded in the real results |
| [AUDIT_REPORT.md](AUDIT_REPORT.md) | The original project audit |
