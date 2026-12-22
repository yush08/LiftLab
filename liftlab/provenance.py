"""Dataset, model and run versioning — so every number can be traced to the exact
data, code config and seed that produced it.

Three registries, all append-only JSON-lines under reports/versions/ (history is
never overwritten), plus a current-state snapshot in the warehouse (marts.*) for
the API and a per-run reports/manifest.json:

  dataset_versions  name, version, source, rows, columns, checksum, split, built_at
  model_versions    name, version, algorithm, hyperparameters, train/eval data,
                    qini_auc, auuc, ci, artifact_location, built_at
  run_manifest      run_id, git_commit, config (+fingerprint), dataset/model
                    versions, metrics, step_durations, errors, timestamps

A version id is a short content hash: identical inputs -> identical id (so a
re-run does not create a spurious new version), any change -> a new id.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from .config import RunConfig
from .logging_setup import get_logger

log = get_logger("provenance")

ROOT = Path(__file__).resolve().parents[1]
VERSIONS_DIR = ROOT / "reports" / "versions"
MANIFEST_PATH = ROOT / "reports" / "manifest.json"

LIFTLAB_VERSION = "2.0"


# ----------------------------------------------------------------------------- hashing
def _short_hash(*parts) -> str:
    blob = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def file_checksum(path: str | Path) -> str:
    """Full md5 of a file's bytes (used for small source files like the parquet)."""
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


# ----------------------------------------------------------------------------- datasets
def table_fingerprint(con: duckdb.DuckDBPyConnection, schema: str, table: str) -> tuple[int, list[dict], str]:
    """Cheap, deterministic content fingerprint for a warehouse table: one scan for
    the row count and the rounded sum of every numeric column. Not a byte checksum
    (the 14M-row Criteo table never materializes to a single file), but it changes
    whenever the data changes and is stable across identical rebuilds."""
    cols = con.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema=? AND table_name=? ORDER BY ordinal_position", [schema, table]
    ).fetchall()
    columns = [{"name": c, "type": t} for c, t in cols]
    numeric = [c for c, t in cols if any(k in t.upper() for k in
                                         ("INT", "DECIMAL", "DOUBLE", "FLOAT", "REAL", "NUMERIC", "BIGINT"))]
    agg = ["COUNT(*)"] + [f"COALESCE(SUM(CAST({c} AS DOUBLE)),0)" for c in numeric]
    row = con.execute(f"SELECT {', '.join(agg)} FROM {schema}.{table}").fetchone()
    n = int(row[0])
    sums = {c: round(float(v), 4) for c, v in zip(numeric, row[1:])}
    checksum = _short_hash("fp", schema, table, columns, sums)
    return n, columns, checksum


def dataset_version(con: duckdb.DuckDBPyConnection, name: str, schema: str, table: str,
                    source: str, split: dict | None = None,
                    file_path: str | Path | None = None) -> dict:
    n, columns, content_fp = table_fingerprint(con, schema, table)
    checksum = file_checksum(file_path) if file_path and Path(file_path).exists() else content_fp
    checksum_kind = "md5-file" if (file_path and Path(file_path).exists()) else "content-fingerprint"
    version = _short_hash("dataset", name, schema, table, n, columns, checksum)
    rec = {
        "name": name, "version": version, "source": source,
        "location": f"{schema}.{table}", "rows": n, "n_columns": len(columns),
        "columns": columns, "checksum": checksum, "checksum_kind": checksum_kind,
        "split": split or {}, "built_at": _now(),
    }
    event_fields = {"dataset": name, "version": version, "rows": n}
    log.info("dataset version", extra={"extra_fields": event_fields})
    return rec


# ----------------------------------------------------------------------------- models
def model_version(model_row: dict, config: RunConfig, train_dataset_version: str,
                  eval_dataset: str, n_train: int | None, n_test: int | None) -> dict:
    """Build a versioned metadata record for one trained model from its scored
    summary row + the config it was trained under."""
    name = model_row["model"]
    family = name.split("\u00b7")[0].strip().split(" ")[0]  # 'S-learner' etc.
    algorithm = (f"{family} meta-learner over HistGradientBoosting"
                 if family not in ("Random", "Treatment-only")
                 else ("Random ordering (baseline)" if family == "Random"
                       else "Response model (baseline): P(visit) ranking"))
    hyperparameters = {
        "base_estimator": "HistGradientBoosting", **config.hgb_params,
        "test_frac": config.test_frac, "split_seed": config.split_seed,
        "sample_n": config.criteo_sample_n, "sample_seed": config.sample_seed,
    }
    qini = model_row.get("qini_auc")
    auuc = model_row.get("auuc")
    version = _short_hash("model", name, algorithm, hyperparameters,
                          train_dataset_version, round(qini, 6) if qini is not None else None,
                          round(auuc, 6) if auuc is not None else None)
    rec = {
        "name": name, "version": version, "algorithm": algorithm,
        "hyperparameters": hyperparameters,
        "train_dataset_version": train_dataset_version, "eval_dataset": eval_dataset,
        "n_train": n_train, "n_test": n_test,
        "qini_auc": qini, "auuc": auuc,
        "qini_auc_train": model_row.get("qini_auc_train"),
        "qini_ci_low": model_row.get("qini_ci_low"),
        "qini_ci_high": model_row.get("qini_ci_high"),
        # The fitted estimator is not pickled (it is cheaply + deterministically
        # reproducible from this config + seed). Its scored outputs live here:
        "artifact_location": "marts.uplift_models, marts.uplift_qini, marts.uplift_deciles",
        "reproducible_from": {"config_fingerprint": config.fingerprint(),
                              "train_dataset_version": train_dataset_version},
        "built_at": _now(),
    }
    return rec


