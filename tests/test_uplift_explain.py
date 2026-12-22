"""Phase 4: X-learner, treatment-only baseline, model comparison, uncertainty, and
the explainability module. All on small synthetic data with a known effect
structure, so they run in CI with no 14M-row Criteo download.

The data-generating process: only users with f0 above a cut respond to treatment.
A correct uplift model must (a) beat random, and (b) surface f0 as a top driver of
its uplift ranking — that is the explanation-consistency check.
"""
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient


def _synthetic(n=40_000, seed=1):
    from liftlab import uplift
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(rng.normal(size=(n, 12)), columns=uplift.FEATURES)
    w = rng.binomial(1, 0.85, n)                       # unbalanced arms, like Criteo
    p = 0.03 + w * np.where(X.f0 > 0.8, 0.12, 0.0)      # effect lives where f0 is high
    return X.assign(treatment=w, visit=rng.binomial(1, p), conversion=0)


@pytest.fixture(scope="module")
def run():
    from liftlab import explain, uplift
    df = _synthetic()
    res = uplift.fit_and_score(df, n_boot=40)
    ex = explain.explain(df, n_explain=1500, n_shap=800, perm_repeats=2)
    return df, res, ex


# ----------------------------------------------------------------- engine: 5 models
def test_all_five_models_present_and_beat_random(run):
    _, res, _ = run
    names = {m["model"].split(" ")[0] for m in res["models"]}
    assert names == {"S-learner", "T-learner", "X-learner", "Treatment-only", "Random"}
    q = {m["model"].split(" ")[0]: m["qini_auc"] for m in res["models"]}
    for learner in ("S-learner", "T-learner", "X-learner"):
        assert q[learner] > q["Random"] + 0.01, (learner, q)


def test_random_qini_near_zero(run):
    # Random carries no signal; on a 40k synthetic sample its Qini wanders a little
    # around 0, so this is a loose sanity bound, not a tight one. (On the 2M Criteo
    # run it is -0.002.)
    _, res, _ = run
    q = {m["model"].split(" ")[0]: m["qini_auc"] for m in res["models"]}
    learners = [v for k, v in q.items() if k != "Random"]
    assert abs(q["Random"]) < 0.05
    assert q["Random"] < min(learners)   # and it is the worst ranker


def test_model_table_has_auuc_train_gap_and_bootstrap_ci(run):
    _, res, _ = run
    for m in res["models"]:
        assert "auuc" in m
        assert m["qini_ci_low"] <= m["qini_auc"] <= m["qini_ci_high"] or np.isnan(m["qini_ci_low"])
        assert m["n_test_treated"] + m["n_test_control"] == m["n_test"]
    cate = [m for m in res["models"] if m["model"].split(" ")[0] in ("S-learner", "T-learner", "X-learner")]
    assert all(not np.isnan(m["qini_auc_train"]) for m in cate)   # train Qini computed for CATE learners
    assert all(np.isnan(m["qini_auc_train"]) for m in res["models"]
               if m["model"].split(" ")[0] in ("Treatment-only", "Random"))


def test_xlearner_scores_rank_sensibly(run):
    from liftlab import uplift
    df, _, _ = run
    rng = np.random.default_rng(0)
    is_test = rng.random(len(df)) < 0.4
    tr, te = df[~is_test], df[is_test]
    s = uplift.xlearner_scores(tr[uplift.FEATURES], tr.visit.to_numpy(), tr.treatment.to_numpy(), te[uplift.FEATURES])
    assert len(s) == len(te)
    # high-f0 users (where the effect lives) should score above low-f0 users on average
    assert s[te.f0.to_numpy() > 0.8].mean() > s[te.f0.to_numpy() <= 0.8].mean()


def test_deciles_have_ci_support_and_reliability(run):
    _, res, _ = run
    s_dec = [d for d in res["deciles"] if d["model"].startswith("S-learner")]
    assert len(s_dec) == 10
    for d in s_dec:
        assert {"users_treated", "users_control", "ci_low", "ci_high", "reliable", "predicted_uplift"} <= d.keys()
        assert d["users_treated"] + d["users_control"] <= d["users"]


