"""API integration tests via FastAPI TestClient.

Live-compute endpoints (design, simulator) need no warehouse. Warehouse-backed
endpoints are tested against a small synthetic Hillstrom warehouse built in a
temp dir, so these run in CI without the 14M-row Criteo download.
"""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient


def _fake_hillstrom(n=64_000, seed=0):
    rng = np.random.default_rng(seed)
    arm = rng.choice(["control", "mens_email", "womens_email"], n)
    conv = rng.binomial(1, np.where(arm == "control", 0.006, 0.012))
    seg = rng.choice(["1) $0 - $100", "2) $100 - $200", "3) $200 - $350"], n)
    return pd.DataFrame({
        "customer_id": np.arange(1, n + 1), "recency": rng.integers(1, 13, n), "history_segment": seg,
        "history": rng.gamma(2, 120, n), "mens": rng.integers(0, 2, n), "womens": rng.integers(0, 2, n),
        "zip_code": rng.choice(["Surburban", "Rural", "Urban"], n), "newbie": rng.integers(0, 2, n),
        "channel": rng.choice(["Web", "Phone", "Multichannel"], n),
        "visit": np.maximum(conv, rng.binomial(1, 0.12, n)),
        "conversion": conv, "spend": conv * rng.gamma(2, 55, n), "arm": arm,
    })


@pytest.fixture()
def client_with_warehouse(tmp_path, monkeypatch):
    from liftlab import data, export, readout
    from api import db
    monkeypatch.setattr(data, "DATA", tmp_path)
    dbp = data.build_warehouse(_fake_hillstrom(), db_path=tmp_path / "liftlab.duckdb")
    rep = readout.run(readout.load(dbp))
    readout.save_to_warehouse(rep, dbp)
    export.export(dbp, tmp_path / "exports")
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", dbp)
    from api.main import app
    return TestClient(app)


@pytest.fixture()
def client_no_warehouse(tmp_path, monkeypatch):
    from api import db
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "missing.duckdb")
    from api.main import app
    return TestClient(app)


# ---- live compute (no warehouse) ----
def test_health(client_no_warehouse):
    r = client_no_warehouse.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_design_plan_endpoint():
    from api.main import app
    c = TestClient(app)
    r = c.post("/api/design/plan", json={"metric_type": "proportion", "baseline_rate": 0.1,
                                         "expected_abs_effect": 0.01, "name": "T"})
    assert r.status_code == 200
    body = r.json()
    assert body["plan"]["total_n"] == body["plan"]["n_per_arm_balanced"] * 2
    assert "Experiment registration: T" in body["registration_markdown"]


def test_design_plan_rejects_missing_baseline():
    from api.main import app
    r = TestClient(app).post("/api/design/plan",
                             json={"metric_type": "proportion", "expected_abs_effect": 0.01})
    assert r.status_code == 422  # baseline_rate required


def test_simulator_endpoint():
    from api.main import app
    r = TestClient(app).post("/api/simulator", json={
        "n_audience": 1_000_000, "cost_per_customer": 0.5, "value_per_conversion": 40, "gross_margin": 0.5,
        "strategies": [{"name": "Top 30%", "fraction": 0.3, "incremental_rate": 0.026},
                       {"name": "All", "fraction": 1.0, "incremental_rate": 0.0095}]})
    assert r.status_code == 200
    body = r.json()
    assert len(body["scenarios"]) == 2
    assert "sensitivity" in body and "breakeven_value_per_conversion" in body
    assert body["assumptions"]["measured_outcome"] == "conversion"


# ---- warehouse-backed ----
def test_overview_and_analysis_with_warehouse(client_with_warehouse):
    ov = client_with_warehouse.get("/api/overview").json()
    assert ov["warehouse"] is True
    assert ov["kpis"]["total_experiments"] >= 1
    hill = next(e for e in ov["experiments"] if e["id"] == "hillstrom")
    assert hill["units"] == 64_000
    assert ov["kpis"]["avg_treatment_effect_pts"] > 0   # real positive lift

    an = client_with_warehouse.get("/api/analysis/hillstrom").json()
    assert len(an["arm_summary"]) == 3
    assert any(r["metric"] == "converted" for r in an["results"])


def test_datasets_and_monitoring_with_warehouse(client_with_warehouse):
    ds = client_with_warehouse.get("/api/datasets").json()
    assert ds["warehouse"] is True
    assert any(d["id"] == "hillstrom" and d["rows"] == 64_000 for d in ds["datasets"])
    assert all(c["passed"] for c in ds["checks"])

    mon = client_with_warehouse.get("/api/monitoring").json()
    assert mon["srm"] is not None and mon["srm"]["srm_detected"] is False
    assert mon["health"] == "ok"


def test_uplift_empty_state_without_criteo(client_with_warehouse):
    # the synthetic warehouse has no uplift marts -> clean empty, not 500
    assert client_with_warehouse.get("/api/uplift/models").json()["models"] == []
    r = client_with_warehouse.get("/api/uplift/targeting", params={"model": "S-learner", "fraction": 0.3})
    assert r.status_code == 404  # no qini curve


def test_warehouse_missing_returns_503(client_no_warehouse):
    assert client_no_warehouse.get("/api/analysis/hillstrom").status_code == 503
    assert client_no_warehouse.get("/api/overview").json()["warehouse"] is False


def test_match_model_is_prefix_not_substring():
    # regression: 'S-learner' must NOT match 'Random targeting' (both contain 's')
    from api.main import _match_model
    rows = [{"model": "Random targeting (baseline)"},
            {"model": "S-learner (one model, treatment as a feature)"},
            {"model": "T-learner (separate models per arm)"}]
    assert _match_model(rows, "S-learner") == [rows[1]]
    assert _match_model(rows, "Random") == [rows[0]]
    assert _match_model(rows, "T-learner") == [rows[2]]
