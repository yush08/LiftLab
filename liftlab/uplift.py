"""Uplift modelling on the Criteo randomized ad test (about 14 million users).

Question a marketing team asks: the ad works on average, but who should we show
it to? Uplift models estimate, per user, how much the ad changes the chance of a
site visit, so the budget goes to people the ad actually moves.

Models compared (all ranked, then evaluated on a held-out sample):
  - S-learner      one model with treatment as a feature; uplift = p(y|treat) - p(y|ctrl)
  - T-learner      a separate outcome model per arm; uplift = mu1(x) - mu0(x)
  - X-learner      cross-fitted: impute effects, then model them (good when arms are
                   very unbalanced, as Criteo is at ~85% treated)
  - Treatment-only a response model fit on treated users only. A deliberately naive
                   baseline: it ranks users *likely to visit*, not users the ad *moves*.
                   Beating it is the whole point of uplift modelling.
  - Random         targeting at random; the floor. Its Qini AUC should sit near 0.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklift.metrics import qini_auc_score, qini_curve, uplift_at_k, uplift_auc_score
from sklift.models import SoloModel, TwoModels

from .data import DATA

FEATURES = [f"f{i}" for i in range(12)]

# Canonical model names. The leading token (S/T/X/Treatment/Random) is the key the
# API's _match_model and the frontend's short-name helper match on, so keep them
# distinct at the start.
S_LEARNER = "S-learner · treatment as a feature"
T_LEARNER = "T-learner · model per arm"
X_LEARNER = "X-learner · cross-fitted effects"
TREATMENT_ONLY = "Treatment-only · ranks likely visitors"
RANDOM = "Random targeting · baseline"
META_LEARNERS = (S_LEARNER, T_LEARNER, X_LEARNER)  # the three that estimate a CATE


def load_criteo(con: duckdb.DuckDBPyConnection) -> None:
    from sklift.datasets import fetch_criteo

    gz = DATA / "sklift" / "criteo.csv.gz"
    if not gz.exists():
        fetch_criteo(target_col="all", treatment_col="all", data_home=str(DATA / "sklift"))
    con.execute("SET enable_progress_bar = false")
    con.execute("CREATE SCHEMA IF NOT EXISTS raw")
    con.execute(f"CREATE OR REPLACE TABLE raw.criteo AS SELECT * FROM read_csv_auto('{gz}')")
    con.execute((Path(__file__).resolve().parents[1] / "sql" / "03_criteo.sql").read_text())


def prop_diff(x_c: int, n_c: int, x_t: int, n_t: int, alpha: float = 0.05) -> dict:
    pc, pt = x_c / n_c, x_t / n_t
    se = np.sqrt(pc * (1 - pc) / n_c + pt * (1 - pt) / n_t)
    z = stats.norm.ppf(1 - alpha / 2)
    d = pt - pc
    return {"control_rate": pc, "treatment_rate": pt, "abs_lift": d, "rel_lift": d / pc,
            "ci_low": d - z * se, "ci_high": d + z * se, "p_value": float(2 * stats.norm.sf(abs(d / se)))}


def readout_at_scale(con: duckdb.DuckDBPyConnection) -> dict:
    """Read out the whole 14M-row test with SQL aggregates only."""
    rows = con.execute("SELECT * FROM marts.criteo_arm_summary ORDER BY treatment").df()
    c, t = rows.iloc[0], rows.iloc[1]
    n = int(c.users + t.users)
    chi2, p_srm = stats.chisquare([c.users, t.users], [0.15 * n, 0.85 * n])
    return {
        "users": n,
        "treated_share": float(t.users / n),
        "srm_p_value": float(p_srm),
        "visit": prop_diff(int(c.visits), int(c.users), int(t.visits), int(t.users)),
        "conversion": prop_diff(int(c.conversions), int(c.users), int(t.conversions), int(t.users)),
    }


def sample(con: duckdb.DuckDBPyConnection, n: int, seed: int = 7) -> pd.DataFrame:
    return con.execute(
        f"SELECT {', '.join(FEATURES)}, treatment, visit, conversion FROM staging.stg_criteo "
        f"USING SAMPLE reservoir({n} ROWS) REPEATABLE ({seed})").df()


def _hgb():
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, random_state=0)


def _hgb_reg():
    return HistGradientBoostingRegressor(max_iter=200, learning_rate=0.1, max_leaf_nodes=31, random_state=0)


# ------------------------------------------------------------------ meta-learners that
# sklift doesn't ship. Both return per-row uplift scores on X_te.
def xlearner_scores(X_tr: pd.DataFrame, y_tr: np.ndarray, w_tr: np.ndarray, X_te: pd.DataFrame) -> np.ndarray:
    """X-learner (Kunzel et al. 2019) for a binary outcome, constant propensity.

    1. outcome models mu0, mu1; 2. impute per-unit effects D; 3. model D with tau0, tau1;
    4. blend by propensity. With a randomized test the propensity is just the treated share.
    """
    t = w_tr == 1
    mu0 = _hgb().fit(X_tr[~t], y_tr[~t])
    mu1 = _hgb().fit(X_tr[t], y_tr[t])
    d1 = y_tr[t] - mu0.predict_proba(X_tr[t])[:, 1]          # treated: actual - predicted-if-control
    d0 = mu1.predict_proba(X_tr[~t])[:, 1] - y_tr[~t]        # control: predicted-if-treated - actual
    tau1 = _hgb_reg().fit(X_tr[t], d1)
    tau0 = _hgb_reg().fit(X_tr[~t], d0)
    p = float(t.mean())
    return p * tau0.predict(X_te) + (1.0 - p) * tau1.predict(X_te)


def treatment_only_scores(X_tr: pd.DataFrame, y_tr: np.ndarray, w_tr: np.ndarray, X_te: pd.DataFrame) -> np.ndarray:
    """Response model fit on treated users only: ranks by p(visit | treated).

    This is NOT an uplift model. It targets likely visitors, many of whom would have
    visited anyway. Kept as a baseline to show that response != incrementality.
    """
    t = w_tr == 1
    m = _hgb().fit(X_tr[t], y_tr[t])
    return m.predict_proba(X_te)[:, 1]


def _decile_rows(model: str, s: np.ndarray, y: np.ndarray, w: np.ndarray,
                 predicted: np.ndarray | None = None, min_support: int = 100) -> list[dict]:
    """Observed uplift by decile of the score (1 = highest), with a two-proportion CI
    and a reliability flag for thinly-supported deciles."""
    dec = pd.qcut(pd.Series(s).rank(method="first", ascending=False), 10, labels=range(1, 11))
    out = []
    for d in range(1, 11):
        mask = (dec == d).to_numpy()
        yt, yc = y[mask & (w == 1)], y[mask & (w == 0)]
        nt, nc = len(yt), len(yc)
        row = {"model": model, "decile": d, "users": int(mask.sum()),
               "users_treated": nt, "users_control": nc,
               "observed_uplift": float(yt.mean() - yc.mean()) if nt and nc else float("nan"),
               "predicted_uplift": float(predicted[mask].mean()) if predicted is not None else float("nan")}
        if nt and nc:
            pt, pc = yt.mean(), yc.mean()
            se = np.sqrt(pt * (1 - pt) / nt + pc * (1 - pc) / nc)
            row["ci_low"], row["ci_high"] = float(row["observed_uplift"] - 1.96 * se), float(row["observed_uplift"] + 1.96 * se)
        else:
            row["ci_low"] = row["ci_high"] = float("nan")
        row["reliable"] = bool(min(nt, nc) >= min_support)
        out.append(row)
    return out


def _bootstrap_ci(y: np.ndarray, w: np.ndarray, s: np.ndarray, n_boot: int, seed: int,
                  k: float = 0.3) -> dict:
    """Percentile bootstrap CIs for Qini AUC and uplift-at-top-k. Only re-scores the
    fixed predictions on resampled rows, so it is cheap (no model refitting)."""
    rng = np.random.default_rng(seed)
    n = len(y)
    qa, uk = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        yt, wt, st = y[idx], w[idx], s[idx]
        if wt.sum() == 0 or (wt == 0).sum() == 0:
            continue
        try:
            qa.append(qini_auc_score(yt, st, wt))
            uk.append(uplift_at_k(yt, st, wt, strategy="overall", k=k))
        except Exception:
            continue
    pick = lambda a: (float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))) if a else (float("nan"), float("nan"))
    return {"qini_ci": pick(qa), "uplift_top_ci": pick(uk)}


def fit_and_score(df: pd.DataFrame, target: str = "visit", test_frac: float = 0.4,
                  seed: int = 0, n_boot: int = 200, top_k: float = 0.3) -> dict:
    """Fit every model on one train split, evaluate all of them on the held-out split.

    Returns marts-ready rows: model comparison (with AUUC, train/test Qini gap and a
    bootstrap CI), Qini curves, deciles with CIs, and an uncertainty table.
    """
    rng = np.random.default_rng(seed)
    is_test = rng.random(len(df)) < test_frac
    tr, te = df[~is_test], df[is_test]
    X_tr, X_te = tr[FEATURES], te[FEATURES]
    y_tr, w_tr = tr[target].to_numpy(), tr["treatment"].to_numpy()
    y, w = te[target].to_numpy(), te["treatment"].to_numpy()

    # --- fit / score. Keep the train-set scores too, for the overfitting gap.
    solo = SoloModel(_hgb()); solo.fit(X_tr, tr[target], tr["treatment"])
    two = TwoModels(_hgb(), _hgb(), method="vanilla"); two.fit(X_tr, tr[target], tr["treatment"])
    scores = {
        S_LEARNER: solo.predict(X_te),
        T_LEARNER: two.predict(X_te),
        X_LEARNER: xlearner_scores(X_tr, y_tr, w_tr, X_te),
        TREATMENT_ONLY: treatment_only_scores(X_tr, y_tr, w_tr, X_te),
        RANDOM: rng.random(len(te)),
    }
    train_scores = {
        S_LEARNER: solo.predict(X_tr),
        T_LEARNER: two.predict(X_tr),
        X_LEARNER: xlearner_scores(X_tr, y_tr, w_tr, X_tr),
    }

    ate = y[w == 1].mean() - y[w == 0].mean()
    summary, qini_rows, decile_rows, unc_rows = [], [], [], []
    for name, s in scores.items():
        q = float(qini_auc_score(y, s, w))
        auuc = float(uplift_auc_score(y, s, w))
        top = float(uplift_at_k(y, s, w, strategy="overall", k=top_k))
        boot = _bootstrap_ci(y, w, s, n_boot, seed=seed + 1, k=top_k)
        q_tr = float(qini_auc_score(y_tr, train_scores[name], w_tr)) if name in train_scores else float("nan")
        summary.append({
            "model": name, "qini_auc": q, "auuc": auuc,
            "qini_auc_train": q_tr, "qini_ci_low": boot["qini_ci"][0], "qini_ci_high": boot["qini_ci"][1],
            "uplift_top30": top, "uplift_all": float(ate),
            "extra_visits_per_1000_top30": float(top * 1000),
            "extra_visits_per_1000_random": float(ate * 1000),
            "n_test": int(len(y)), "n_test_treated": int((w == 1).sum()), "n_test_control": int((w == 0).sum()),
        })
        unc_rows.append({"model": name, "metric": "qini_auc", "estimate": q,
                         "ci_low": boot["qini_ci"][0], "ci_high": boot["qini_ci"][1], "n_boot": n_boot})
        unc_rows.append({"model": name, "metric": f"uplift_top{int(top_k*100)}", "estimate": top,
                         "ci_low": boot["uplift_top_ci"][0], "ci_high": boot["uplift_top_ci"][1], "n_boot": n_boot})

        xs, ys = qini_curve(y, s, w)
        stride = max(1, len(xs) // 200)
        for x_, y_ in zip(xs[::stride], ys[::stride]):
            qini_rows.append({"model": name, "users_targeted": int(x_), "incremental_visits": float(y_)})
        decile_rows.extend(_decile_rows(name, s, y, w))

    return {"n_train": int((~is_test).sum()), "n_test": int(is_test.sum()), "target": target,
            "top_k": top_k, "models": summary, "qini": qini_rows, "deciles": decile_rows,
            "uncertainty": unc_rows}


def save(con: duckdb.DuckDBPyConnection, res: dict) -> None:
    tables = {"uplift_models": res["models"], "uplift_qini": res["qini"],
              "uplift_deciles": res["deciles"]}
    if res.get("uncertainty"):
        tables["uplift_uncertainty"] = res["uncertainty"]
    for name, rows in tables.items():
        con.register("tmp_frame", pd.DataFrame(rows))
        con.execute(f"CREATE OR REPLACE TABLE marts.{name} AS SELECT *, now() AS built_at FROM tmp_frame")
        con.unregister("tmp_frame")
