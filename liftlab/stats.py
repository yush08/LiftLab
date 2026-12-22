"""Statistics for reading out randomized marketing tests.

Every function takes plain arrays so it can be tested on simulated data
where the true effect is known.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
from scipy import stats


@dataclass
class TestResult:
    metric: str
    arm: str
    control_mean: float
    treatment_mean: float
    abs_lift: float
    rel_lift: float
    ci_low: float
    ci_high: float
    p_value: float
    method: str
    n_control: int
    n_treatment: int

    def to_dict(self) -> dict:
        return asdict(self)


def srm_check(observed: dict[str, int], expected_share: dict[str, float] | None = None) -> dict:
    """Sample ratio mismatch: chi-square test of observed arm sizes vs the planned split.

    A tiny p-value (we flag below 0.001) means randomization or logging is broken
    and the test should not be read.
    """
    arms = list(observed)
    counts = np.array([observed[a] for a in arms], dtype=float)
    if expected_share is None:
        expected_share = {a: 1 / len(arms) for a in arms}
    expected = np.array([expected_share[a] for a in arms]) * counts.sum()
    chi2, p = stats.chisquare(counts, expected)
    return {"chi2": float(chi2), "p_value": float(p), "srm_detected": bool(p < 0.001)}


def welch_test(control: np.ndarray, treatment: np.ndarray, alpha: float = 0.05) -> tuple[float, float, float, float]:
    """Difference in means with a Welch (unequal variance) CI. Works for 0/1 metrics too.

    Returns (diff, ci_low, ci_high, p_value).
    """
    c, t = np.asarray(control, float), np.asarray(treatment, float)
    diff = t.mean() - c.mean()
    vc, vt = c.var(ddof=1) / len(c), t.var(ddof=1) / len(t)
    se = np.sqrt(vc + vt)
    df = (vc + vt) ** 2 / (vc**2 / (len(c) - 1) + vt**2 / (len(t) - 1))
    tcrit = stats.t.ppf(1 - alpha / 2, df)
    p = 2 * stats.t.sf(abs(diff / se), df)
    return float(diff), float(diff - tcrit * se), float(diff + tcrit * se), float(p)


def bootstrap_diff_ci(control: np.ndarray, treatment: np.ndarray, n_boot: int = 2000,
                      alpha: float = 0.05, seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap CI for the difference in means. Useful for skewed spend metrics."""
    rng = np.random.default_rng(seed)
    c, t = np.asarray(control, float), np.asarray(treatment, float)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        diffs[i] = rng.choice(t, len(t)).mean() - rng.choice(c, len(c)).mean()
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return float(lo), float(hi)


def cuped_adjust(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, float]:
    """CUPED: remove the part of y explained by a pre-experiment covariate x.

    theta is estimated on the pooled sample (both arms), which keeps the
    estimate unbiased because x was measured before randomization.
    Returns (adjusted y, theta).
    """
    y, x = np.asarray(y, float), np.asarray(x, float)
    cov = np.cov(x, y, ddof=1)
    theta = cov[0, 1] / cov[0, 0]
    return y - theta * (x - x.mean()), float(theta)


def holm(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values for several arms or metrics read at once."""
    p = np.asarray(p_values, float)
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * p[idx])
        adj[idx] = min(1.0, running)
    return adj.tolist()


def mde_proportion(baseline: float, n_per_arm: int, alpha: float = 0.05, power: float = 0.8) -> float:
    """Smallest absolute lift in a conversion rate a test of this size can detect."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * np.sqrt(2 * baseline * (1 - baseline) / n_per_arm))


def n_per_arm_proportion(baseline: float, abs_lift: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users needed in each arm to detect abs_lift on a conversion rate."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    p_bar = baseline + abs_lift / 2
    return int(np.ceil(2 * z**2 * p_bar * (1 - p_bar) / abs_lift**2))


def n_per_arm_mean(sd: float, abs_lift: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Users needed in each arm to detect abs_lift on a continuous metric such as spend."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return int(np.ceil(2 * (z * sd / abs_lift) ** 2))


def compare(metric: str, arm: str, control: np.ndarray, treatment: np.ndarray,
            method: str = "welch", **kw) -> TestResult:
    c, t = np.asarray(control, float), np.asarray(treatment, float)
    diff, lo, hi, p = welch_test(c, t)
    if method == "bootstrap":
        lo, hi = bootstrap_diff_ci(c, t, **kw)
    base = c.mean()
    return TestResult(metric, arm, float(base), float(t.mean()), diff,
                      diff / base if base else float("nan"), lo, hi, p, method, len(c), len(t))


def ratio_delta_test(num_c: np.ndarray, den_c: np.ndarray, num_t: np.ndarray, den_t: np.ndarray,
                     alpha: float = 0.05) -> tuple[float, float, float, float, float, float]:
    """Difference of two ratio metrics (e.g. spend per buyer = sum spend / sum buyers)
    with the delta method, because users are the randomization unit, not buyers.

    Returns (ratio_c, ratio_t, diff, ci_low, ci_high, p_value).
    """
    def ratio_var(num, den):
        num, den = np.asarray(num, float), np.asarray(den, float)
        mx, my = den.mean(), num.mean()
        cov = np.cov(den, num, ddof=1)
        v = (cov[1, 1] / mx**2 - 2 * my * cov[0, 1] / mx**3 + my**2 * cov[0, 0] / mx**4) / len(num)
        return my / mx, v

    rc, vc = ratio_var(num_c, den_c)
    rt, vt = ratio_var(num_t, den_t)
    diff, se = rt - rc, np.sqrt(vc + vt)
    z = stats.norm.ppf(1 - alpha / 2)
    p = 2 * stats.norm.sf(abs(diff / se))
    return float(rc), float(rt), float(diff), float(diff - z * se), float(diff + z * se), float(p)
