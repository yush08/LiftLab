"""Check the statistics on simulated data where the true answer is known."""
import numpy as np
import pytest
from scipy import stats as sps

from liftlab import stats as S


def test_srm_flags_broken_split():
    assert not S.srm_check({"a": 10_000, "b": 10_050})["srm_detected"]
    assert S.srm_check({"a": 10_000, "b": 10_600})["srm_detected"]


def test_welch_matches_scipy():
    rng = np.random.default_rng(1)
    c, t = rng.normal(0, 1, 500), rng.normal(0.2, 2, 800)
    _, _, _, p = S.welch_test(c, t)
    assert p == pytest.approx(sps.ttest_ind(t, c, equal_var=False).pvalue, rel=1e-9)


def test_aa_false_positive_rate_near_alpha():
    rng = np.random.default_rng(2)
    hits = sum(S.welch_test(rng.binomial(1, 0.1, 2000), rng.binomial(1, 0.1, 2000))[3] < 0.05
               for _ in range(1000))
    assert 0.03 < hits / 1000 < 0.07


def test_ci_covers_true_lift():
    rng = np.random.default_rng(3)
    true = 0.02
    covered = 0
    for _ in range(400):
        _, lo, hi, _ = S.welch_test(rng.binomial(1, 0.10, 4000), rng.binomial(1, 0.10 + true, 4000))
        covered += lo <= true <= hi
    assert 0.92 < covered / 400 < 0.98


def test_cuped_reduces_variance_and_keeps_estimate():
    rng = np.random.default_rng(4)
    n = 20_000
    x = rng.gamma(2, 50, n)                     # pre-period spend
    treat = rng.integers(0, 2, n)
    y = 0.6 * x + rng.normal(0, 20, n) + 5 * treat
    adj, theta = S.cuped_adjust(y, x)
    assert theta == pytest.approx(0.6, abs=0.02)
    assert adj.var() < 0.2 * y.var()
    diff, lo, hi, _ = S.welch_test(adj[treat == 0], adj[treat == 1])
    assert lo < 5 < hi


def test_holm_is_monotone_and_bounded():
    adj = S.holm([0.01, 0.04, 0.03])
    assert adj == pytest.approx([0.03, 0.06, 0.06])
    assert max(S.holm([0.9, 0.8])) <= 1.0


def test_power_formulas_agree():
    n = S.n_per_arm_proportion(0.10, 0.01)
    assert 13_000 < n < 16_000                  # textbook answer is about 14,750
    assert S.mde_proportion(0.10, n) == pytest.approx(0.01, rel=0.05)
    assert S.n_per_arm_mean(sd=10, abs_lift=1) == 1570


def test_power_is_real_by_simulation():
    rng = np.random.default_rng(5)
    n = S.n_per_arm_proportion(0.10, 0.02)
    power = np.mean([S.welch_test(rng.binomial(1, 0.10, n), rng.binomial(1, 0.12, n))[3] < 0.05
                     for _ in range(300)])
    assert 0.74 < power < 0.88


def test_ratio_delta_ci_covers_truth():
    rng = np.random.default_rng(6)
    covered = 0
    for _ in range(300):
        def arm(mu):
            buy = rng.binomial(1, 0.05, 20_000)
            spend = buy * rng.gamma(2, mu / 2, 20_000)
            return spend, buy
        sc, bc = arm(100)
        st, bt = arm(110)
        _, _, _, lo, hi, _ = S.ratio_delta_test(sc, bc, st, bt)
        covered += lo <= 10 <= hi
    assert 0.91 < covered / 300 < 0.98


def test_peeking_inflates_and_obf_controls_false_positives():
    from liftlab import sequential as Q
    c = Q.calibrate_obf(n_sims=8000, seed=11)
    res = {r["method"]: r["reject_rate"] for r in Q.evaluate(c, n_sims=8000, seed=12)}
    assert res["Naive daily peeking"] > 0.15
    assert 0.035 < res["Group sequential (O'Brien-Fleming style)"] < 0.065
    assert 0.035 < res["Fixed horizon (look once, day 28)"] < 0.065
