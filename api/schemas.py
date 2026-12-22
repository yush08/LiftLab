"""Request/response models for the live-compute endpoints."""
from __future__ import annotations

from pydantic import BaseModel, Field


class DesignRequest(BaseModel):
    name: str = "Untitled experiment"
    hypothesis_null: str = "The treatment has no effect on the primary metric."
    hypothesis_alt: str = "The treatment changes the primary metric."
    primary_metric: str = "conversion"
    metric_type: str = Field("proportion", pattern="^(proportion|mean)$")
    expected_abs_effect: float = Field(..., gt=0)
    baseline_rate: float | None = Field(None, ge=0, le=1)
    baseline_sd: float | None = Field(None, gt=0)
    alpha: float = Field(0.05, gt=0, lt=1)
    power: float = Field(0.8, gt=0, lt=1)
    n_arms: int = Field(2, ge=2, le=10)
    allocation: list[float] | None = None
    daily_traffic: int | None = Field(None, gt=0)
    secondary_metrics: list[str] = []
    guardrail_metrics: list[str] = []


class Strategy(BaseModel):
    name: str
    fraction: float = Field(..., gt=0, le=1)
    incremental_rate: float


class SimulatorRequest(BaseModel):
    n_audience: int = Field(..., gt=0)
    cost_per_customer: float = Field(..., ge=0)
    value_per_conversion: float = Field(..., ge=0)
    gross_margin: float = Field(0.3, gt=0, le=1)
    strategies: list[Strategy]
    measured_outcome: str = "conversion"
    run_sensitivity: bool = True
