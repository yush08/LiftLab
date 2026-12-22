# LiftLab memo: who to email, who to target, how to read tests

**To:** Marketing analytics lead  **From:** Kumar Ayush  **Data:** Hillstrom email test (64,000 customers), Criteo ad test (14.0 million users)

## Recommendations

1. **Send the men's merchandise email to the whole list.** It more than doubled two-week conversion, from 0.57% to 1.25% (+0.68 points, 95% CI 0.50 to 0.86), and added $0.77 of spend per customer. The women's email also works (+0.31 points) but is clearly weaker, so it is not worth a separate send to everyone.
2. **Show ads only to the top 30% of users by predicted uplift.** That group gets 26.1 extra site visits per 1,000 users from the ad, against 9.5 per 1,000 on average, so 30% of the impressions produce 83% of the extra visits.
3. **Read every test once at its planned end, or with a sequential boundary.** Checking daily and stopping at p < 0.05 produced a false win in 27% of simulated tests that had no real effect.

## Email test (Hillstrom)

- **Design:** three randomized groups of about 21,300 each (men's email, women's email, no email). Pre-registered primary metric: conversion within two weeks. Guardrail: spend per buyer must not fall. The plan is in `docs/prereg_hillstrom.md`.
- **Sample ratio check:** p = 0.90, so the split is as designed.
- **Primary result:** both emails beat no email after Holm correction for two comparisons (men's p < 0.0001, women's p = 0.0002).
- **Guardrail:** spend per buyer did not move (men's −$0.48, CI −$23 to +$22), so the extra revenue comes from more buyers, not smaller orders.
- **By prior-year spend:** the men's email has a positive lift in all seven spend bands, and its confidence interval clears zero in every band from $0 to $1,000. The women's email shows no lift in the $200 to $500 bands. Each band is small, and after correcting for 28 comparisons only two band results stay significant (both for the men's email), so treat band-level targeting as a hypothesis for the next test, not a finding.
- **Variance reduction:** CUPED with prior-year spend cut variance by under 1%, because last year's spend barely predicts two-week spend here. A better pre-period covariate (spend in the prior 2 weeks) would be worth logging.

## Ad test (Criteo)

- **At full scale (SQL over 14.0M rows):** visit rate 3.82% without ads and 4.85% with them (+1.03 points, +27%); conversion 0.19% to 0.31% (+59%). The 85/15 split matched design (p = 0.999).
- **Who responds:** an S-learner (gradient boosting with treatment as a feature), trained on 1.2 million sampled users and scored on 800,000 held-out users, ranks users far better than random (Qini AUC 0.077 vs −0.002). A T-learner was close behind (0.072).
- **Where the effect sits:** the top decile of predicted uplift shows a 5.8-point visit lift. Deciles 5 to 9 show almost none.
- **Caveat:** this is ranking on one historical test. Before cutting spend, run a holdout: target the top 30% for one group and everyone for another, and compare.

## How tests are read (simulation)

10,000 simulated 28-day tests with a 10% baseline and 500 users per arm per day:

| Rule | False wins with no real effect | Power at +1 point | Average stop day with a real effect |
|---|---|---|---|
| Look once at day 28 | 5.0% | 78% | 28 |
| Check daily, stop at p < 0.05 | 27.0% | 88% | 12 |
| Sequential boundary (O'Brien-Fleming style) | 4.9% | 76% | 21 |

The sequential boundary keeps the error rate at 5% and still stops a real win a week early on average, for 2 points of power.

## Data quality

Seven automated checks run on every refresh (row counts, unique IDs, nulls, spend only for buyers, cube totals, freshness, group split). All pass; see `reports/sla.md`.
