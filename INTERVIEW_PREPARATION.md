# Interview Preparation

Defensible answers grounded in LiftLab's **actual** implementation and **actual,
reproducible** results — not textbook generalities. Each answer points at the
code and the number. Skim the elevator pitch, then the Q&A.

**Elevator pitch.** LiftLab reads two public randomized marketing experiments
the way an analytics team would: who to email, who to show ads to, and when a
result can be trusted. It's a Python/SQL engine over a 14M-row DuckDB warehouse,
wrapped in a FastAPI + Next.js app. It covers experiment design, A/B readout with
proper variance handling, uplift (CATE) modelling with five rankers and
explainability, a sequential-testing study, an honest ROI simulator, and
full reproducibility (dataset/model/run versioning). 62 tests, no fabricated
numbers.

**Headline numbers (reproducible).**
- Men's email: conversion **0.57% → 1.25%**, **+0.68 pts**, 95% CI **[0.50, 0.86]**, +$0.77/customer; spend-per-buyer guardrail held.
- Criteo uplift: held-out (n_test **799,178**) S-learner **Qini 0.0768** [0.065, 0.088]; top-30% targeting captures **84%** of the incremental visits, **2.79×** random; decile-1 observed lift **+5.8 pts**.
- Peeking: naive daily looks turn a 5% false-positive rate into **~27%**; the sequential boundary holds it at **~4.9%**.

---

### 1. Why was LiftLab built?
To demonstrate end-to-end causal measurement for marketing: not "which campaign
correlated with sales," but "which campaign *caused* incremental outcomes, in
whom, and is it worth the spend." It ties together the skills that question needs
— experiment design, statistics, SQL at scale, ML for heterogeneous effects, and
turning that into a business decision — on real data, with the honesty guardrails
that separate real causal work from dashboards that overclaim.

### 2. Why randomized experiments (not observational modelling)?
Because random assignment makes treatment **independent of confounders**, so a
plain difference in means is an **unbiased** causal estimate — no need to assume
you've measured and adjusted for every confounder. Both datasets are RCTs. The
observational alternative always leaves the question "what did you fail to
control for?"; randomization answers it by design. LiftLab still *guards* the
one thing randomization can't fix — broken logging — with a sample-ratio check
(`srm_check`, flagged at p < 0.001).

### 3. How is sample size calculated?
For a proportion, `n_per_arm = 2z²·p̄(1−p̄)/δ²` where `z = z_{1−α/2} + z_{power}`,
`δ` is the minimum detectable effect, `p̄` the average rate (`stats.n_per_arm_proportion`);
continuous metrics use `n = 2(z·σ/δ)²`. The key intuition: **n scales as 1/δ²**,
so halving the effect you want to catch quadruples the sample. With unequal
allocation the **smallest arm governs power**, so `design.plan()` scales the total
so the smallest arm still reaches `n_per_arm` — otherwise you'd overstate power.

### 4. What does CUPED do?
CUPED reduces variance using a **pre-experiment** covariate: `y_adj = y − θ(x − x̄)`,
with `θ` from the pooled regression of `y` on `x` (`stats.cuped_adjust`). Because
`x` was measured *before* randomization, it's independent of assignment, so the
adjustment leaves the treatment-effect estimate **unbiased** while removing the
variance `x` explains — a tighter CI from the same sample. The correctness point
interviewers probe: `θ` is estimated on the **pooled** sample, not per arm, or
you'd bias the estimate.

### 5. Why is the Holm correction necessary?
Reading multiple arms/metrics each at α = 0.05 inflates the family-wise
false-positive rate (two arms ≈ 10%, and so on). **Holm–Bonferroni**
(`stats.holm`) controls the family-wise error rate with a step-down procedure
that's uniformly more powerful than plain Bonferroni: sort p-values, scale the
k-th by `(m−k+1)`, enforce monotonicity. We apply it across arms/metrics read
together, so a "win" has to survive correction before it drives a decision.

### 6. What is uplift modelling?
Modelling the **conditional average treatment effect** τ(x) = E[Y|T=1,X] −
E[Y|T=0,X] — the *incremental* effect of treatment for a user with features x —
rather than the outcome level. It answers "who is **moved** by the ad," not "who
is **likely to visit**." LiftLab fits five rankers (`liftlab/uplift.py`): three
meta-learners — **S-learner** (one model, treatment as a feature), **T-learner**
(a model per arm, differenced), **X-learner** (cross-fitted imputed effects) —
plus two baselines (§9). Details in `UPLIFT_MODELING_GUIDE.md`.

### 7. Prediction vs. causal treatment effect — the difference?
A response model predicts **P(visit)**; an uplift model predicts the **change in
P(visit) caused by treatment**. They can rank people completely differently: a
user who'd visit anyway has high predicted response but zero uplift. LiftLab's
sharpest honest finding makes this concrete — on Criteo, the **Treatment-only
response baseline** (ranks by likely-to-visit) nearly ties the CATE learners on
Qini (0.0778 vs 0.0768), because on *this* outcome "likely to visit" ≈ "movable."
We surface that rather than hide it. And all feature attribution
(`liftlab/explain.py`) is labelled **predictive, not causal**: an "important"
feature means the model leans on it to rank, **not** that it causes the response.

