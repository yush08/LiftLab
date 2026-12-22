"""Campaign ROI simulator: check the money math against hand-computed values."""
import math

from liftlab import simulator as SIM


def test_single_scenario_math():
    # 100k targeted, +2% incremental conversions, $0.50/customer, $40/conversion, 50% margin
    sc = SIM.simulate(100_000, 0.02, 0.50, 40.0, 0.5)
    assert sc.incremental_conversions == 2000          # 100k * 0.02
    assert sc.spend == 50_000                           # 100k * 0.50
    assert sc.incremental_revenue == 80_000             # 2000 * 40
    assert sc.incremental_gross_profit == -10_000       # 80k*0.5 - 50k
    assert sc.cost_per_incremental_conversion == 25.0   # 50k / 2000
    assert sc.roas == 1.6                               # 80k / 50k
    assert sc.roi == -0.2                               # -10k / 50k


def test_zero_targeted_is_nan_not_crash():
    sc = SIM.simulate(0, 0.02, 0.5, 40.0, 0.5)
    assert sc.incremental_conversions == 0
    assert math.isnan(sc.cost_per_incremental_conversion)
    assert math.isnan(sc.roi)


def test_compare_strategies_scales_audience():
    strategies = [
        {"name": "Top 10%", "fraction": 0.1, "incremental_rate": 0.05},
        {"name": "All", "fraction": 1.0, "incremental_rate": 0.01},
    ]
    rows = SIM.compare_strategies(1_000_000, strategies, 0.5, 40.0, 0.5)
    top, allaud = rows
    assert top["customers_targeted"] == 100_000
    assert allaud["customers_targeted"] == 1_000_000
    # concentrated targeting should win on ROI here (higher rate, less spend)
    assert top["roi"] > allaud["roi"]


def test_breakeven_value_is_consistent():
    # at the break-even value, profit should be ~0
    cpc, rate, margin = 0.5, 0.02, 0.5
    v = SIM.breakeven_value_per_conversion(cpc, rate, margin)
    sc = SIM.simulate(100_000, rate, cpc, v, margin)
    assert abs(sc.incremental_gross_profit) < 1e-6


def test_sensitivity_grid_shape_and_monotonicity():
    s = SIM.sensitivity(100_000, 0.02, 0.5, 40.0, 0.5,
                        rate_multipliers=[0.5, 1.0, 1.5], value_multipliers=[0.5, 1.0, 1.5])
    assert len(s["roi_grid"]) == 3 and all(len(r) == 3 for r in s["roi_grid"])
    # ROI rises with both higher rate and higher value
    assert s["roi_grid"][2][2] > s["roi_grid"][0][0]
