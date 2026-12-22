"""Rebuild only the uplift + explainability marts from the existing warehouse.

Use this after changing the uplift/explain code, without re-running the full
pipeline (no 14M-row Criteo reload). Requires a warehouse that already has
staging.stg_criteo (built once by scripts/run_pipeline.py).

    python scripts/build_uplift.py                 # 2M sample (matches the full pipeline)
    python scripts/build_uplift.py --sample 500000 # faster, for iteration
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import duckdb  # noqa: E402

from liftlab import explain, uplift  # noqa: E402
from api import db as apidb  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--sample", type=int, default=2_000_000)
ap.add_argument("--n-boot", type=int, default=200)
args = ap.parse_args()

t0 = time.time()
step = lambda m: print(f"[{time.time() - t0:6.1f}s] {m}", flush=True)  # noqa: E731

if not apidb.DB_PATH.exists():
    sys.exit(f"warehouse not found at {apidb.DB_PATH}; run scripts/run_pipeline.py first")

con = duckdb.connect(str(apidb.DB_PATH))
have = con.execute("SELECT COUNT(*) FROM information_schema.tables "
                   "WHERE table_schema='staging' AND table_name='stg_criteo'").fetchone()[0]
if not have:
    sys.exit("staging.stg_criteo missing; run scripts/run_pipeline.py (without --skip-criteo) first")

step(f"sampling {args.sample:,} users (seed 7)")
df = uplift.sample(con, args.sample)

step(f"fitting 5 models + bootstrap ({args.n_boot}) on {len(df):,} rows")
res = uplift.fit_and_score(df, n_boot=args.n_boot)
uplift.save(con, res)

step("explaining CATE learners (importance + SHAP + distribution)")
ex = explain.explain(df)
explain.save(con, ex)
con.close()

# refresh the uplift section of reports/summary.json without touching the rest
summ_path = ROOT / "reports" / "summary.json"
summ = json.loads(summ_path.read_text()) if summ_path.exists() else {}
summ.setdefault("criteo", {})
summ["criteo"]["models"] = res["models"]
summ["criteo"]["n_train"], summ["criteo"]["n_test"] = res["n_train"], res["n_test"]
summ["criteo"]["uncertainty"] = res["uncertainty"]
summ_path.write_text(json.dumps(summ, indent=2, default=float))

best = max(res["models"], key=lambda m: m["qini_auc"])
step(f"done. best Qini AUC: {best['model']} = {best['qini_auc']:.4f} "
     f"[{best['qini_ci_low']:.3f}, {best['qini_ci_high']:.3f}]")