### 8. How does Qini AUC work?
The **Qini curve** plots cumulative *incremental* outcomes (treated response
minus control response, scaled) as you target from highest to lowest predicted
uplift. A good model front-loads the gains, bowing above the random diagonal.
**Qini AUC** is the area between the curve and that diagonal — one number for
ranking quality (random ≈ 0). We also report **AUUC** and bootstrap CIs
(`qini_auc_score`, `uplift_auc_score` from scikit-uplift). Criteo S-learner:
Qini 0.0768, AUUC 0.0303, both evaluated on the **held-out** split.

### 9. Why is random targeting a useful baseline?
Because it's the **honest floor**: if a fancy uplift model can't beat targeting
people at random, it adds no value. Its Qini sits at ~0 (Criteo Random: −0.0018),
so it calibrates the scale — "is 0.0768 good?" only means something against 0.
LiftLab also keeps a **treatment-only response baseline** as a *second,
harder* floor; a CATE model has to beat *both* to justify its complexity, and on
Criteo that second bar is nearly as high as the models (§7).

### 10. Why does daily peeking increase false positives?
Each look is another chance to cross p < 0.05 by noise; stopping at the first
crossing is multiple testing without correction. In 10,000 simulated A/A tests
(`liftlab/sequential.py`), looking **once** gives ~5% false positives, but
**looking daily and stopping early** gives **~27%** — about 5× inflation. The
test statistic takes a random walk; peeking lets you stop it at a lucky high.

### 11. How does sequential testing work?
It spends your error budget across many looks so the **overall** false-positive
rate stays at 5%. LiftLab uses an **O'Brien-Fleming-style** boundary: stop the
first day `|z| > c/√t`, where `t` is the fraction of the horizon elapsed — a
*stricter* threshold early (when little data has accrued), relaxing to the normal
cutoff at the end. The constant `c` is **calibrated by simulation** so the null
rejection rate is exactly 5%. Result: false positives held at ~4.9% while still
stopping real wins about a week early, at a tiny power cost (~76% vs ~78%).

### 12. How do results become business recommendations?
Through the **Campaign Simulator** (`liftlab/simulator.py`) — and carefully. It
takes a *measured* incremental rate and projects conversions, revenue, spend,
ROAS, ROI and a break-even transaction value, comparing targeting strategies
(top-10/20/30% vs full audience vs random). The honesty rule is load-bearing:
**Criteo measures a visit, not a purchase**, so revenue is a *projection* resting
on an explicit, caller-supplied `value_per_conversion`, and every assumption is
echoed back. A two-way sensitivity heatmap (±50% on rate and value) shows how
fragile the case is. The recommendation — e.g. "target the top 30% by uplift" —
is made only when it survives both statistical significance (after Holm) and the
business math, with guardrails intact.

### 13. Limitations and assumptions?
- **Measured ≠ assumed:** Criteo's outcome is a *visit*; all money figures are projections, never measurements.
- **CATE attribution is predictive, not causal:** feature importance/SHAP explain the ranker, not the mechanism; Criteo features are anonymized `f0…f11`.
- **The complex-model case is weak here:** the response baseline ties the CATE learners, so on this data a simple model may be the right call — reported, not spun.
- **Power math assumes balanced arms and the stated baseline;** a wrong baseline moves the MDE.
- **Standard causal assumptions:** valid randomization and no interference (SUTVA).
- **Reproducibility is real but models aren't pickled** — they're regenerated deterministically from the saved `RunConfig` + seed (`reproducible_from` in the model registry).

---

## Likely follow-ups

- *"Why S-learner over X-learner?"* — On held-out Qini they're within noise (0.0768 vs 0.0755), but the T-learner overfits most (train Qini 0.189 vs test 0.072) and the S-learner has the smallest train→test gap, so it's the most trustworthy CATE learner here. Chosen on **held-out** evidence, not assumption.
- *"How do you know the number isn't cherry-picked?"* — Every result is reproducible from a versioned config + seed; the warehouse, `reports/summary.json`, and the model registry all agree, and I corrected an earlier over-stated Qini (0.086 → 0.077) rather than keep the prettier number.
- *"Scale?"* — The 14M-row readout runs in-process in DuckDB in seconds; model fitting is on a reproducible 2M sample (seed 7), evaluated on an 800k held-out split.
- *"What would you do next?"* — Validate the targeting policy on a fresh holdout / a new flight before cutting spend; the offline Qini is necessary, not sufficient.

See also: `STATISTICAL_METHODOLOGY.md`, `UPLIFT_MODELING_GUIDE.md`,
`EXPERIMENT_DESIGN_GUIDE.md`, `ARCHITECTURE.md`.
