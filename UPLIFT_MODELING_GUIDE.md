# Uplift Modeling Guide

How LiftLab estimates **who the ad moves** on the Criteo randomized ad test, how the
models are compared, how their rankings are explained, and — just as important — what
these numbers do *not* prove.

All figures below are from the committed 2M-user run (`scripts/build_uplift.py`, Criteo
sample seed 7, train/test split seed 0, held-out `n = 799,178`). Reproduce with:

```bash
python scripts/run_pipeline.py            # full pipeline (loads Criteo once, ~310 MB)
python scripts/build_uplift.py            # just the uplift + explain marts, from the built warehouse
python scripts/build_uplift.py --sample 500000   # faster, for iteration
```

Code: `liftlab/uplift.py` (models, metrics, uncertainty) and `liftlab/explain.py`
(importance, SHAP, distribution, contrast). Served by the API under `/api/uplift/*`
and rendered on the **Uplift Intelligence** page.

---

## 1. The problem

The Criteo test is a randomized experiment: ~85% of users were shown an ad (treatment),
~15% were not (control), and we observe whether each user later **visited** the site.
On average the ad lifts visits — but a marketing team can only afford to target some
users. An **uplift** (a.k.a. CATE — Conditional Average Treatment Effect) model estimates,
per user `x`, how much the ad changes their visit probability:

```
tau(x) = E[visit | x, treated] - E[visit | x, control]
```

so budget goes to users the ad actually *moves*, not users who would have visited anyway.

> **Measured outcome is a site visit, not a purchase or revenue.** Everything on this page
> is about incremental visits. Turning visits into money is a separate, assumption-laden
> step handled (and clearly flagged) by the Campaign Simulator.

---

## 2. Models

Five rankers are fit on one training split and all evaluated on the same held-out split
(`liftlab/uplift.py::fit_and_score`). All base learners are
`HistGradientBoostingClassifier`/`Regressor` with fixed seeds, so runs are reproducible.

| Model | What it does | How uplift is scored |
|---|---|---|
| **S-learner** | one model with `treatment` as a feature | `p(visit \| x, treat=1) − p(visit \| x, treat=0)` |
| **T-learner** | a separate outcome model per arm | `mu1(x) − mu0(x)` |
| **X-learner** | cross-fitted effects (see below) | blended `tau0`/`tau1`, weighted by propensity |
| **Treatment-only** | response model on treated users only | `p(visit \| x, treat=1)` — a baseline, **not** an uplift model |
| **Random** | shuffle | the floor; Qini should sit at ~0 |

**X-learner** (Künzel et al. 2019), implemented in `uplift.xlearner_scores` because
scikit-uplift 0.7.1 ships no X-learner:

1. Fit outcome models `mu0` (control), `mu1` (treated).
2. Impute per-unit effects: for a treated user `D1 = y − mu0(x)`; for a control user
   `D0 = mu1(x) − y`.
3. Fit effect models `tau1` on `D1` (treated), `tau0` on `D0` (control).
4. Blend: `tau(x) = p·tau0(x) + (1−p)·tau1(x)`, with `p` the treated share. Cross-fitting
   is designed to help exactly when arms are very unbalanced — as Criteo's 85/15 split is.

**Treatment-only** is deliberately naive: it ranks users *likely to visit if treated*,
many of whom would visit anyway. It is included because **beating it is the entire point
of uplift modeling** — and, as the results show, that is harder than it looks.

---

## 3. Evaluation

We never trust in-sample fit. Every metric is computed on the held-out split.

- **Qini AUC** — area between the model's Qini curve (cumulative incremental visits as you
  target best-first) and the random line. Higher = the ranking concentrates the ad's real
  effect in the top-scored users. Primary metric here.
- **AUUC** — area under the uplift curve; a related ranking-quality score.
- **Uplift @ top-k** — observed incremental visit rate in the best-ranked `k` fraction.
- **Train→test Qini gap** — Qini on the training set vs the held-out set, as an
  overfitting diagnostic.
- **Held-out policy evaluation** — the targeting slider interpolates the real held-out Qini
  curve to answer "target the top X% → what share of the total effect, and how many times
  better than random?" (`/api/uplift/targeting`).
- **Bootstrap 95% CIs** — 200 resamples of the held-out rows, re-scoring the fixed
  predictions (no refit), percentile CI for Qini and uplift@top-k (`uplift._bootstrap_ci`).

### Results (held-out, n = 799,178)

| Model | Qini AUC | 95% CI | AUUC | Train Qini | Extra visits / 1k (top 30%) |
|---|---|---|---|---|---|
| Treatment-only | **0.0778** | [0.068, 0.090] | 0.0308 | — | 27.6 |
| S-learner | 0.0768 | [0.065, 0.088] | 0.0303 | 0.107 | 26.1 |
| X-learner | 0.0755 | [0.064, 0.087] | 0.0298 | 0.143 | 26.2 |
| T-learner | 0.0724 | [0.062, 0.084] | 0.0286 | 0.189 | 26.3 |
| Random | −0.0018 | [−0.010, 0.006] | −0.0007 | — | 10.5 |

**Targeting the top 30% by S-learner score** captures **84%** of all the incremental visits
the ad causes, at **2.79×** the efficiency of random targeting (26.1 vs 9.5 extra visits per
1,000). The observed lift by decile is sharply concentrated: **decile 1 ≈ +5.8 points**,
deciles 2–10 flat near zero.

