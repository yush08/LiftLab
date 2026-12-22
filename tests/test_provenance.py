"""Phase 9 tests: dataset/model versioning, reproducible config, structured
logging, and the system/provenance API. No 14M download — everything runs on a
tiny synthetic warehouse built in a temp dir.
"""
import json
import logging

import duckdb
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from liftlab import provenance as prov
from liftlab.config import DEFAULT, HGB_PARAMS, RunConfig
from liftlab import logging_setup as L


# ----------------------------------------------------------------------------- fixtures
def _tiny_con():
    con = duckdb.connect()  # in-memory
    con.execute("CREATE SCHEMA staging")
    df = pd.DataFrame({"id": range(1, 101), "treatment": [0, 1] * 50,
                       "visit": [0, 1, 0, 0] * 25, "conversion": [0, 0, 1, 0] * 25})
    con.register("d", df)
    con.execute("CREATE TABLE staging.stg_x AS SELECT * FROM d")
    con.unregister("d")
    return con


@pytest.fixture()
def redirect_registries(tmp_path, monkeypatch):
    """Keep provenance writes out of the real repo during tests."""
    monkeypatch.setattr(prov, "VERSIONS_DIR", tmp_path / "versions")
    monkeypatch.setattr(prov, "MANIFEST_PATH", tmp_path / "manifest.json")
    return tmp_path


# ----------------------------------------------------------------------------- config / reproducibility
def test_runconfig_roundtrip_and_fingerprint_stable():
    c1 = RunConfig()
    c2 = RunConfig.from_dict(c1.to_dict())
    assert c1.to_dict() == c2.to_dict()
    assert c1.fingerprint() == c2.fingerprint()          # same config -> same id
    assert len(c1.fingerprint()) == 12
    assert c1.hgb_params["random_state"] == HGB_PARAMS["random_state"]


def test_runconfig_change_changes_fingerprint():
    assert RunConfig().fingerprint() != RunConfig(split_seed=99).fingerprint()
    assert DEFAULT.fingerprint() == RunConfig().fingerprint()


# ----------------------------------------------------------------------------- dataset versioning
def test_dataset_version_fields_and_determinism():
    con = _tiny_con()
    d1 = prov.dataset_version(con, "x", "staging", "stg_x", source="unit test")
    d2 = prov.dataset_version(con, "x", "staging", "stg_x", source="unit test")
    assert d1["rows"] == 100
    assert d1["n_columns"] == 4
    assert d1["checksum_kind"] == "content-fingerprint"
    # same data -> identical checksum and version (built_at differs, version does not)
    assert d1["checksum"] == d2["checksum"]
    assert d1["version"] == d2["version"]
    assert {c["name"] for c in d1["columns"]} == {"id", "treatment", "visit", "conversion"}


def test_dataset_version_changes_when_data_changes():
    con = _tiny_con()
    before = prov.dataset_version(con, "x", "staging", "stg_x", source="t")["checksum"]
    con.execute("INSERT INTO staging.stg_x VALUES (999, 1, 1, 1)")
    after = prov.dataset_version(con, "x", "staging", "stg_x", source="t")["checksum"]
    assert before != after


def test_file_checksum_matches_hashlib(tmp_path):
    import hashlib
    p = tmp_path / "f.bin"
    p.write_bytes(b"liftlab-bytes")
    assert prov.file_checksum(p) == hashlib.md5(b"liftlab-bytes").hexdigest()


# ----------------------------------------------------------------------------- model versioning
def _model_row(name="S-learner \u00b7 treatment as a feature", qini=0.0768, auuc=0.0303):
    return {"model": name, "qini_auc": qini, "auuc": auuc, "qini_auc_train": 0.107,
            "qini_ci_low": 0.065, "qini_ci_high": 0.088}


