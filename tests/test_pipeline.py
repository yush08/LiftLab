"""Warehouse, data checks and uplift scoring on small synthetic data (no downloads)."""
import numpy as np
import pandas as pd


def _fake_hillstrom(n=64_000, seed=0):
    rng = np.random.default_rng(seed)
    arm = rng.choice(["control", "mens_email", "womens_email"], n)
    conv = rng.binomial(1, np.where(arm == "control", 0.006, 0.012))
    seg = rng.choice(["1) $0 - $100", "2) $100 - $200", "3) $200 - $350"], n)
    return pd.DataFrame({
        "customer_id": np.arange(1, n + 1), "recency": rng.integers(1, 13, n), "history_segment": seg,
        "history": rng.gamma(2, 120, n), "mens": rng.integers(0, 2, n), "womens": rng.integers(0, 2, n),
        "zip_code": rng.choice(["Surburban", "Rural", "Urban"], n), "newbie": rng.integers(0, 2, n),
        "channel": rng.choice(["Web", "Phone", "Multichannel"], n), "visit": np.maximum(conv, rng.binomial(1, 0.12, n)),
        "conversion": conv, "spend": conv * rng.gamma(2, 55, n), "arm": arm,
    })


def test_warehouse_readout_and_checks(tmp_path, monkeypatch):
    from liftlab import data, export, readout, sla
    monkeypatch.setattr(data, "DATA", tmp_path)
    db = data.build_warehouse(_fake_hillstrom(), db_path=tmp_path / "t.duckdb")
    rep = readout.run(readout.load(db))
    readout.save_to_warehouse(rep, db)
    checks = sla.run_checks(db)
    assert all(c.passed for c in checks), [c for c in checks if not c.passed]
    mens = next(r for r in rep["results"] if r["arm"] == "mens_email" and r["metric"] == "converted")
    assert mens["ci_low"] > 0                      # a real 0.6-point effect is detected
    files = export.export(db, tmp_path / "exports")
    assert any(f.name == "campaign_cube.csv" for f in files)
    cube = pd.read_csv(tmp_path / "exports" / "campaign_cube.csv")
    assert cube.loc[cube.grouping_id == 15, "customers"].item() == 64_000
    assert "Surburban" not in set(cube.zip_type)    # source typo fixed in staging

    # the Health-dashboard extract carries the real check results, not fabricated rows
    path = export.write_checks(checks, tmp_path / "exports")
    assert path.name == "data_quality_checks.csv"
    dq = pd.read_csv(path)
    assert list(dq.columns) == ["check", "status", "passed", "detail", "built_at"]
    assert len(dq) == len(checks)
    assert dq["passed"].all() and set(dq["status"]) == {"pass"}


def test_sla_export_charts_reuse_open_connection(tmp_path, monkeypatch):
    """Regression for the CI DuckDB conflict: with a read-write connection open to
    the warehouse, the SLA checks, CSV export and charts must run against the same
    file without opening a second, incompatibly-configured connection."""
    import duckdb

    from liftlab import charts, data, export, readout, sla
    monkeypatch.setattr(data, "DATA", tmp_path)
    db = data.build_warehouse(_fake_hillstrom(), db_path=tmp_path / "t.duckdb")
    readout.save_to_warehouse(readout.run(readout.load(db)), db)

    con = duckdb.connect(str(db))          # the pipeline's read-write connection
    try:
        # These used to raise ConnectionException (read-only open over an open RW one).
        checks = sla.run_checks(db, con=con)
        assert all(c.passed for c in checks), [c for c in checks if not c.passed]

        files = export.export(db, tmp_path / "exports", con=con)
        assert any(f.name == "campaign_cube.csv" for f in files)
        dq = export.write_checks(checks, tmp_path / "exports")
        assert dq.exists()

        figs = charts.make_all(db, tmp_path / "figs", con=con)
        assert figs and all(p.exists() for p in figs)

        # Repeatable, and the injected connection is left open for the caller to reuse.
        assert all(c.passed for c in sla.run_checks(db, con=con))
        assert con.execute("SELECT COUNT(*) FROM staging.stg_customers").fetchone()[0] == 64_000
    finally:
        con.close()

    # Standalone path still works once no other connection is open (opens read-only).
    assert all(c.passed for c in sla.run_checks(db))


def test_uplift_model_beats_random():
    from liftlab import uplift
    rng = np.random.default_rng(1)
    n = 60_000
    X = pd.DataFrame(rng.normal(size=(n, 12)), columns=uplift.FEATURES)
    w = rng.binomial(1, 0.85, n)
    p = 0.03 + w * np.where(X.f0 > 1, 0.10, 0.0)     # only users with high f0 respond
    df = X.assign(treatment=w, visit=rng.binomial(1, p))
    res = uplift.fit_and_score(df)
    q = {m["model"].split(" ")[0]: m["qini_auc"] for m in res["models"]}
    assert q["S-learner"] > q["Random"] + 0.02
    assert q["T-learner"] > q["Random"] + 0.02