# ----------------------------------------------------------------------------- registries
def _append_unique(path: Path, records: list[dict]) -> int:
    """Append records whose 'version' is not already in the JSONL file. Returns the
    number actually added. This is how history accrues without overwriting and
    without duplicating identical re-runs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    seen.add(json.loads(line)["version"])
                except Exception:
                    pass
    added = 0
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            if r["version"] not in seen:
                f.write(json.dumps(r, default=str) + "\n")
                seen.add(r["version"])
                added += 1
    return added


def read_registry(name: str) -> list[dict]:
    """All historical records for 'datasets' | 'models' | 'runs'."""
    path = VERSIONS_DIR / f"{name}.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


# ----------------------------------------------------------------------------- run manifest
def build_run_manifest(config: RunConfig, datasets: list[dict], models: list[dict],
                       step_durations: dict | None = None, errors: list | None = None,
                       started_at: str | None = None) -> dict:
    return {
        "run_id": uuid.uuid4().hex[:12],
        "liftlab_version": LIFTLAB_VERSION,
        "git_commit": _git_commit(),
        "started_at": started_at or _now(),
        "finished_at": _now(),
        "config": config.to_dict(),
        "config_fingerprint": config.fingerprint(),
        "dataset_versions": {d["name"]: d["version"] for d in datasets},
        "model_versions": {m["name"]: m["version"] for m in models},
        "metrics": {m["name"]: {"qini_auc": m.get("qini_auc"), "auuc": m.get("auuc")}
                    for m in models},
        "step_durations_ms": step_durations or {},
        "errors": errors or [],
    }


# ----------------------------------------------------------------------------- persistence
def _materialize(con: duckdb.DuckDBPyConnection, table: str, rows: list[dict]) -> None:
    con.execute("CREATE SCHEMA IF NOT EXISTS marts")
    df = pd.DataFrame(rows)
    if df.empty:
        return
    # JSON-ify nested columns so DuckDB stores a readable string, not a struct.
    for col in df.columns:
        if df[col].map(lambda v: isinstance(v, (dict, list))).any():
            df[col] = df[col].map(lambda v: json.dumps(v, default=str) if isinstance(v, (dict, list)) else v)
    con.register("tmp_prov", df)
    con.execute(f"CREATE OR REPLACE TABLE marts.{table} AS SELECT * FROM tmp_prov")
    con.unregister("tmp_prov")


def save(con: duckdb.DuckDBPyConnection, datasets: list[dict], models: list[dict],
         manifest: dict) -> dict:
    """Append to the append-only registries, refresh the current-state marts, and
    write reports/manifest.json. Returns a small summary for logging."""
    added_d = _append_unique(VERSIONS_DIR / "datasets.jsonl", datasets)
    added_m = _append_unique(VERSIONS_DIR / "models.jsonl", models)
    added_r = _append_unique(VERSIONS_DIR / "runs.jsonl", [{**manifest, "version": manifest["run_id"]}])

    _materialize(con, "dataset_versions", datasets)
    _materialize(con, "model_versions", models)
    _materialize(con, "run_manifest", [{
        "run_id": manifest["run_id"], "git_commit": manifest["git_commit"],
        "liftlab_version": manifest["liftlab_version"],
        "config_fingerprint": manifest["config_fingerprint"],
        "started_at": manifest["started_at"], "finished_at": manifest["finished_at"],
        "n_datasets": len(datasets), "n_models": len(models),
        "n_errors": len(manifest["errors"]),
        "config": manifest["config"], "errors": manifest["errors"],
        "step_durations_ms": manifest["step_durations_ms"],
    }])

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, default=str))
    summary = {"datasets_added": added_d, "models_added": added_m, "runs_added": added_r,
               "run_id": manifest["run_id"]}
    log.info("provenance saved", extra={"extra_fields": summary})
    return summary
