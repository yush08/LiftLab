"""Why you must not peek at a running A/B test, and how to peek safely.

Simulates many tests that run for 28 days with a daily look at the results.
- Fixed horizon: look once on day 28 (the textbook design).
- Naive peeking: stop the first day p < 0.05. Inflates false positives.
- Group sequential (O'Brien-Fleming style): stop the first day |z| > c / sqrt(t),
  where t is the share of the test completed. c is calibrated by simulation so
  the overall false positive rate stays at 5%.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

DAYS = 28


def _daily_z(n_sims: int, users_per_day: int, p_control: float, lift: float, rng) -> np.ndarray:
    """Cumulative z-statistic for each simulated test at the end of each day."""
    c = rng.binomial(users_per_day, p_control, size=(n_sims, DAYS)).cumsum(1)
    t = rng.binomial(users_per_day, p_control + lift, size=(n_sims, DAYS)).cumsum(1)
    n = users_per_day * np.arange(1, DAYS + 1)
    pc, pt = c / n, t / n
    pooled = (c + t) / (2 * n)
    se = np.sqrt(pooled * (1 - pooled) * 2 / n)
    return (pt - pc) / np.where(se == 0, np.inf, se)


def calibrate_obf(n_sims: int = 20_000, users_per_day: int = 500, p_control: float = 0.10,
                  alpha: float = 0.05, seed: int = 1) -> float:
    z = np.abs(_daily_z(n_sims, users_per_day, p_control, 0.0, np.random.default_rng(seed)))
    frac = np.arange(1, DAYS + 1) / DAYS
    # smallest c whose boundary c/sqrt(t) is crossed in at most alpha of null tests
    max_scaled = (z * np.sqrt(frac)).max(1)
    return float(np.quantile(max_scaled, 1 - alpha))


def evaluate(c_obf: float, n_sims: int = 10_000, users_per_day: int = 500, p_control: float = 0.10,
             lift: float = 0.0, seed: int = 2) -> list[dict]:
    z = np.abs(_daily_z(n_sims, users_per_day, p_control, lift, np.random.default_rng(seed)))
    frac = np.arange(1, DAYS + 1) / DAYS
    zcrit = stats.norm.ppf(0.975)
    rules = {
        "Fixed horizon (look once, day 28)": np.column_stack([np.zeros((n_sims, DAYS - 1), bool), z[:, -1] > zcrit]),
        "Naive daily peeking": z > zcrit,
        "Group sequential (O'Brien-Fleming style)": z > c_obf / np.sqrt(frac),
    }
    out = []
    for name, hit in rules.items():
        any_hit = hit.any(1)
        stop_day = np.where(any_hit, hit.argmax(1) + 1, DAYS)
        out.append({"method": name, "true_lift": lift, "reject_rate": float(any_hit.mean()),
                    "avg_stop_day": float(stop_day.mean())})
    return out


def run() -> pd.DataFrame:
    c = calibrate_obf()
    rows = evaluate(c, lift=0.0) + evaluate(c, lift=0.01, seed=3)
    df = pd.DataFrame(rows)
    df["boundary_constant"] = c
    return df