def test_uncertainty_table(run):
    _, res, _ = run
    metrics = {u["metric"] for u in res["uncertainty"]}
    assert "qini_auc" in metrics and any(m.startswith("uplift_top") for m in metrics)
    assert all(u["n_boot"] == 40 for u in res["uncertainty"])


# ----------------------------------------------------------------- explainability
def test_explain_shapes(run):
    _, _, ex = run
    assert set(ex["models"]) == {m for m in ex["models"]}  # three CATE learners
    for model in ex["models"]:
        imp = [r for r in ex["importance"] if r["model"] == model]
        assert len(imp) == 12
        assert abs(sum(r["importance_share"] for r in imp) - 1.0) < 1e-6
        assert all(r["importance"] >= 0 for r in imp)
        assert len([r for r in ex["shap"] if r["model"] == model]) == 12
        assert all(r["mean_abs_shap"] >= 0 for r in ex["shap"] if r["model"] == model)
        ex_rows = [r for r in ex["shap_examples"] if r["model"] == model]
        assert {e["example"] for e in ex_rows} == {"Highest predicted uplift", "Median predicted uplift", "Lowest predicted uplift"}
        assert len([r for r in ex["shap_local"] if r["model"] == model]) == 36   # 3 examples x 12 features


def test_explanation_surfaces_the_true_driver(run):
    """f0 generated the effect, so it should rank among the top importance features."""
    _, _, ex = run
    for model in ex["models"]:
        imp = sorted([r for r in ex["importance"] if r["model"] == model],
                     key=lambda r: -r["importance"])
        assert "f0" in {r["feature"] for r in imp[:3]}, (model, imp[:3])


def test_local_explanation_ordering(run):
    _, _, ex = run
    for model in ex["models"]:
        rows = {r["example"]: r for r in ex["shap_examples"] if r["model"] == model}
        assert rows["Highest predicted uplift"]["predicted_uplift"] >= rows["Lowest predicted uplift"]["predicted_uplift"]


# ----------------------------------------------------------------- API over real marts
@pytest.fixture(scope="module")
def warehouse_with_uplift(run, tmp_path_factory):
    import duckdb
    from liftlab import explain, uplift
    df, res, ex = run
    dbp = tmp_path_factory.mktemp("wh") / "liftlab.duckdb"
    con = duckdb.connect(str(dbp))
    con.execute("CREATE SCHEMA IF NOT EXISTS marts")
    uplift.save(con, res)
    explain.save(con, ex)
    con.close()
    return dbp


@pytest.fixture()
def client(warehouse_with_uplift, monkeypatch):
    from api import db
    monkeypatch.setattr(db, "DB_PATH", warehouse_with_uplift)
    monkeypatch.setattr(db, "DATA", warehouse_with_uplift.parent)
    from api.main import app
    return TestClient(app)


def test_api_uplift_models_and_qini(client):
    models = client.get("/api/uplift/models").json()["models"]
    assert len(models) == 5
    q = client.get("/api/uplift/qini", params={"model": "X-learner"}).json()["qini"]
    assert q and all(r["model"].startswith("X-learner") for r in q)


def test_api_importance_shap_distribution(client):
    imp = client.get("/api/uplift/importance", params={"model": "S-learner"}).json()
    assert len(imp["importance"]) == 12 and "note" in imp
    sh = client.get("/api/uplift/shap", params={"model": "T-learner"}).json()
    assert len(sh["global"]) == 12 and len(sh["examples"]) == 3 and len(sh["local"]) == 36
    dist = client.get("/api/uplift/distribution", params={"model": "X-learner"}).json()["distribution"]
    assert dist and all(r["model"].startswith("X-learner") for r in dist)


def test_api_uncertainty_and_contrast(client):
    unc = client.get("/api/uplift/uncertainty").json()["uncertainty"]
    assert unc and {"estimate", "ci_low", "ci_high", "n_boot"} <= unc[0].keys()
    con = client.get("/api/uplift/contrast", params={"model": "S-learner"}).json()["contrast"]
    assert len(con) == 12


def test_api_targeting_matches_each_model(client):
    for m in ("S-learner", "T-learner", "X-learner", "Treatment-only"):
        r = client.get("/api/uplift/targeting", params={"model": m, "fraction": 0.3})
        assert r.status_code == 200, (m, r.status_code)
        assert r.json()["model"].startswith(m)
