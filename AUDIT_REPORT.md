# LiftLab — Project Audit Report

**Date:** 2026-12-22
**Auditor:** Senior DS / Staff Eng review (Phase 0 + Phase 1 + Phase 2 verification)
**Method:** Full source inspection + test execution + live DuckDB query. No feature is marked COMPLETE on documentation alone — every COMPLETE status below names an implementation file and cites run evidence.

---

## 0. Headline

LiftLab is a **genuinely solid, honest, working** analytics/experimentation codebase — not a hollow college project. The Python engine is clean, well-commented, and backed by a passing test suite that checks statistics against *simulated data with known ground truth* (the right way to test stats code). The two real datasets load and the full warehouse is materialized.

**It is a Python + SQL + DuckDB analytics pipeline with static PNG/Tableau outputs. It is NOT yet a web application.** There is no frontend, no API, no Next.js, no FastAPI. That is the single biggest gap vs. the LiftLab 2.0 vision.

**Evidence gathered this session:**
- `python -m pytest -q` → **12 passed in 9.50s** ✅
- Dependencies present: Python 3.12.5, pandas/numpy/scipy/statsmodels/sklearn/duckdb/pyarrow/matplotlib, scikit-uplift 0.7.1
- Live warehouse `data/liftlab.duckdb` contains all 15 tables (raw, staging, marts) fully populated, including `raw.criteo` (14M rows) and `raw.hillstrom` (64k rows)

---

## 1. Phase 0 — Design skill/plugin availability (verified, not assumed)

I checked `~/.claude/` and the loaded skill manifest directly. **None of the four requested marketplace plugins are installed in this environment:**

| Requested plugin | Marketplace | Status |
|---|---|---|
| Impeccable | `pbakaus/impeccable` | ❌ NOT installed |
| Taste Skill | `Leonxlnx/taste-skill` | ❌ NOT installed |
| Emilkowalski Skills | `emilkowalski/skills` | ❌ NOT installed |
| Anthropic Frontend Design | `anthropics/skills` | ❌ NOT installed (no `frontend-design` skill loaded) |

