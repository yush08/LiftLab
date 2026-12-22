"""Explainability for the uplift models.

Everything here explains *why a model ranks a user as movable* — it is predictive
attribution, not a causal claim about the feature. A feature can dominate the uplift
score without causing the treatment response: it may proxy for something else, or
simply correlate with who was easy to move in this one historical test. We label the
outputs accordingly and never call an important feature a cause.

Three views, computed on the held-out split:
  - permutation importance on the *real* CATE function (model-agnostic): shuffle a
    feature, see how much the model's per-user uplift prediction moves.
  - SHAP, via a tree surrogate fit to the model's uplift score. SHAP's tree support
    does not cover the uplift meta-learners directly, so we explain a faithful
    surrogate of the score surface and say so.
  - the distribution of predicted treatment effects, and a top-vs-bottom feature
    contrast for the highest- and lowest-uplift segments.
"""
from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
import shap
from sklift.models import SoloModel, TwoModels

from .uplift import (FEATURES, S_LEARNER, T_LEARNER, X_LEARNER, META_LEARNERS,
                     _hgb, _hgb_reg)


def _fit_cate_functions(X_tr: pd.DataFrame, y_tr: np.ndarray, w_tr: np.ndarray) -> dict:
    """Return {model_name: callable(X) -> per-row predicted uplift}."""
    t = w_tr == 1
    solo = SoloModel(_hgb()).fit(X_tr, y_tr, w_tr)
    two = TwoModels(_hgb(), _hgb(), method="vanilla").fit(X_tr, y_tr, w_tr)
    mu0 = _hgb().fit(X_tr[~t], y_tr[~t])
    mu1 = _hgb().fit(X_tr[t], y_tr[t])
    d1 = y_tr[t] - mu0.predict_proba(X_tr[t])[:, 1]
    d0 = mu1.predict_proba(X_tr[~t])[:, 1] - y_tr[~t]
    tau1 = _hgb_reg().fit(X_tr[t], d1)
    tau0 = _hgb_reg().fit(X_tr[~t], d0)
    p = float(t.mean())
    return {
        S_LEARNER: lambda X: np.asarray(solo.predict(X), dtype=float),
        T_LEARNER: lambda X: np.asarray(two.predict(X), dtype=float),
        X_LEARNER: lambda X: p * tau0.predict(X) + (1.0 - p) * tau1.predict(X),
    }


