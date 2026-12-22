"""Experiment design studio: turn a hypothesis and metric assumptions into a
sample-size / power / MDE plan and a pre-registration document.

Thin planning layer over the power math in `stats.py`. The sample-size and MDE
formulas assume balanced arms; unequal allocation is reported but the per-arm
requirement is computed for the smallest arm so power is not overstated.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from math import ceil

from . import stats as S


@dataclass
class DesignInput:
    name: str
    hypothesis_null: str
    hypothesis_alt: str
    primary_metric: str
    metric_type: str                       # "proportion" | "mean"
    expected_abs_effect: float             # minimum effect worth detecting (absolute)
    baseline_rate: float | None = None     # required for proportion
    baseline_sd: float | None = None       # required for mean
    alpha: float = 0.05
    power: float = 0.8
    n_arms: int = 2
    allocation: list[float] | None = None  # shares per arm, defaults to equal
    daily_traffic: int | None = None       # eligible units/day, to estimate duration
    secondary_metrics: list[str] = field(default_factory=list)
    guardrail_metrics: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def plan(inp: DesignInput) -> dict:
    """Compute per-arm sample size, total N, realized MDE and duration."""
    if inp.metric_type == "proportion":
        if inp.baseline_rate is None:
            raise ValueError("baseline_rate is required for a proportion metric")
        n_per_arm = S.n_per_arm_proportion(inp.baseline_rate, inp.expected_abs_effect, inp.alpha, inp.power)
        realized_mde = S.mde_proportion(inp.baseline_rate, n_per_arm, inp.alpha, inp.power)
    elif inp.metric_type == "mean":
        if inp.baseline_sd is None:
            raise ValueError("baseline_sd is required for a mean metric")
        n_per_arm = S.n_per_arm_mean(inp.baseline_sd, inp.expected_abs_effect, inp.alpha, inp.power)
        realized_mde = _mde_mean(inp.baseline_sd, n_per_arm, inp.alpha, inp.power)
    else:
        raise ValueError("metric_type must be 'proportion' or 'mean'")

    alloc = inp.allocation or [1.0 / inp.n_arms] * inp.n_arms
    if abs(sum(alloc) - 1.0) > 1e-6:
        raise ValueError("allocation shares must sum to 1.0")
    # With unequal allocation, the smallest arm governs power; scale total so the
    # smallest arm still reaches n_per_arm.
    smallest_share = min(alloc)
    total_n = ceil(n_per_arm / smallest_share)
    per_arm_counts = [int(ceil(total_n * a)) for a in alloc]

    duration_days = ceil(total_n / inp.daily_traffic) if inp.daily_traffic else None

    return {
        "n_per_arm_balanced": int(n_per_arm),
        "per_arm_counts": per_arm_counts,
        "total_n": int(total_n),
        "realized_mde_abs": float(realized_mde),
        "allocation": alloc,
        "duration_days": duration_days,
        "alpha": inp.alpha,
        "power": inp.power,
    }


def _mde_mean(sd: float, n_per_arm: int, alpha: float, power: float) -> float:
    from scipy import stats as sps
    z = sps.norm.ppf(1 - alpha / 2) + sps.norm.ppf(power)
    return float(z * sd * (2.0 / n_per_arm) ** 0.5)


def registration_markdown(inp: DesignInput, computed: dict, run_date: str | None = None) -> str:
    run_date = run_date or date.today().isoformat()
    pct = inp.metric_type == "proportion"
    fx = (lambda v: f"{v:.3%}") if pct else (lambda v: f"{v:.4g}")
    lines = [
        f"# Experiment registration: {inp.name}",
        "",
        f"*Registered {run_date}, before any results are read.*",
        "",
        "## Hypotheses",
        f"- **Null (H0):** {inp.hypothesis_null}",
        f"- **Alternative (H1):** {inp.hypothesis_alt}",
        "",
        "## Metrics",
        f"- **Primary:** {inp.primary_metric} ({inp.metric_type})",
        f"- **Secondary:** {', '.join(inp.secondary_metrics) or 'none'}",
        f"- **Guardrails:** {', '.join(inp.guardrail_metrics) or 'none'}",
        "",
        "## Design",
        f"- **Arms:** {inp.n_arms}, allocation {['%.0f%%' % (a * 100) for a in computed['allocation']]}",
        f"- **Significance level (alpha):** {inp.alpha}",
        f"- **Target power:** {inp.power:.0%}",
    ]
    if pct:
        lines.append(f"- **Baseline rate:** {inp.baseline_rate:.3%}")
    else:
        lines.append(f"- **Baseline SD:** {inp.baseline_sd:.4g}")
    lines += [
        f"- **Minimum detectable effect (as planned):** {fx(inp.expected_abs_effect)} absolute",
        f"- **Realized MDE at the computed sample size:** {fx(computed['realized_mde_abs'])} absolute",
        "",
        "## Sample size",
        f"- **Per balanced arm:** {computed['n_per_arm_balanced']:,}",
        f"- **Per arm (this allocation):** {', '.join(f'{n:,}' for n in computed['per_arm_counts'])}",
        f"- **Total:** {computed['total_n']:,}",
    ]
    if computed["duration_days"] is not None:
        lines.append(f"- **Estimated duration:** {computed['duration_days']} days at the stated daily traffic")
    lines += [
        "",
        "## Analysis plan",
        "- Welch difference in means with a 95% confidence interval (works for 0/1 metrics).",
        "- Sample ratio check against the planned split; stop and investigate if p < 0.001.",
        "- Holm-Bonferroni correction across arms/metrics read together.",
        "- Report business significance separately from statistical significance.",
        "",
        "## Decision rule",
        "- Ship the winning arm only if its primary-metric lift is significant after correction "
        "AND every guardrail's confidence interval rules out a material regression.",
        "",
        "## Limitations",
        "- Power math assumes balanced arms and the stated baseline; a wrong baseline moves the MDE.",
        "- Statistical significance is not business significance — see the ROI simulator for the money view.",
    ]
    return "\n".join(lines) + "\n"
