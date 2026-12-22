# Dashboard Guide

LiftLab has two front ends: the **web app** (`web/`, the primary interactive
product) and **Tableau Public** extracts (`exports/`, for BI users). This guide
covers both.

---

## Part 1 — The web app

Nine pages, served by Next.js at `http://localhost:3000`, each reading the
FastAPI backend. All charts use **real backend results** — there are no
hardcoded demonstration metrics. Controls are wired: moving a slider or changing
a model re-fetches and redraws.

| # | Page | Route | What it shows | Key interaction |
|---|---|---|---|---|
| 1 | **Overview** | `/overview` | Experiment count, avg treatment effect, best model, data-grounded recommendations | — |
| 2 | **Experiment Design** | `/design` | Hypothesis builder, sample-size / power / MDE, pre-registration | Change baseline/MDE → sample size + duration recompute live |
| 3 | **Experiment Analysis** | `/analysis` | A/B results, forest plot of CIs, CUPED, guardrails, segment lift | Switch Hillstrom/Criteo; inspect per-arm CIs |
| 4 | **Uplift Intelligence** | `/uplift` | 5-model comparison, Qini/uplift curves, decile explorer, importance, SHAP, feature contrast | Model select + targeting slider → held-out policy re-evaluates |
| 5 | **Campaign Simulator** | `/simulator` | Budget inputs, strategy comparison, ROI, sensitivity heatmap, break-even | Change assumptions → ROI + heatmap recompute |
| 6 | **Monitoring** | `/monitoring` | Data-quality gate, SRM, guardrails, peeking chart, explained alerts | — |
| 7 | **Reports** | `/reports` | Experiment readouts, executive summary, CSV/Markdown export | Export buttons generate real files |
| 8 | **Data Management** | `/data` | Dataset schemas, row counts, data-quality checks, marts | — |
| 9 | **System Health** | `/system` | API/DB status, dataset freshness, model versions, validation, last run | — |

### Design system

A single validated colour system (the `dataviz` skill palette) drives every
chart: a fixed categorical order (blue/orange/aqua/yellow, grey for baselines),
one sequential ramp, a diverging pair for good/critical, status colours reserved
for state. Light and dark are both first-class (toggle in the top bar), each
validated against its own surface — not an automatic flip. Series identity is
never colour-alone: legends and direct labels accompany every multi-series
chart.

### Reading the headline charts

- **Forest plot (Analysis):** each arm's absolute lift with its 95% CI; a CI clear of zero = significant. Men's email CI [0.50, 0.86] pts.
- **Qini curves (Uplift):** cumulative incremental visits as you target more users, per model; higher = better ranking. The diagonal is random.
- **Decile explorer (Uplift):** observed vs predicted uplift per decile with CI error bars; faded bars = under-supported (unreliable) deciles.
- **ROI sensitivity heatmap (Simulator):** ROI across ±50% on the incremental rate and transaction value — shows how fragile the business case is to the assumptions (diverging palette centred on break-even).

---

## Part 2 — Tableau Public

The pipeline writes 12 CSV extracts to `exports/` — 11 marts (`liftlab/export.py`)
plus `data_quality_checks.csv` (the 7 SLA checks). The complete, field-by-field
build guide for all four workbooks — shelves, calculated fields, filters, the
exact palette hex values, the annotation sentences, dashboard layout, and the
publishing + sign-in walkthrough — is **`docs/tableau_dashboard.md`**.

### The four workbooks (each maps to real extracts)

1. **Executive Marketing Overview** — KPI tiles, conversion by arm, email lift with CI, Criteo ad effect. *(arm_summary, readout_results, criteo_arm_summary, uplift_models)*
2. **A/B Experiment Analysis** — lift forest plot, segment lift (Holm), guardrail check, cube explorer. *(readout_results, readout_segments, readout_guardrail, campaign_cube)*
3. **Uplift & Customer Segmentation** — Qini curves, model-AUC comparison, uplift-by-decile, targeting efficiency, with the causal caveat. *(uplift_qini, uplift_deciles, uplift_models)*
4. **Experiment Health & Data Quality** — SLA checks, arm allocation / SRM, peeking false-positive rates, power. *(data_quality_checks, peeking_simulation, arm_summary)*

### Publishing

> **Publishing is a manual step and is not done for you.** The extracts and the
> build guide are complete; connecting Tableau Public and publishing happens
> through **your** Tableau account. LiftLab never claims a dashboard is published.

Steps: open Tableau Public Desktop → connect to the `exports/*.csv` → build the
four workbooks per `docs/tableau_dashboard.md` → *Server → Tableau Public → Save
to Tableau Public* → sign in → the public URL is yours to share. Refresh by
re-running the pipeline (regenerates the CSVs) and re-publishing.

### Why CSV extracts, not a live connection

Tableau Public can't reach a local DuckDB file, and we add no paid hosting. The
CSV extracts are the portable, free bridge; they are regenerated deterministically
every pipeline run and versioned via the provenance manifest.
