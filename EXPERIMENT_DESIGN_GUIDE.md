# Experiment Design Guide

How LiftLab plans an experiment *before* it runs, and how to use the Experiment
Design page. Implemented in `liftlab/design.py` over the power math in
`liftlab/stats.py`; served live by `POST /api/design/plan`; UI at
`web/app/design`. Tested in `tests/test_design.py`.

The point of design-time work is to decide the sample size and stopping rule
**before** seeing data, and to write it down (pre-registration) so the readout
can't drift into story-telling.

## The workflow

1. **State the hypotheses.** A null (H0: no effect) and an alternative (H1: the
   effect you'd act on). These are recorded verbatim in the registration.
2. **Pick the primary metric** and its type: `proportion` (e.g. conversion) or
   `mean` (e.g. spend). Exactly one primary metric decides the test.
3. **List secondary and guardrail metrics.** Secondary = nice-to-know; guardrail
   = must-not-harm (e.g. spend-per-buyer, unsubscribe rate).
4. **Set the assumptions:** baseline rate (proportion) or baseline SD (mean),
   the **minimum effect worth detecting** (`expected_abs_effect`), significance
   `alpha` (default 0.05) and `power` (default 0.80).
5. **Choose arms and allocation.** Equal by default; unequal allowed.
6. **Compute the plan** and **generate the registration document.**

## What `plan()` computes

```python
from liftlab.design import DesignInput, plan, registration_markdown
inp = DesignInput(
    name="Men's email lift", hypothesis_null="no conversion difference",
    hypothesis_alt="the email raises conversion", primary_metric="conversion",
    metric_type="proportion", baseline_rate=0.0057, expected_abs_effect=0.003,
    alpha=0.05, power=0.8, daily_traffic=5000,
    guardrail_metrics=["spend per buyer"])
p = plan(inp)            # n_per_arm_balanced, total_n, realized_mde_abs, duration_days
doc = registration_markdown(inp, p)
```

- **`n_per_arm_balanced`** — users per arm from `n = 2z²·p̄(1−p̄)/δ²`.
- **`realized_mde_abs`** — the effect that sample can actually detect (a sanity check: if it's bigger than the effect you care about, the test is underpowered).
- **Unequal allocation** — the **smallest arm governs power**, so the total is scaled up so the smallest arm still reaches `n_per_arm`. This avoids silently overstating power when, say, 90/10.
- **`duration_days`** — `ceil(total_n / daily_traffic)` when traffic is given.

## The sample-size trade-off

Because `n ∝ 1/δ²`, **halving the smallest effect you want to catch quadruples
the sample**. The Design page makes this live: move the MDE and watch `total_n`
and duration move. Three levers trade off — detectable effect, sample/time, and
confidence (α, power).

## Pre-registration (`registration_markdown`)

Generates a dated document, *registered before results are read*, containing: the
hypotheses, primary/secondary/guardrail metrics, arms and allocation, α and
power, baseline, planned and realized MDE, per-arm and total sample size,
estimated duration, and a fixed **analysis plan**:

- Welch difference in means with a 95% CI.
- SRM check against the planned split; stop and investigate if p < 0.001.
- Holm–Bonferroni across arms/metrics read together.
- **Business significance reported separately from statistical significance.**

…and a **decision rule**: *ship the winning arm only if its primary-metric lift
is significant after correction AND every guardrail's CI rules out a material
regression.*

An example lives at `docs/prereg_hillstrom.md`.

## Why pre-register

It locks the metric, the sample size and the stopping rule up front, which is
exactly what prevents the two most common ways to fool yourself: **peeking**
(stopping when it looks good — see the sequential section of
`STATISTICAL_METHODOLOGY.md`) and **metric-shopping** (reading ten metrics and
reporting the one that won). The decision rule is agreed before anyone has a
stake in the answer.

## Limitations

- Power math assumes balanced arms and the stated baseline; a wrong baseline moves the MDE, so treat `realized_mde_abs` as the honest number.
- Duration assumes constant, stated daily traffic.
- This plans a fixed-horizon test; for safe early stopping, pair it with the sequential boundary in `liftlab/sequential.py`.