### Two honest conclusions a reviewer should notice

1. **The response baseline is competitive.** Treatment-only edges the CATE learners on Qini
   (0.0778 vs 0.0768), and the CIs overlap heavily — they are statistically
   indistinguishable. On this dataset a visit is driven largely by baseline propensity, so
   "likely to visit" and "movable by the ad" rank users almost the same way. That is a real
   finding, not a modeling failure, and it is why LiftLab reports the baseline instead of
   hiding it: **always check a cheap response model before paying for a CATE model.**
2. **The T-learner overfits most.** Its train Qini (0.189) is far above its held-out Qini
   (0.072); the S-learner's gap is the smallest. With 12 features and an 85/15 split, fitting
   two independent arm models (the control arm especially) is the least data-efficient choice.
   The held-out Qini already discounts this — which is the whole reason we evaluate out of
   sample. **The best CATE learner here is the S-learner.**

---

## 4. Explainability

`liftlab/explain.py`, served under `/api/uplift/importance|shap|distribution|contrast`,
computed for the three CATE learners (S, T, X). The baselines are not interpreted.

> **Predictive, not causal.** Every attribution below explains *why the model ranks a user
> as movable*. A feature can dominate the ranking without causing the treatment response —
> it may proxy for baseline behaviour, or merely correlate with who happened to be easy to
> move in this one historical test. LiftLab never calls an important feature a cause. (The
> Criteo features `f0…f11` are anonymized, which makes this discipline easy to keep.)

- **Permutation importance on the real CATE** — shuffle a feature, measure how much the
  model's own per-user uplift prediction moves (mean |Δτ|), averaged over repeats.
  Model-agnostic and computed on the *actual* model, not a proxy. For the S-learner the
  ranking is led by **f8 (27%), f2 (22%), f6 (17%)**.
- **SHAP** — SHAP's tree support does not cover the uplift meta-learners directly, so we fit
  a faithful `HistGradientBoostingRegressor` **surrogate** to the model's uplift score and
  run `shap.TreeExplainer` on it. We say so in the UI. Global mean|SHAP| for the S-learner is
  led by **f8, f3, f6** — cross-method agreement with permutation importance on f8/f6.
- **Local explanations** — per-feature SHAP for example customers (highest / median / lowest
  predicted uplift). The highest-uplift example scores **+17.6 points** against a 0.6-point
  baseline, with f3/f6/f2 pushing it up.
- **Treatment-effect distribution** — histogram of per-user predicted τ. Most users sit near
  zero; a right tail of genuinely movable users is what targeting exploits.
- **Feature contrast** — mean feature value in the top-10% vs bottom-10% predicted-uplift
  segment (gap in SDs). Descriptive: it says what the high-uplift group *looks like*, not
  what causes the effect.

---

## 5. Uncertainty & reliability

- **Bootstrap CIs** on every model's Qini and uplift@top-k (above) — the honest way to read
  the leaderboard is "the top four overlap," not "model A beat model B by 0.004."
- **Train vs held-out** Qini surfaces overfitting per model.
- **Per-decile CIs and a reliability flag** — each decile's observed uplift carries a
  two-proportion 95% CI; deciles with thin treated-or-control support are flagged and
  rendered faded, because their point estimate is not trustworthy.
- **Random as a calibration floor** — its Qini near 0 (−0.002) confirms the pipeline isn't
  manufacturing signal from noise.

---

## 6. Assumptions & limitations

- **Randomized treatment.** Criteo is an RCT, so `tau(x)` is identified without a
  no-unmeasured-confounders assumption. On observational data these models would need a
  propensity/ignorability story LiftLab does not claim.
- **One historical test.** Rankings are predictive on *this* experiment. Before cutting
  spend, validate on a fresh holdout: target the top 30% for one group, everyone for another,
  and compare measured lift.
- **Visit ≠ value.** See §1. Do not read "extra visits" as revenue.
- **Sampling.** Models are fit on a 2M-user sample of the 14M for tractable, reproducible
  runs; the full-population readout (`readout_at_scale`) uses SQL aggregates over all 14M.
- **Anonymized features.** `f0…f11` have no business meaning published, so importance/SHAP
  are illustrative of *method*, not a named-driver story.
- **Surrogate SHAP.** SHAP explains a surrogate of the uplift score, not the meta-learner's
  internals; it is faithful to the score surface but is a model of a model.

---

## 7. Interview cheat-sheet

- *Prediction vs treatment effect?* A response model predicts `p(visit)`; an uplift model
  predicts the **difference** `p(visit|treat) − p(visit|control)`. Here they rank similarly —
  which is itself the lesson.
- *Why Qini?* It rewards putting the real incremental effect early in the ranking; AUC on the
  outcome would reward predicting visits, not uplift.
- *Why is random a useful baseline?* Qini ≈ 0 for random proves the models carry signal and
  calibrates the metric's zero.
- *S vs T vs X?* S shares data across arms (most efficient here, smallest overfit gap);
  T fits arms independently (overfits most on the small control arm); X cross-fits to be
  robust to the 85/15 imbalance. Judge by held-out Qini, not by which sounds fanciest.
- *Biggest caveat?* Importance is predictive, not causal; and the response baseline is within
  noise of the CATE learners, so the business case for a complex model here is weak.
