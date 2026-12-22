"""LiftLab end to end: warehouse, readouts, uplift models, peeking study, SLA checks,
Tableau extracts, charts and provenance. Set LIFTLAB_DATA to keep the large data
outside the repo.

    python scripts/run_pipeline.py            # full run (downloads ~310 MB Criteo once)
    python scripts/run_pipeline.py --skip-criteo

Every run records its config, dataset/model versions and step durations to
reports/manifest.json, reports/versions/*.jsonl and marts.{dataset,model}_versions.
Structured logs go to reports/logs/pipeline.log.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import duckdb  # noqa: E402

from liftlab import charts, data, explain, export, provenance, readout, sequential, sla, uplift  # noqa: E402
from liftlab.config import RunConfig  # noqa: E402
from liftlab.logging_setup import event, get_logger, setup_logging  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--skip-criteo", action="store_true")
ap.add_argument("--sample", type=int, default=None, help="Criteo rows used to fit uplift models")
args = ap.parse_args()

cfg = RunConfig()
if args.sample:
    cfg.criteo_sample_n = args.sample

setup_logging(logfile=ROOT / "reports" / "logs" / "pipeline.log")
log = get_logger("pipeline")
REPORTS = ROOT / "reports"
t0 = time.time()
started_at = provenance._now()
durations: dict[str, float] = {}
errors: list[dict] = []
_marks: dict[str, float] = {}


def step(key: str, msg: str):
    now = time.perf_counter()
    if _marks:  # close out the previous step's duration
        prev_key = next(reversed(_marks))
        durations[prev_key] = round((now - _marks[prev_key]) * 1000, 1)
    _marks[key] = now
    print(f"[{time.time() - t0:6.1f}s] {msg}", flush=True)
    event(log, msg, step=key)


step("hillstrom_warehouse", "1/8 Hillstrom warehouse")
db = data.build_warehouse()

step("hillstrom_readout", "2/8 Hillstrom readout")
rep = readout.run(readout.load(db))
readout.save_to_warehouse(rep, db)
readout.write(rep, REPORTS)

summary = {"hillstrom": {k: rep[k] for k in ("n", "srm", "design", "guardrail")}}
summary["hillstrom"]["primary"] = [r for r in rep["results"] if r["metric"] == "converted"]

con = duckdb.connect(str(db))
res = None
if not args.skip_criteo:
    step("criteo", f"3/8 Criteo load + fit {cfg.criteo_sample_n:,} sampled users")
    have = con.execute("SELECT COUNT(*) FROM information_schema.tables "
                       "WHERE table_schema = 'raw' AND table_name = 'criteo'").fetchone()[0]
    if not have:
        uplift.load_criteo(con)
    scale = uplift.readout_at_scale(con)
    sample_df = uplift.sample(con, cfg.criteo_sample_n, seed=cfg.sample_seed)
    res = uplift.fit_and_score(sample_df, test_frac=cfg.test_frac, seed=cfg.split_seed,
                               n_boot=cfg.n_boot, top_k=cfg.top_k)
    uplift.save(con, res)
    step("explain", "    explaining CATE learners (importance + SHAP + distribution)")
    ex = explain.explain(sample_df, test_frac=cfg.test_frac, seed=cfg.split_seed)
    explain.save(con, ex)
    summary["criteo"] = {"readout": scale, "models": res["models"], "n_train": res["n_train"],
                         "n_test": res["n_test"], "uncertainty": res["uncertainty"]}

step("peeking", "4/8 Peeking simulation")
peek = sequential.run()
con.register("tmp_frame", peek)
con.execute("CREATE OR REPLACE TABLE marts.peeking_simulation AS SELECT *, now() AS built_at FROM tmp_frame")
con.unregister("tmp_frame")
summary["peeking"] = peek.to_dict("records")

step("sla", "5/8 SLA checks")
checks = sla.run_checks(db, con=con)  # reuse the open connection; no conflicting read-only open
(REPORTS / "sla.md").write_text("# Data checks\n\n" + sla.report(checks) + "\n")
export.write_checks(checks, ROOT / "exports")
summary["sla"] = [c.__dict__ for c in checks]
for c in checks:
    if not c.passed:
        errors.append({"stage": "sla", "check": c.name, "detail": c.detail})

step("tableau", "6/8 Tableau extracts")
files = export.export(db, ROOT / "exports", con=con)

step("charts", "7/8 Charts")
figs = charts.make_all(db, REPORTS / "figures", con=con)

step("provenance", "8/8 Provenance (dataset/model versions + manifest)")
(REPORTS / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
# close out the last step's duration
durations["provenance"] = round((time.perf_counter() - _marks["provenance"]) * 1000, 1)

datasets, models = [], []
datasets.append(provenance.dataset_version(
    con, "hillstrom", "staging", "stg_customers",
    source="MineThatData Hillstrom email experiment (2008)",
    split={"design": "3 equal arms, randomized at source"},
    file_path=data.DATA / "raw" / "hillstrom.parquet"))
if not args.skip_criteo and res is not None:
    c = summary["criteo"]
    datasets.append(provenance.dataset_version(
        con, "criteo", "staging", "stg_criteo",
        source="Criteo Uplift Prediction advertising experiment (2018)",
        split={"sample_n": cfg.criteo_sample_n, "sample_seed": cfg.sample_seed,
               "test_frac": cfg.test_frac, "split_seed": cfg.split_seed,
               "n_train": c["n_train"], "n_test": c["n_test"]}))
    criteo_dv = datasets[-1]["version"]
    for row in res["models"]:
        models.append(provenance.model_version(
            row, cfg, train_dataset_version=criteo_dv, eval_dataset="criteo held-out",
            n_train=c["n_train"], n_test=c["n_test"]))

manifest = provenance.build_run_manifest(cfg, datasets, models, step_durations=durations,
                                         errors=errors, started_at=started_at)
provenance.save(con, datasets, models, manifest)
con.close()

failed = [c.name for c in checks if not c.passed]
msg = f"done: {len(files)} extracts, {len(figs)} charts, run {manifest['run_id']}, " \
      f"SLA {'FAILED: ' + ', '.join(failed) if failed else 'all pass'}"
step("end", msg)  # noqa: F841  (records provenance duration already closed above)
event(log, "pipeline finished", run_id=manifest["run_id"], sla_failed=failed,
      extracts=len(files), charts=len(figs))
sys.exit(1 if failed else 0)