def _permutation_importance(cate, Xe: pd.DataFrame, repeats: int, seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    base = cate(Xe)
    rows = []
    for f in FEATURES:
        deltas = []
        for _ in range(repeats):
            Xp = Xe.copy()
            Xp[f] = rng.permutation(Xp[f].to_numpy())
            deltas.append(float(np.mean(np.abs(cate(Xp) - base))))
        rows.append({"feature": f, "importance": float(np.mean(deltas)),
                     "importance_sd": float(np.std(deltas))})
    total = sum(r["importance"] for r in rows) or 1.0
    for r in rows:
        r["importance_share"] = r["importance"] / total
    return rows


def _shap_view(cate, Xe: pd.DataFrame, n_shap: int, n_local: int, seed: int):
    """Fit a tree surrogate to the model's uplift score, then SHAP the surrogate."""
    pred = cate(Xe)
    surrogate = _hgb_reg().fit(Xe, pred)
    Xs = Xe.iloc[:n_shap] if len(Xe) > n_shap else Xe
    pred_s = pred[:len(Xs)]
    expl = shap.TreeExplainer(surrogate)
    sv = np.asarray(expl.shap_values(Xs))
    base_value = float(np.asarray(expl.expected_value).ravel()[0])

    global_rows = [{"feature": f, "mean_abs_shap": float(np.mean(np.abs(sv[:, j])))}
                   for j, f in enumerate(FEATURES)]

    # local examples: highest / median / lowest predicted uplift within the SHAP sample
    order = np.argsort(pred_s)
    picks = {"Highest predicted uplift": order[-1],
             "Median predicted uplift": order[len(order) // 2],
             "Lowest predicted uplift": order[0]}
    if n_local < 3:
        picks = dict(list(picks.items())[:n_local])
    local_rows, example_rows = [], []
    for label, i in picks.items():
        example_rows.append({"example": label, "base_value": base_value,
                             "predicted_uplift": float(surrogate.predict(Xs.iloc[[i]])[0])})
        for j, f in enumerate(FEATURES):
            local_rows.append({"example": label, "feature": f,
                               "feature_value": float(Xs.iloc[i][f]),
                               "shap_value": float(sv[i, j])})
    return global_rows, local_rows, example_rows


def _distribution(pred: np.ndarray, bins: int = 30) -> list[dict]:
    counts, edges = np.histogram(pred, bins=bins)
    return [{"bin_lo": float(edges[i]), "bin_hi": float(edges[i + 1]),
             "bin_mid": float((edges[i] + edges[i + 1]) / 2), "count": int(counts[i])}
            for i in range(len(counts))]


def _feature_contrast(pred: np.ndarray, Xe: pd.DataFrame) -> list[dict]:
    """Mean feature value in the top vs bottom predicted-uplift decile, gap in SDs.
    Descriptive: it says what the high-uplift group looks like, not what causes uplift."""
    r = pd.Series(pred).rank(method="first", ascending=False)
    top = (r <= len(pred) * 0.1).to_numpy()
    bot = (r > len(pred) * 0.9).to_numpy()
    rows = []
    for f in FEATURES:
        col = Xe[f].to_numpy()
        sd = col.std() or 1.0
        rows.append({"feature": f, "top_mean": float(col[top].mean()),
                     "bottom_mean": float(col[bot].mean()),
                     "gap_sd": float((col[top].mean() - col[bot].mean()) / sd)})
    return rows


def explain(df: pd.DataFrame, models=META_LEARNERS, target: str = "visit",
            test_frac: float = 0.4, seed: int = 0, n_explain: int = 4000,
            n_shap: int = 2000, n_local: int = 3, perm_repeats: int = 5) -> dict:
    """Compute importance / SHAP / distribution / contrast for each CATE learner.

    Uses the same split seed as fit_and_score, so explanations describe the models
    evaluated on the Uplift page. Explains the three CATE meta-learners only;
    Treatment-only and Random are baselines, not interpretable effect models.
    """
    rng = np.random.default_rng(seed)
    is_test = rng.random(len(df)) < test_frac
    tr, te = df[~is_test], df[is_test]
    X_tr = tr[FEATURES]
    y_tr, w_tr = tr[target].to_numpy(), tr["treatment"].to_numpy()

    fns = _fit_cate_functions(X_tr, y_tr, w_tr)
    Xe = te[FEATURES].reset_index(drop=True)
    if len(Xe) > n_explain:
        Xe = Xe.sample(n=n_explain, random_state=seed).reset_index(drop=True)

    importance, shap_global, shap_local, shap_examples, distribution, contrast = ([] for _ in range(6))
    for name in models:
        cate = fns[name]
        for r in _permutation_importance(cate, Xe, perm_repeats, seed):
            importance.append({"model": name, **r})
        g, loc, ex = _shap_view(cate, Xe, n_shap, n_local, seed)
        shap_global += [{"model": name, **r} for r in g]
        shap_local += [{"model": name, **r} for r in loc]
        shap_examples += [{"model": name, **r} for r in ex]
        pred = cate(Xe)
        distribution += [{"model": name, **r} for r in _distribution(pred)]
        contrast += [{"model": name, **r} for r in _feature_contrast(pred, Xe)]

    return {"n_explain": int(len(Xe)), "models": list(models),
            "importance": importance, "shap": shap_global, "shap_local": shap_local,
            "shap_examples": shap_examples, "distribution": distribution, "contrast": contrast}


def save(con: duckdb.DuckDBPyConnection, res: dict) -> None:
    for name, key in {"uplift_importance": "importance", "uplift_shap": "shap",
                      "uplift_shap_local": "shap_local", "uplift_shap_examples": "shap_examples",
                      "uplift_distribution": "distribution", "uplift_feature_contrast": "contrast"}.items():
        con.register("tmp_frame", pd.DataFrame(res[key]))
        con.execute(f"CREATE OR REPLACE TABLE marts.{name} AS SELECT *, now() AS built_at FROM tmp_frame")
        con.unregister("tmp_frame")
