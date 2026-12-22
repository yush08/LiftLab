"""Materialize dataset/model/run provenance from the warehouse that is already
built — no model refit, no 14M reload. Reads reports/summary.json for the model
metrics produced by the last real run and fingerprints the live staging tables.

    python scripts/build_provenance.py

Use this to (re)generate the version registries and marts.{dataset_versions,
model_versions,run_manifest} after a pipeline run, or to backfill them for a
warehouse built before provenance existed. A full `run_pipeline.py` also writes
provenance at the end from the live run config and durations.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import duckdb  # noqa: E402

from liftlab import provenance as prov  # noqa: E402
from liftlab.config import RunConfig  # noqa: E402
from liftlab.logging_setup import event, get_logger, setup_logging  # noqa: E402

setup_logging(logfile=ROOT / "reports" / "logs" / "provenance.log")
log = get_logger("build_provenance")

DB_PATH = Path(__import__("os").environ.get("LIFTLAB_DATA", ROOT / "data")) / "liftlab.duckdb"
SUMMARY = ROOT / "reports" / "summary.json"


def main() -> int:
    started = prov._now()
    if not DB_PATH.exists():
        event(log, "warehouse missing", level=40, db_path=str(DB_PATH))
        print(f"warehouse not found at {DB_PATH}; run scripts/run_pipeline.py first")
        return 1

    cfg = RunConfig()
    summary = json.loads(SUMMARY.read_text()) if SUMMARY.exists() else {}
    con = duckdb.connect(str(DB_PATH))

    datasets, models = [], []

    # ---- datasets -----------------------------------------------------------
    tables = con.execute("SELECT table_name FROM information_schema.tables "
                         "WHERE table_schema='staging'").fetchall()
    present = {t[0] for t in tables}
    if "stg_customers" in present:
        hill_parquet = DB_PATH.parent / "raw" / "hillstrom.parquet"
        datasets.append(prov.dataset_version(
            con, "hillstrom", "staging", "stg_customers",
            source="MineThatData Hillstrom email experiment (2008)",
            split={"design": "3 equal arms, randomized at source"},
            file_path=hill_parquet if hill_parquet.exists() else None))
    if "stg_criteo" in present:
        c = summary.get("criteo", {})
        split = {"sample_n": cfg.criteo_sample_n, "sample_seed": cfg.sample_seed,
                 "test_frac": cfg.test_frac, "split_seed": cfg.split_seed,
                 "n_train": c.get("n_train"), "n_test": c.get("n_test")}
        datasets.append(prov.dataset_version(
            con, "criteo", "staging", "stg_criteo",
            source="Criteo Uplift Prediction advertising experiment (2018)",
            split=split))

    criteo_dv = next((d["version"] for d in datasets if d["name"] == "criteo"), "unknown")

    # ---- models (from the last real run's metrics) --------------------------
    c = summary.get("criteo", {})
    for row in c.get("models", []):
        models.append(prov.model_version(
            row, cfg, train_dataset_version=criteo_dv, eval_dataset="criteo held-out",
            n_train=c.get("n_train"), n_test=c.get("n_test")))

    manifest = prov.build_run_manifest(cfg, datasets, models,
                                       step_durations={}, errors=[], started_at=started)
    res = prov.save(con, datasets, models, manifest)
    con.close()

    event(log, "provenance built", datasets=len(datasets), models=len(models), **res)
    print(f"provenance: {len(datasets)} datasets, {len(models)} models, run {res['run_id']}")
    print(f"  registries: {prov.VERSIONS_DIR}")
    print(f"  manifest:   {prov.MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
