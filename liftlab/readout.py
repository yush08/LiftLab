"""Produce a test readout for every email arm vs the no-email control."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from . import stats as S

METRICS = {"visited": "Site visit rate", "converted": "Conversion rate", "spend_2wk": "Spend per customer ($)"}
PRIMARY = "converted"


def load(db_path: Path) -> pd.DataFrame:
    con = duckdb.connect(str(db_path), read_only=True)
    df = con.execute("SELECT * FROM staging.stg_customers").df()
    con.close()
    return df


def run(df: pd.DataFrame) -> dict:
    out: dict = {"n": len(df)}
    out["srm"] = S.srm_check(df["arm"].value_counts().to_dict())

    ctrl = df[df.arm == "control"]
    base_cr = ctrl[PRIMARY].mean()
    out["design"] = {
        "baseline_conversion": base_cr,
        "mde_conversion_abs": S.mde_proportion(base_cr, len(ctrl)),
    }

    results = []
    for arm in ["mens_email", "womens_email"]:
        t = df[df.arm == arm]
        for m in METRICS:
            results.append(S.compare(m, arm, ctrl[m], t[m]).to_dict())
        # spend is very skewed (most customers spend 0), so also report a bootstrap CI
        results.append(S.compare("spend_2wk", arm, ctrl["spend_2wk"], t["spend_2wk"],
                                 method="bootstrap", n_boot=1000).to_dict())
        # CUPED on spend, using prior-year spend as the pre-period covariate
        pair = pd.concat([ctrl, t])
        adj, theta = S.cuped_adjust(pair["spend_2wk"], pair["spend_prior_year"])
        pair = pair.assign(spend_cuped=adj)
        r = S.compare("spend_2wk", arm, pair.loc[pair.arm == "control", "spend_cuped"],
                      pair.loc[pair.arm == arm, "spend_cuped"]).to_dict()
        r["method"] = f"cuped (theta={theta:.4f})"
        r["variance_reduction"] = 1 - np.var(adj) / np.var(pair["spend_2wk"])
        results.append(r)

    # Holm across the two arms on the primary metric (two comparisons read at once)
    prim = [r for r in results if r["metric"] == PRIMARY and r["method"] == "welch"]
    for r, adj_p in zip(prim, S.holm([r["p_value"] for r in prim])):
        r["p_holm"] = adj_p
    out["results"] = results

    # Guardrail: spend per buyer must not fall (an email shouldn't just pull forward small orders)
    guard = []
    for arm in ["mens_email", "womens_email"]:
        t = df[df.arm == arm]
        rc, rt, diff, lo, hi, p = S.ratio_delta_test(ctrl["spend_2wk"], ctrl["converted"],
                                                     t["spend_2wk"], t["converted"])
        guard.append({"arm": arm, "metric": "spend_per_buyer", "control": rc, "treatment": rt,
                      "diff": diff, "ci_low": lo, "ci_high": hi, "p_value": p,
                      "passed": bool(hi > -0.1 * rc)})  # fails only if the whole CI sits below a 10% drop
    out["guardrail"] = guard

    # Heterogeneous effects: lift with a CI in every prior-spend segment
    seg_rows = []
    for arm in ["mens_email", "womens_email"]:
        for seg, g in df.groupby("history_segment"):
            c, t = g[g.arm == "control"], g[g.arm == arm]
            for m in ["converted", "spend_2wk"]:
                diff, lo, hi, p = S.welch_test(c[m], t[m])
                seg_rows.append({"arm": arm, "history_segment": seg, "metric": m, "n_control": len(c),
                                 "n_treatment": len(t), "lift": diff, "ci_low": lo, "ci_high": hi, "p_value": p})
    seg_df = pd.DataFrame(seg_rows)
    seg_df["p_holm"] = S.holm(seg_df["p_value"].tolist())   # 28 comparisons: correct for it
    out["segments"] = seg_df.to_dict("records")
    return out


def to_markdown(rep: dict) -> str:
    lines = ["# Hillstrom email test: readout", ""]
    srm = rep["srm"]
    lines.append(f"- Customers: {rep['n']:,}")
    lines.append(f"- Sample ratio check: p = {srm['p_value']:.3f} "
                 f"({'mismatch, do not read' if srm['srm_detected'] else 'OK'})")
    d = rep["design"]
    lines.append(f"- Control conversion: {d['baseline_conversion']:.3%}; "
                 f"smallest lift this test could detect at 80% power: {d['mde_conversion_abs']:.3%} points")
    lines += ["", "| Arm | Metric | Method | Control | Treatment | Lift | 95% CI | p | p (Holm) |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in rep["results"]:
        pct = r["metric"] != "spend_2wk"
        f = (lambda v: f"{v:.3%}") if pct else (lambda v: f"{v:.3f}")
        holm_p = f"{r['p_holm']:.2g}" if "p_holm" in r else ""
        lines.append(f"| {r['arm']} | {METRICS[r['metric']]} | {r['method']} | {f(r['control_mean'])} | "
                     f"{f(r['treatment_mean'])} | {f(r['abs_lift'])} | [{f(r['ci_low'])}, {f(r['ci_high'])}] | "
                     f"{r['p_value']:.2g} | {holm_p} |")
    cup = [r for r in rep["results"] if r["method"].startswith("cuped")]
    lines.append("")
    for r in cup:
        lines.append(f"- CUPED on spend for {r['arm']} cut variance by {r['variance_reduction']:.1%}.")
    lines += ["", "## Guardrail: spend per buyer", "",
              "| Arm | Control | Treatment | Difference | 95% CI | Passed |", "|---|---|---|---|---|---|"]
    for g in rep["guardrail"]:
        lines.append(f"| {g['arm']} | ${g['control']:.2f} | ${g['treatment']:.2f} | ${g['diff']:.2f} | "
                     f"[${g['ci_low']:.2f}, ${g['ci_high']:.2f}] | {'yes' if g['passed'] else 'NO'} |")
    lines += ["", "## Conversion lift by prior-year spend segment", "",
              "| Arm | Segment | Lift | 95% CI | p (Holm, 28 tests) |", "|---|---|---|---|---|"]
    for r in rep["segments"]:
        if r["metric"] == "converted":
            lines.append(f"| {r['arm']} | {r['history_segment']} | {r['lift']:.2%} | "
                         f"[{r['ci_low']:.2%}, {r['ci_high']:.2%}] | {r['p_holm']:.2g} |")
    return "\n".join(lines) + "\n"


def save_to_warehouse(rep: dict, db_path: Path) -> None:
    """Store readout tables in the warehouse so Tableau and the SLA check can read them."""
    con = duckdb.connect(str(db_path))
    res = pd.DataFrame(rep["results"]).drop(columns=["variance_reduction", "p_holm"], errors="ignore")
    seg = pd.DataFrame(rep["segments"])
    guard = pd.DataFrame(rep["guardrail"])
    for name, frame in {"readout_results": res, "readout_segments": seg, "readout_guardrail": guard}.items():
        con.register("tmp_frame", frame)
        con.execute(f"CREATE OR REPLACE TABLE marts.{name} AS SELECT *, now() AS built_at FROM tmp_frame")
        con.unregister("tmp_frame")
    con.close()


def write(rep: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "hillstrom_readout.json").write_text(json.dumps(rep, indent=2, default=float))
    (out_dir / "hillstrom_readout.md").write_text(to_markdown(rep))