def test_model_version_metadata_and_determinism():
    cfg = RunConfig()
    m1 = prov.model_version(_model_row(), cfg, "datav1", "criteo held-out", 1000, 400)
    m2 = prov.model_version(_model_row(), cfg, "datav1", "criteo held-out", 1000, 400)
    assert m1["version"] == m2["version"]                    # deterministic identity
    assert m1["algorithm"].startswith("S-learner")
    assert m1["hyperparameters"]["random_state"] == 0
    assert m1["hyperparameters"]["test_frac"] == cfg.test_frac
    assert m1["qini_auc"] == 0.0768 and m1["n_test"] == 400
    assert "config_fingerprint" in m1["reproducible_from"]


def test_model_version_changes_with_metrics_or_data():
    cfg = RunConfig()
    base = prov.model_version(_model_row(qini=0.0768), cfg, "dv1", "e", 1, 1)["version"]
    diff_metric = prov.model_version(_model_row(qini=0.0800), cfg, "dv1", "e", 1, 1)["version"]
    diff_data = prov.model_version(_model_row(qini=0.0768), cfg, "dv2", "e", 1, 1)["version"]
    assert base != diff_metric and base != diff_data


# ----------------------------------------------------------------------------- registries + persistence
def test_registry_append_is_unique(redirect_registries):
    path = prov.VERSIONS_DIR / "datasets.jsonl"
    rec = {"version": "v1", "name": "a"}
    assert prov._append_unique(path, [rec]) == 1
    assert prov._append_unique(path, [rec]) == 0                      # identical -> not duplicated
    assert prov._append_unique(path, [{"version": "v2", "name": "b"}]) == 1
    assert len(prov.read_registry("datasets")) == 2


def test_save_persists_marts_and_manifest(redirect_registries):
    con = _tiny_con()
    con.execute("CREATE SCHEMA marts")
    cfg = RunConfig()
    datasets = [prov.dataset_version(con, "x", "staging", "stg_x", source="t")]
    models = [prov.model_version(_model_row(), cfg, datasets[0]["version"], "held-out", 100, 40)]
    manifest = prov.build_run_manifest(cfg, datasets, models,
                                       step_durations={"criteo": 1234.5}, errors=[])
    summary = prov.save(con, datasets, models, manifest)
    assert summary["datasets_added"] == 1 and summary["models_added"] == 1

    # marts round-trip
    mv = con.execute("SELECT name, version, qini_auc FROM marts.model_versions").fetchall()
    assert mv[0][2] == pytest.approx(0.0768)
    rm = con.execute("SELECT run_id, n_models, config FROM marts.run_manifest").fetchone()
    assert rm[1] == 1
    assert json.loads(rm[2])["split_seed"] == cfg.split_seed        # nested JSON stored readably
    # manifest file + registries written
    assert prov.MANIFEST_PATH.exists()
    assert json.loads(prov.MANIFEST_PATH.read_text())["config_fingerprint"] == cfg.fingerprint()


# ----------------------------------------------------------------------------- structured logging
def test_json_formatter_emits_valid_json_with_fields():
    rec = logging.LogRecord("liftlab.test", logging.INFO, __file__, 1, "hello", None, None)
    rec.extra_fields = {"rows": 64000, "stage": "staging"}
    out = json.loads(L.JsonFormatter().format(rec))
    assert out["msg"] == "hello" and out["level"] == "INFO"
    assert out["logger"] == "liftlab.test" and out["rows"] == 64000 and out["stage"] == "staging"
    assert out["ts"].endswith("Z")


def test_event_and_timed_log_structured(caplog):
    log = L.get_logger("unit")
    with caplog.at_level(logging.INFO, logger="liftlab.unit"):
        L.event(log, "counted", rows=10)
        with L.timed(log, "work", stage="x"):
            pass
    msgs = [r.getMessage() for r in caplog.records]
    assert "counted" in msgs and "work started" in msgs and "work done" in msgs
    done = next(r for r in caplog.records if r.getMessage() == "work done")
    assert "duration_ms" in done.extra_fields and done.extra_fields["stage"] == "x"


