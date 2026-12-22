"""Experiment design studio: sample size / MDE / registration."""
import pytest

from liftlab import design as D
from liftlab import stats as S


def test_proportion_plan_matches_stats_module():
    inp = D.DesignInput(
        name="Email test", hypothesis_null="no effect", hypothesis_alt="lifts conversion",
        primary_metric="conversion", metric_type="proportion",
        baseline_rate=0.10, expected_abs_effect=0.01)
    p = D.plan(inp)
    assert p["n_per_arm_balanced"] == S.n_per_arm_proportion(0.10, 0.01)
    assert p["total_n"] == p["n_per_arm_balanced"] * 2          # equal 2-arm split
    # realized MDE at that N should be about the effect we sized for
    assert p["realized_mde_abs"] == pytest.approx(0.01, rel=0.05)


def test_unequal_allocation_sizes_for_smallest_arm():
    inp = D.DesignInput(
        name="x", hypothesis_null="", hypothesis_alt="", primary_metric="c", metric_type="proportion",
        baseline_rate=0.10, expected_abs_effect=0.01, n_arms=2, allocation=[0.8, 0.2])
    p = D.plan(inp)
    # smallest arm (20%) must still reach the balanced per-arm count
    assert min(p["per_arm_counts"]) >= p["n_per_arm_balanced"]
    assert p["total_n"] >= p["n_per_arm_balanced"] * 5          # 1/0.2 = 5x


def test_duration_from_daily_traffic():
    inp = D.DesignInput(
        name="x", hypothesis_null="", hypothesis_alt="", primary_metric="c", metric_type="proportion",
        baseline_rate=0.05, expected_abs_effect=0.01, daily_traffic=10_000)
    p = D.plan(inp)
    assert p["duration_days"] == -(-p["total_n"] // 10_000)      # ceil division


def test_mean_metric_requires_sd():
    inp = D.DesignInput(
        name="x", hypothesis_null="", hypothesis_alt="", primary_metric="spend", metric_type="mean",
        expected_abs_effect=1.0, baseline_sd=10.0)
    p = D.plan(inp)
    assert p["n_per_arm_balanced"] == S.n_per_arm_mean(10.0, 1.0)


def test_registration_markdown_contains_key_sections():
    inp = D.DesignInput(
        name="My Test", hypothesis_null="H0 text", hypothesis_alt="H1 text",
        primary_metric="conversion", metric_type="proportion",
        baseline_rate=0.10, expected_abs_effect=0.01, guardrail_metrics=["spend per buyer"])
    md = D.registration_markdown(inp, D.plan(inp))
    for needle in ("Experiment registration: My Test", "H0 text", "Decision rule",
                   "Sample size", "spend per buyer", "Limitations"):
        assert needle in md
