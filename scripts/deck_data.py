"""Write the numbers the slide deck needs to reports/deck_data.json."""
import json
import os
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("LIFTLAB_DATA", ROOT / "data")) / "liftlab.duckdb"
con = duckdb.connect(str(DB), read_only=True)
q = lambda sql: con.execute(sql).df()  # noqa: E731

arms = q("SELECT arm, conversion_rate FROM marts.arm_summary ORDER BY conversion_rate")
res = q("SELECT arm, abs_lift, ci_low, ci_high, rel_lift FROM marts.readout_results "
        "WHERE metric = 'converted' AND method = 'welch'")
qini = q("""SELECT CASE WHEN model LIKE 'S-%' THEN 'Best model' ELSE 'Random targeting' END AS model,
                   users_targeted, incremental_visits FROM marts.uplift_qini
            WHERE model LIKE 'S-%' OR model LIKE 'Random%' ORDER BY model, users_targeted""")
dec = q("SELECT decile, observed_uplift FROM marts.uplift_deciles WHERE model LIKE 'S-%' ORDER BY decile")
models = q("SELECT model, qini_auc, uplift_top30, uplift_all FROM marts.uplift_models")
peek = q("SELECT method, true_lift, reject_rate, avg_stop_day FROM marts.peeking_simulation")
crit = q("SELECT * FROM marts.criteo_arm_summary ORDER BY treatment")

# Qini on a common grid of 10 points (every 10% of users) so both lines share labels
grid = {}
for m, g in qini.groupby("model"):
    n = g.users_targeted.max()
    grid[m] = [float(g.loc[(g.users_targeted - n * k / 10).abs().idxmin(), "incremental_visits"]) for k in range(11)]

best = models[models.model.str.startswith("S-")].iloc[0]
out = {
    "arms": arms.to_dict("records"), "lift": res.to_dict("records"),
    "qini": grid, "deciles": dec.to_dict("records"), "peeking": peek.to_dict("records"),
    "best": best.to_dict(),
    "share_of_effect_top30": float(0.3 * best.uplift_top30 / best.uplift_all),
    "criteo": crit.to_dict("records"),
}
(ROOT / "reports" / "deck_data.json").write_text(json.dumps(out, indent=2, default=float))
print(json.dumps({k: out[k] for k in ("best", "share_of_effect_top30")}, default=float))
sys.exit(0)