def test_timed_logs_failure_and_reraises(caplog):
    log = L.get_logger("unit2")
    with caplog.at_level(logging.ERROR, logger="liftlab.unit2"):
        with pytest.raises(ValueError):
            with L.timed(log, "boom"):
                raise ValueError("nope")
    assert any(r.getMessage() == "boom failed" and r.levelno == logging.ERROR for r in caplog.records)


# ----------------------------------------------------------------------------- API: system / provenance / errors
@pytest.fixture()
def client_with_provenance(tmp_path, monkeypatch):
    """A tiny Hillstrom warehouse plus provenance marts saved into it."""
    from liftlab import data, export, readout
    from api import db
    from tests.test_api import _fake_hillstrom

    monkeypatch.setattr(data, "DATA", tmp_path)
    dbp = data.build_warehouse(_fake_hillstrom(), db_path=tmp_path / "liftlab.duckdb")
    rep = readout.run(readout.load(dbp))
    readout.save_to_warehouse(rep, dbp)
    export.export(dbp, tmp_path / "exports")

    # save provenance into the same warehouse
    monkeypatch.setattr(prov, "VERSIONS_DIR", tmp_path / "versions")
    monkeypatch.setattr(prov, "MANIFEST_PATH", tmp_path / "manifest.json")
    con = duckdb.connect(str(dbp))
    cfg = RunConfig()
    dv = prov.dataset_version(con, "hillstrom", "staging", "stg_customers", source="test")
    mv = prov.model_version(_model_row(), cfg, dv["version"], "held-out", 100, 40)
    manifest = prov.build_run_manifest(cfg, [dv], [mv], step_durations={"readout": 12.0}, errors=[])
    prov.save(con, [dv], [mv], manifest)
    con.close()

    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB_PATH", dbp)
    from api.main import app
    return TestClient(app), db


def test_health_has_uptime_and_version(client_with_provenance):
    client, _ = client_with_provenance
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and "uptime_s" in h and h["version"] == "2.0"


def test_system_endpoint_reports_real_state(client_with_provenance):
    client, _ = client_with_provenance
    s = client.get("/api/system").json()
    assert s["database"]["available"] is True and s["database"]["marts"] >= 1
    assert any(d["name"] == "hillstrom" and d["version"] for d in s["datasets"])
    assert s["datasets"][0]["age_hours"] is not None            # freshness computed
    assert any(m["version"] for m in s["models"])
    assert s["last_run"]["run_id"] and "readout" in s["last_run"]["step_durations_ms"]
    assert s["validation"]["total"] >= 1
    assert s["health"] in ("ok", "attention")


def test_provenance_endpoint_parses_nested_json(client_with_provenance):
    client, _ = client_with_provenance
    p = client.get("/api/provenance").json()
    assert isinstance(p["models"][0]["hyperparameters"], dict)   # parsed, not a string
    assert isinstance(p["datasets"][0]["columns"], list)


def test_system_down_when_no_warehouse(tmp_path, monkeypatch):
    from api import db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "missing.duckdb")
    from api.main import app
    s = TestClient(app).get("/api/system").json()
    assert s["health"] == "down" and s["database"]["available"] is False


def test_invalid_input_rejected():
    from api.main import app
    c = TestClient(app)
    # fraction must be in (0, 1]
    assert c.get("/api/uplift/targeting", params={"model": "S-learner", "fraction": 5}).status_code == 422
    assert c.get("/api/uplift/targeting", params={"model": "S-learner", "fraction": 0}).status_code == 422


def test_unhandled_error_returns_consistent_500(monkeypatch):
    """The exception handler wraps any uncaught error in a stable {error:{...}} body."""
    from api import db, main
    monkeypatch.setattr(db, "warehouse_exists", lambda: True)

    def boom(*a, **k):
        raise RuntimeError("db exploded")

    monkeypatch.setattr(db, "mart_rows", boom)
    client = TestClient(main.app, raise_server_exceptions=False)
    r = client.get("/api/provenance")
    assert r.status_code == 500
    body = r.json()
    assert body["error"]["type"] == "RuntimeError" and "detail" in body["error"]
