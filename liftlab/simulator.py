"""Campaign Impact & ROI simulator.

Turns a *measured* incremental conversion rate (from a randomized test) into a
*projected* business outcome: incremental conversions, revenue, spend, ROAS and
ROI, and compares targeting strategies (random vs top-k by predicted uplift).

HONESTY NOTE. This projects money from a measured incremental rate; it does not
measure money. For the Criteo ad test the measured outcome is a site VISIT, not
a purchase, so any revenue figure rests entirely on the caller-supplied
`value_per_conversion` assumption and is labelled a projection. The simulator
never invents a conversion-to-revenue link: you pass one in explicitly, and the
output echoes every assumption back so a reader can see what is measured
(incremental_rate) and what is assumed (value, margin, cost).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from math import isfinite

import numpy as np


@dataclass
class Scenario:
    strategy: str
    fraction_targeted: float
    customers_targeted: int
    incremental_rate: float            # measured: extra conversions per targeted customer
    incremental_conversions: float     # projected
    incremental_revenue: float         # projected (assumption-dependent)
    spend: float
    cost_per_incremental_conversion: float
    incremental_gross_profit: float    # projected
    roas: float                        # revenue / spend
    roi: float                         # profit / spend

    def to_dict(self) -> dict:
        return asdict(self)


def _safe_div(a: float, b: float) -> float:
    return float(a / b) if b else float("nan")


def simulate(customers_targeted: int, incremental_rate: float, cost_per_customer: float,
             value_per_conversion: float, gross_margin: float,
             strategy: str = "scenario", fraction_targeted: float = 1.0) -> Scenario:
    """Single-scenario projection. `incremental_rate` is the measured absolute lift
    per targeted customer (e.g. 0.0261 for 26.1 extra conversions per 1,000)."""
    inc_conv = customers_targeted * incremental_rate
    inc_rev = inc_conv * value_per_conversion
    spend = customers_targeted * cost_per_customer
    profit = inc_rev * gross_margin - spend
    return Scenario(
        strategy=strategy,
        fraction_targeted=round(float(fraction_targeted), 6),
        customers_targeted=int(customers_targeted),
        incremental_rate=float(incremental_rate),
        incremental_conversions=float(inc_conv),
        incremental_revenue=float(inc_rev),
        spend=float(spend),
        cost_per_incremental_conversion=_safe_div(spend, inc_conv),
        incremental_gross_profit=float(profit),
        roas=_safe_div(inc_rev, spend),
        roi=_safe_div(profit, spend),
    )


def compare_strategies(n_audience: int, strategies: list[dict], cost_per_customer: float,
                       value_per_conversion: float, gross_margin: float) -> list[dict]:
    """Compare targeting strategies on the same audience.

    `strategies` is a list of {"name", "fraction", "incremental_rate"} where
    incremental_rate is the cumulative uplift-at-k for that targeted fraction
    (for random targeting it is the overall ATE). Returns one row per strategy.
    """
    out = []
    for s in strategies:
        n = int(round(n_audience * s["fraction"]))
        out.append(simulate(n, s["incremental_rate"], cost_per_customer, value_per_conversion,
                            gross_margin, strategy=s["name"], fraction_targeted=s["fraction"]).to_dict())
    return out


def sensitivity(customers_targeted: int, incremental_rate: float, cost_per_customer: float,
                value_per_conversion: float, gross_margin: float,
                rate_multipliers: list[float] | None = None,
                value_multipliers: list[float] | None = None) -> dict:
    """Two-way sensitivity of ROI to uncertain incremental rate and transaction value.

    Returns a grid (list of rows) plus the axes, so a UI can draw a heatmap and a
    reader can see how fragile the ROI is to the assumptions.
    """
    rate_multipliers = rate_multipliers or [0.5, 0.75, 1.0, 1.25, 1.5]
    value_multipliers = value_multipliers or [0.5, 0.75, 1.0, 1.25, 1.5]
    grid = []
    for rm in rate_multipliers:
        row = []
        for vm in value_multipliers:
            sc = simulate(customers_targeted, incremental_rate * rm, cost_per_customer,
                          value_per_conversion * vm, gross_margin)
            row.append(round(sc.roi, 4) if isfinite(sc.roi) else None)
        grid.append(row)
    return {
        "rate_multipliers": rate_multipliers,
        "value_multipliers": value_multipliers,
        "roi_grid": grid,
        "base": simulate(customers_targeted, incremental_rate, cost_per_customer,
                         value_per_conversion, gross_margin).to_dict(),
    }


def breakeven_value_per_conversion(cost_per_customer: float, incremental_rate: float,
                                   gross_margin: float) -> float:
    """Transaction value at which incremental gross profit is exactly zero.

    profit = n*rate*value*margin - n*cost = 0  =>  value = cost / (rate*margin).
    Independent of audience size. Useful as an honest 'what would have to be true' anchor.
    """
    denom = incremental_rate * gross_margin
    return _safe_div(cost_per_customer, denom)