`~/.claude/` contains no `plugins/` directory. To install them, **you** (I can't run interactive `/plugin` commands) would run, in the Claude Code prompt:

```
/plugin marketplace add pbakaus/impeccable
/plugin install impeccable@impeccable
/plugin marketplace add Leonxlnx/taste-skill
/plugin install taste-skill@taste-skill
/plugin marketplace add emilkowalski/skills
/plugin install emil@emilkowalski
/plugin marketplace add anthropics/skills
/plugin install example-skills@anthropic-agent-skills
```

**Design resources that ARE available right now** and will be used instead/in addition:
- `dataviz` skill — directly relevant to every chart, KPI tile and dashboard; covers palette, accessibility (light+dark), chart-type heuristics. **This is the most important one for the website and it is present.**
- `anthropic-skills:*` set (incl. `skill-creator`, `pptx`, `docx`, `pdf`, `artifacts-builder`-adjacent tooling)
- Figma MCP + Claude Artifacts MCP (design-to-code, visual generation) if we want them

---

## 2. Phase 1 — Capability audit (with evidence)

Status legend: **COMPLETE / PARTIAL / MISSING / BROKEN / NEEDS IMPROVEMENT**

### 2.1 Data & warehouse

| Capability | Status | Evidence / file |
|---|---|---|
| Hillstrom ingestion (64k) | **COMPLETE** | `liftlab/data.py`; `raw.hillstrom` present, staging = 64,000 rows |
| Criteo ingestion (14M) | **COMPLETE** | `liftlab/uplift.py::load_criteo` + `sql/03_criteo.sql`; `raw.criteo` = 13,979,592 rows live |
| DuckDB schema (staging/marts) | **COMPLETE** | `sql/01_staging.sql`, `sql/02_marts.sql`; 15 tables materialized |
| `GROUP BY CUBE` data mart | **COMPLETE** | `marts.campaign_cube`, grand total (grouping_id=15) = 64,000 ✓ |
| Data loading reproducibility | **COMPLETE** | `scripts/run_pipeline.py`, `make fast` / `make run`, `LIFTLAB_DATA` env override |

### 2.2 Statistics / A/B testing

| Capability | Status | Evidence |
|---|---|---|
| Welch t-test | **COMPLETE** | `stats.welch_test`; `test_welch_matches_scipy` passes (matches scipy to 1e-9) |
| Proportion test (Criteo) | **COMPLETE** | `uplift.prop_diff` |
| Bootstrap CI | **COMPLETE** | `stats.bootstrap_diff_ci` |
| Sample Ratio Mismatch | **COMPLETE** | `stats.srm_check`; `test_srm_flags_broken_split` passes |
| CUPED | **COMPLETE** | `stats.cuped_adjust`; `test_cuped_reduces_variance_and_keeps_estimate` passes (θ≈0.6 recovered, variance cut >80% on synthetic) |
| Holm-Bonferroni | **COMPLETE** | `stats.holm`; `test_holm_is_monotone_and_bounded` passes |
| Power / MDE / sample size | **COMPLETE** | `stats.mde_proportion`, `n_per_arm_*`; `test_power_formulas_agree` + `test_power_is_real_by_simulation` pass |
| Delta-method guardrail (ratio metric) | **COMPLETE** | `stats.ratio_delta_test`; `test_ratio_delta_ci_covers_truth` passes |
| Segment/heterogeneity analysis | **COMPLETE** | `readout.run` segment loop with Holm over 28 comparisons |
| Experiment **design studio** (interactive planner + registration doc generator) | **PARTIAL** | Math exists in `stats.py`; a static pre-reg exists (`docs/prereg_hillstrom.md`). No interactive hypothesis builder / registration generator (Phase 3A). |

### 2.3 Uplift ML

| Capability | Status | Evidence |
|---|---|---|
| S-learner | **COMPLETE** | `uplift.fit_and_score` (sklift `SoloModel`); `test_uplift_model_beats_random` passes |
| T-learner | **COMPLETE** | sklift `TwoModels`; test passes |
| Random baseline | **COMPLETE** | included in scoring |
| Qini curve + AUC | **COMPLETE** | sklift `qini_auc_score/qini_curve`; live `marts.uplift_models` |
| Uplift by decile | **COMPLETE** | `marts.uplift_deciles` |
| Held-out evaluation | **COMPLETE** | 40% test split in `fit_and_score` (n_test ≈ 799k) |
| X-learner | **MISSING** | requested as optional comparison (Phase 4) |
| Treatment-only baseline | **MISSING** | requested (Phase 4) |
| Feature importance / SHAP | **MISSING** | requested (Phase 4 explainability) |
| Individual/segment uplift explanations | **MISSING** | requested (Phase 4) |
| Uncertainty estimates on uplift | **MISSING** | point estimates only |
| Interactive targeting interface | **MISSING** | no UI (Phase 4/7) |

### 2.4 Sequential testing

| Capability | Status | Evidence |
|---|---|---|
| Peeking simulation | **COMPLETE** | `sequential.py`; `test_peeking_inflates_and_obf_controls_false_positives` passes |
| O'Brien-Fleming-style boundary (calibrated) | **COMPLETE** | `sequential.calibrate_obf`; live result 4.93% vs 5% target |

### 2.5 Data quality & automation

| Capability | Status | Evidence |
|---|---|---|
| Data-quality checks | **COMPLETE** (7, not "7 existing" — count verified) | `sla.py::run_checks`, all 7 pass in `summary.json` |
| Tableau CSV extracts | **COMPLETE** | `export.py`; **11** CSVs present in `exports/` (matches the "11 extracts" claim) |
| GitHub Actions CI | **COMPLETE** (as written) | `.github/workflows/ci.yml` runs pytest + fast pipeline. ⚠️ Not verified *running green on GitHub* — this is not a git repo locally (`git` reports not-a-repo), so Actions has never actually executed here. |
| Weekly refresh | **COMPLETE** (as written) | `.github/workflows/weekly.yml` |
| Experiment / model **versioning** | **PARTIAL** | tables stamp `built_at`; no dataset/model/config version identity (Phase 9) |
| Logging / structured error handling | **PARTIAL** | pipeline prints step timings; no real logging |

### 2.6 Reporting / presentation

| Capability | Status | Evidence |
|---|---|---|
| Stakeholder memo | **COMPLETE** | `reports/memo.md` |
| Slide deck | **COMPLETE** (needs Node to rebuild) | `reports/liftlab_deck.pptx`, `scripts/build_deck.js` (pptxgenjs) |
| Static charts | **COMPLETE** | `liftlab/charts.py` → 5 PNGs in `reports/figures/` |
| Tableau dashboards (published) | **MISSING / guide-only** | `docs/tableau_dashboard.md` is a build guide; no published workbook, correctly not claimed as published |

### 2.7 The website (the 2.0 vision)

| Capability | Status |
|---|---|
| Next.js / TypeScript / Tailwind frontend | **MISSING** (nothing exists) |
| FastAPI backend wrapping the engine | **MISSING** |
| All 8 required pages (Overview … Data Mgmt) | **MISSING** |
| Interactive controls wired to real compute | **MISSING** |
| Campaign Impact / ROI Simulator | **MISSING** (Phase 5) |
| Experiment Monitoring Centre | **MISSING** (Phase 6) |
| Report export (PDF/CSV from UI) | **MISSING** (Phase 7) |

---

## 3. Phase 2 — Verification of existing results

### ✅ Hillstrom — matches README/memo exactly
Queried live `marts.arm_summary`:
- Control conversion **0.5726%**, women's **0.8837%**, men's **1.2531%**
- Men's abs lift **+0.6805 pts**, 95% CI **[0.500, 0.861]** (`summary.json` primary)
- Guardrail (spend per buyer) does not move; SRM p=0.90

All consistent with the README's "0.57% → 1.25%, +0.68 pts, CI 0.50–0.86". **Verified true.**

### ✅ Sequential testing — matches
Live `marts.peeking_simulation`: naive daily peeking **27.6%**, fixed horizon **4.85%**, sequential **4.93%**; power 77.9% (fixed) vs 76.1% (sequential). Consistent with README's "27% / 5% / 4.9%, 76% vs 78%". **Verified true.**

### ⚠️ Criteo uplift — DISCREPANCY FOUND (documented, not hidden)
The README **and** the memo cite **Qini AUC 0.086** and **29.4 extra visits per 1,000** for the top-30% S-learner (T-learner 0.079). The **live warehouse and `reports/summary.json` instead show:**

| Metric | README/memo claim | Live/stored actual |
|---|---|---|
| S-learner Qini AUC | 0.086 | **0.0768** |
| T-learner Qini AUC | 0.079 | **0.0724** |
| Extra visits/1,000, top 30% | 29.4 | **26.06** |
| Extra visits/1,000, random | 10.6 | **9.46** |

**The relative story is unchanged** (model ≫ random; ~83% of effect in top 30% — `0.3 × 26.06/9.46 ≈ 0.83`, same as the claimed 83%; top decile carries most of the lift). Only the *absolute* AUC differs.

**Most likely cause:** the prose numbers were written from an earlier pipeline run (different Criteo sample size / seed / `test_frac`), while the committed `summary.json` + DuckDB reflect a later re-run at the current config (2M-row sample, seed 7, `test_frac=0.4`, n_test≈799k). Uplift AUC on a single historical test is sensitive to sample and split.

**Action (do NOT fudge numbers):** re-run the Criteo step once to get a canonical figure, then make the README/memo cite the *actual* produced number (and pin sample/seed so it's reproducible).

**✅ RESOLVED (2026-12-22):** Re-ran the uplift fit from the committed code on the 2M-row sample (seed 7, `test_frac=0.4`, n_test=799,178) — reproduced exactly: **S-learner Qini AUC 0.0768, top-30% 26.06, random 9.46; T-learner 0.0724**. Updated `README.md` and `reports/memo.md` to cite **0.077 / 26.1 / 9.5** (and top-decile lift 5.8 pts, verified from `marts.uplift_deciles`). The ~83% concentration claim is unchanged (`0.3 × 26.06/9.46 ≈ 0.83`). No `summary.json`/warehouse numbers were altered; only stale prose was corrected to match the reproducible output.

---

## 4. Architecture (as-is) & dependencies

```
liftlab/   stats · readout · uplift · sequential · sla · export · charts   (pure Python, array-in/array-out)
sql/       01_staging · 02_marts(CUBE) · 03_criteo
scripts/   run_pipeline.py · deck_data.py · build_deck.js(node)
data/      liftlab.duckdb (live) · raw/*.parquet · sklift/*.csv.gz
exports/   11 Tableau CSVs
reports/   memo · readouts(json/md) · sla.md · figures/*.png · deck.pptx · summary.json
docs/      prereg · tableau guide
tests/     test_stats.py · test_pipeline.py (12 tests, green)
.github/   ci.yml · weekly.yml
```
**Deps:** pandas, numpy, scipy, statsmodels, scikit-learn, scikit-uplift, duckdb, pyarrow, matplotlib, pytest (+ Node/pptxgenjs for deck only). Clean, no bloat, no paid services, no secrets.

**Strengths:** honest stats, ground-truth tests, clean separation (functions take plain arrays → trivially API-wrappable), real data, reproducible pipeline.

---

## 5. Risks & technical debt

1. **Not a git repo locally** → CI/weekly workflows have never actually run; `git init` + first push needed before any "CI is green" claim is truthful.
2. **Criteo prose/actual mismatch** (§3) — fix by re-running + updating prose to the real number.
3. **No API boundary yet** — the engine is import-only; a FastAPI layer must not duplicate logic, just wrap `liftlab/*`.
4. **Criteo full run downloads ~310 MB + fits on 2M rows** — too heavy for a request/response web call. The website must read **pre-computed marts** (already in DuckDB), computing live only for cheap things (power/MDE/ROI/Hillstrom readouts).
5. **Reproducibility of ML** — seed is fixed but there's no stored model/dataset/config version stamped onto results (Phase 9).
6. **No explainability** — feature importance/SHAP absent; must be labelled *predictive*, not causal.
7. **Windows dev + Vercel deploy** — backend hosting for FastAPI is unspecified; Vercel hosts the Next.js front easily but Python needs a separate free host or local run (Phase 7 says don't add paid infra).

---

## 6. Recommended development order

1. **Stabilize & make honest** (small, high value): `git init` + initial commit; re-run Criteo and reconcile the 0.077/26.1 numbers in README+memo; pin sample/seed. *(no new features, removes the only correctness blemish)*
2. **FastAPI backend** wrapping `liftlab/*` + DuckDB reads — the contract the whole site needs. Design endpoints (power/MDE/registration), Analysis (Hillstrom readout), Uplift (serve marts + live targeting on held-out), Simulator (ROI), Monitoring, Data mgmt. Add API tests.
3. **Next.js + Tailwind shell** (nav, 8 page routes, design system using `dataviz` palette) with Overview + Data Management first (read-only, proves the wire).
4. **Interactive pages** one at a time, each wired to real compute: Experiment Design → Analysis → Uplift Intelligence → **Campaign Simulator (new)** → Monitoring → Reports.
5. **Phase 4 ML upgrades** (X-learner, treatment-only, feature importance/SHAP, uncertainty) behind the Uplift page.
6. **Phase 9** versioning + logging; **Phase 8** Tableau workbook build (guide → actual, publish is your manual step); **Phase 10** docs.

Each step: run tests, keep the app usable, no fabricated numbers.

---

## 7. Status summary (one line each)

- **COMPLETE:** data ingestion (both), DuckDB schema+cube, Welch/proportion/bootstrap/SRM/CUPED/Holm/power/MDE/delta-guardrail, segment analysis, S- & T-learner + Qini + deciles + held-out eval, peeking + OBF boundary, 7 data checks, 11 Tableau extracts, memo, deck, charts, CI/weekly YAML (unexecuted).
- **PARTIAL:** experiment design studio (math yes, interactive/registration no), versioning, logging.
- **NEEDS IMPROVEMENT:** reconcile Criteo numbers; `git init` so CI can run.
- **MISSING:** entire web app (Next.js + FastAPI, 8 pages), Campaign ROI Simulator, Monitoring Centre, X-learner/treatment-only, feature importance/SHAP/uncertainty, interactive targeting, UI report exports, published Tableau workbook.

**Nothing is BROKEN.** The foundation is strong; 2.0 is overwhelmingly an *additive* build (API + website + 3 new analytical modules), not a rewrite.
