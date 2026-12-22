# Statistical Methodology

Every method here is implemented in `liftlab/stats.py` (A/B readout) and
`liftlab/sequential.py` (peeking), and tested in `tests/test_stats.py` against
simulated data with known properties. This document explains *what* each method
does, *why* it is used, and *where* the code lives.

Numbers quoted are the real, reproducible results from the Hillstrom and Criteo
readouts (`reports/summary.json`); uplift specifics are in `UPLIFT_MODELING_GUIDE.md`.

---

## 1. The unit of analysis and randomization

Both datasets are **randomized experiments**, so a simple difference in means is
an unbiased estimate of the average treatment effect — no confounding to adjust
for. The randomization unit is the **customer/user**. This matters for ratio
metrics (§6): spend-per-buyer is not a per-user average, so its variance needs
the delta method.

## 2. Sample-ratio mismatch (SRM) — `srm_check`

Before reading any result, check the arms are the size randomization promised. A
chi-square test compares observed arm counts to the planned split; we flag
**p < 0.001** as a mismatch (`srm_detected`). A mismatch means randomization or
logging is broken and the test must not be read — a tiny imbalance in *counts*
signals a bias that can dwarf the effect. Hillstrom's three arms are ~1/3 each
and pass.

## 3. Difference in means with a Welch interval — `welch_test` / `compare`

The primary readout is a difference in means with an unequal-variance (Welch)
confidence interval. Welch is used even for 0/1 conversion metrics because the
two arms have different variances (different means ⇒ different Bernoulli
variance), and it degrades gracefully to the pooled case when they match.

**Result:** the men's email raised conversion from **0.57% → 1.25%**, a **+0.68
percentage-point** absolute lift, 95% CI **[0.50, 0.86] pts**, p ≪ 0.001. The
women's email: 0.57% → 0.88%.

## 4. Bootstrap intervals for skewed metrics — `bootstrap_diff_ci`

Spend is heavily zero-inflated and right-skewed, so a normal-theory interval on
the mean is suspect. A **percentile bootstrap** (resample each arm with
replacement `n_boot` times, take the 2.5/97.5 percentiles of the difference)
makes no normality assumption. Used for the spend readout; the men's email added
**+$0.77 per customer**.

## 5. CUPED (variance reduction) — `cuped_adjust`

CUPED removes the part of the outcome explained by a **pre-experiment**
covariate `x` (here, prior history): `y_adj = y − θ(x − x̄)`, with `θ` from the
pooled regression of `y` on `x`. Because `x` was measured **before**
randomization, it is independent of assignment, so subtracting it leaves the
treatment-effect estimate **unbiased** while shrinking its variance — a tighter
CI from the same sample. The key correctness point: `θ` is estimated on the
pooled sample, not per arm.

## 6. Guardrail with the delta method — `ratio_delta_test`

Spend-per-buyer is a **ratio of two random quantities** (Σspend / Σbuyers), and
buyers are not the randomization unit. The delta method propagates the variance
of numerator and denominator (including their covariance) to the ratio. We use
it as a **guardrail**: ship only if the guardrail's CI rules out a material
regression. Hillstrom's spend-per-buyer did not move — the lift is incremental
volume, not a shift in basket composition.

## 7. Multiple testing — `holm`

Reading several arms/metrics at once inflates the false-positive rate. The
**Holm–Bonferroni** step-down procedure controls the family-wise error rate
while being uniformly more powerful than plain Bonferroni: sort the p-values,
scale the k-th smallest by `(m−k+1)`, enforce monotonicity, cap at 1. Applied
across the arms/metrics read together so a "win" survives correction.

## 8. Power, sample size and MDE — `n_per_arm_*`, `mde_proportion`

Design-time planning (see `EXPERIMENT_DESIGN_GUIDE.md`):

- **Sample size** for a proportion: `n = 2z²·p̄(1−p̄)/δ²` with `z = z_{1−α/2} + z_{power}`.
- **MDE** inverts it: the smallest effect a given `n` can detect at the target α and power.
- A continuous metric uses the SD form `n = 2(z·σ/δ)²`.

These make the trade-off explicit: halving the detectable effect quadruples the
sample. **Statistical significance is reported separately from business
significance** — a detectable effect may still be too small to be worth
shipping, which is what the Campaign Simulator is for.

## 9. Sequential testing / peeking — `liftlab/sequential.py`

Looking at a test repeatedly and stopping at the first p < 0.05 is **multiple
testing in disguise**. We simulate 28-day tests (10,000 A/A and 10,000 with a
real +1pt lift) under three rules:

| Rule | False-positive rate (A/A) | Power (+1pt) | Avg stop day |
|---|---|---|---|
| Fixed horizon (look once, day 28) | ~5% | ~78% | 28 |
| **Naive daily peeking** | **~27%** | higher but invalid | early |
| O'Brien-Fleming-style boundary | **~4.9%** | ~76% | ~a week early |

The sequential boundary `|z| > c/√t` (t = fraction of horizon elapsed) has its
constant `c` **calibrated by simulation** so the overall null rejection rate is
5%. It buys early stopping for real wins at a tiny power cost, while naive
peeking inflates false wins ~5×. This is the headline "don't peek" result.

---

## Assumptions and limitations

- **Randomization is valid** — both datasets are RCTs; SRM guards the logging side, but we assume assignment was truly random at source.
- **No interference** — one user's treatment doesn't affect another's outcome (SUTVA).
- **The measured outcome is the outcome** — Criteo measures a *visit*, not a purchase; any revenue figure is a projection built on an explicit assumption (see `simulator.py` and the ROI doc), never a measurement.
- **Power math assumes balanced arms** and the stated baseline; a wrong baseline moves the MDE.
- **Statistical ≠ business significance** — kept deliberately separate throughout.
