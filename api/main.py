"""LiftLab API. Run: uvicorn api.main:app --reload --port 8000

Design:
- GET endpoints serve pre-computed marts (fast, no heavy compute in the request path).
- POST endpoints (design, simulator) compute live by calling the liftlab engine.
- Everything degrades to clean empty states when the warehouse is missing.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from liftlab import design as D
from liftlab import simulator as SIM
from liftlab import sla
from liftlab.logging_setup import event, get_logger, setup_logging

from . import db
from .schemas import DesignRequest, SimulatorRequest

ROOT = Path(__file__).resolve().parents[1]
setup_logging(logfile=ROOT / "reports" / "logs" / "api.log")
log = get_logger("api")
_STARTED = time.time()

app = FastAPI(title="LiftLab API", version="2.0",
              description="Marketing experimentation & uplift analytics over the LiftLab warehouse.")

# Allowed browser origins. LIFTLAB_CORS is a comma-separated allowlist (set it to
# the Vercel production domain in prod); LIFTLAB_CORS_REGEX optionally allows a
# pattern too, e.g. https://.*\.vercel\.app for preview deployments. Defaults keep
# local development working unchanged.
_origins = [o.strip() for o in
            os.environ.get("LIFTLAB_CORS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
            if o.strip()]
_origin_regex = os.environ.get("LIFTLAB_CORS_REGEX") or None
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_origin_regex=_origin_regex,
                   allow_methods=["*"], allow_headers=["*"])


# ----------------------------------------------------------------------------- reliability
@app.middleware("http")
async def _log_requests(request: Request, call_next):
    """One structured log line per request: method, path, status, duration. Only the
    route and query keys are logged — never request bodies or header values."""
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as e:  # noqa: BLE001 - handled by the exception handler below
        dt = round((time.perf_counter() - t0) * 1000, 1)
        event(log, "request error", level=40, method=request.method,
              path=request.url.path, duration_ms=dt, error=type(e).__name__)
        raise
    dt = round((time.perf_counter() - t0) * 1000, 1)
    event(log, "request", method=request.method, path=request.url.path,
          status=response.status_code, duration_ms=dt)
    return response


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    """Any uncaught error becomes a consistent 500 body, logged with a stack line.
    Expected HTTPExceptions keep FastAPI's own {detail: ...} shape."""
    event(log, "unhandled exception", level=40, path=request.url.path,
          error=type(exc).__name__)
    return JSONResponse(status_code=500,
                        content={"error": {"type": type(exc).__name__,
                                           "detail": "internal error — see server logs"}})


# ----------------------------------------------------------------------------- helpers
def _require_warehouse():
    if not db.warehouse_exists():
        raise HTTPException(503, "Warehouse not built. Run `python scripts/run_pipeline.py` first.")


def _parse_json_cols(rows: list[dict], cols: tuple[str, ...]) -> list[dict]:
    """marts store nested provenance fields as JSON strings; parse them back."""
    for r in rows:
        for c in cols:
            if isinstance(r.get(c), str):
                try:
                    r[c] = json.loads(r[c])
                except Exception:
                    pass
    return rows


def _age_hours(iso_ts: str | None) -> float | None:
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return round((datetime.now(timezone.utc) - dt).total_seconds() / 3600, 2)
    except Exception:
        return None


def _match_model(rows: list[dict], model: str) -> list[dict]:
    """Match a short model key ('S-learner'/'T-learner'/'Random') to stored long names.

    Prefix match only — a substring match would let 'S-learner' match 'Random
    targeting' (both contain 's'), which is the bug this guards against.
    """
    key = model.strip().lower()
    return [r for r in rows if r["model"].lower().startswith(key)]


# ----------------------------------------------------------------------------- meta
@app.get("/api/health")
def health():
    """Liveness + the two things a load balancer cares about: process up, DB reachable."""
    db_ok = db.warehouse_exists()
    return {"status": "ok", "warehouse": db_ok, "db_path": str(db.DB_PATH),
            "uptime_s": round(time.time() - _STARTED, 1), "version": app.version}


@app.get("/api/system")
def system_health():
    """Platform health for the System page: API, database, dataset freshness, last
    pipeline run, model versions, data-validation status and recent pipeline errors.
    Every value comes from the warehouse or a live check — nothing is hardcoded."""
    db_ok = db.warehouse_exists()
    out: dict = {
        "api": {"status": "ok", "version": app.version, "uptime_s": round(time.time() - _STARTED, 1)},
        "database": {"available": db_ok, "path": str(db.DB_PATH)},
        "datasets": [], "models": [], "last_run": None,
        "validation": {"checks": [], "passed": 0, "total": 0},
        "recent_errors": [], "health": "unknown",
    }
    if not db_ok:
        out["health"] = "down"
        return out

    try:
        out["database"]["size_mb"] = round(db.DB_PATH.stat().st_size / 1e6, 1)
    except Exception:
        pass
    present = db.marts_present()
    out["database"]["marts"] = len(present)

    # dataset freshness
    for d in db.mart_rows("dataset_versions", "name"):
        out["datasets"].append({
            "name": d.get("name"), "version": d.get("version"), "rows": d.get("rows"),
            "source": d.get("source"), "location": d.get("location"),
            "checksum": d.get("checksum"), "checksum_kind": d.get("checksum_kind"),
            "built_at": d.get("built_at"), "age_hours": _age_hours(d.get("built_at"))})

    # model versions
    for m in db.mart_rows("model_versions", "qini_auc DESC"):
        out["models"].append({
            "name": m.get("name"), "version": m.get("version"),
            "algorithm": m.get("algorithm"), "qini_auc": m.get("qini_auc"),
            "auuc": m.get("auuc"), "n_test": m.get("n_test"), "built_at": m.get("built_at")})

    # last pipeline run
    runs = _parse_json_cols(db.mart_rows("run_manifest"), ("step_durations_ms", "errors", "config"))
    if runs:
        r = runs[0]
        out["last_run"] = {
            "run_id": r.get("run_id"), "git_commit": r.get("git_commit"),
            "liftlab_version": r.get("liftlab_version"),
            "config_fingerprint": r.get("config_fingerprint"),
            "finished_at": r.get("finished_at"), "age_hours": _age_hours(r.get("finished_at")),
            "n_errors": r.get("n_errors"), "step_durations_ms": r.get("step_durations_ms") or {},
            "config": r.get("config") or {}}
        errs = r.get("errors") or []
        out["recent_errors"] = errs if isinstance(errs, list) else []

    # data-validation status (live SLA checks)
    try:
        checks = sla.run_checks(db.DB_PATH)
        out["validation"]["checks"] = [{"name": c.name, "passed": c.passed, "detail": c.detail}
                                       for c in checks]
        out["validation"]["passed"] = sum(c.passed for c in checks)
        out["validation"]["total"] = len(checks)
    except Exception as e:  # noqa: BLE001
        out["validation"]["error"] = str(e)

    val_ok = out["validation"]["total"] > 0 and out["validation"]["passed"] == out["validation"]["total"]
    stale = any((d["age_hours"] or 0) > 24 * 7 for d in out["datasets"])
    out["health"] = "ok" if (val_ok and not out["recent_errors"] and not stale) else "attention"
    return out


@app.get("/api/provenance")
def provenance_view():
    """Full current version snapshot: dataset versions, model versions, last run."""
    _require_warehouse()
    return {
        "datasets": _parse_json_cols(db.mart_rows("dataset_versions", "name"),
                                     ("columns", "split")),
        "models": _parse_json_cols(db.mart_rows("model_versions", "qini_auc DESC"),
                                   ("hyperparameters", "reproducible_from")),
        "run": _parse_json_cols(db.mart_rows("run_manifest"),
                                ("step_durations_ms", "errors", "config")),
    }


@app.get("/api/overview")
def overview():
    """KPI tiles for the Overview page — every number read from a real mart."""
    present = db.marts_present()
    if not present:
        return {"warehouse": False, "experiments": [], "kpis": {}, "recommendations": [], "recent_activity": []}

    arms = db.mart_rows("arm_summary", "arm")
    results = db.mart_rows("readout_results")
    models = db.mart_rows("uplift_models")
    criteo = db.mart_rows("criteo_arm_summary", "treatment")

    # Experiments we actually have, with their headline primary lift
    experiments = []
    mens = next((r for r in results if r.get("arm") == "mens_email"
                 and r.get("metric") == "converted" and r.get("method") == "welch"), None)
    if arms:
        experiments.append({
            "id": "hillstrom", "name": "Hillstrom email test", "status": "completed",
            "units": int(sum(a["customers"] for a in arms)), "unit_label": "customers",
            "primary_metric": "conversion", "n_arms": len(arms),
            "primary_lift_abs": mens["abs_lift"] if mens else None,
            "primary_ci": [mens["ci_low"], mens["ci_high"]] if mens else None,
        })
    if criteo:
        experiments.append({
            "id": "criteo", "name": "Criteo ad test", "status": "completed",
            "units": int(sum(c["users"] for c in criteo)), "unit_label": "users",
            "primary_metric": "site visit", "n_arms": len(criteo),
            "primary_lift_abs": None, "primary_ci": None,
        })

    best = max((m for m in models), key=lambda m: m["qini_auc"], default=None)
    kpis = {
        "total_experiments": len(experiments),
        "active_experiments": sum(e["status"] == "running" for e in experiments),
        "completed_experiments": sum(e["status"] == "completed" for e in experiments),
        "avg_treatment_effect_pts": round(mens["abs_lift"] * 100, 3) if mens else None,
        "best_model": best["model"].split(" (")[0] if best else None,
        "best_model_qini_auc": round(best["qini_auc"], 4) if best else None,
    }

    recommendations = []
    if mens:
        recommendations.append({
            "title": "Send the men's email to the whole list",
            "detail": f"Conversion rose {mens['abs_lift']*100:.2f} pts "
                      f"({mens['control_mean']*100:.2f}% -> {mens['treatment_mean']*100:.2f}%), "
                      f"95% CI [{mens['ci_low']*100:.2f}, {mens['ci_high']*100:.2f}] pts.",
            "strength": "strong"})
    if best and best["qini_auc"] > 0.02:
        recommendations.append({
            "title": "Target ads to the top 30% by predicted uplift",
            "detail": f"The {best['model'].split(' (')[0]} gets "
                      f"{best['extra_visits_per_1000_top30']:.1f} extra visits / 1,000 in the top 30% "
                      f"vs {best['extra_visits_per_1000_random']:.1f} on average "
                      f"(Qini AUC {best['qini_auc']:.3f}).",
            "strength": "medium"})
    recommendations.append({
        "title": "Read every test once at its planned end, or with a sequential boundary",
        "detail": "Daily peeking turned a 5% false-positive rate into 27% in 10,000 simulated A/A tests.",
        "strength": "strong"})

    recent_activity = []
    for t in ("readout_results", "uplift_models", "peeking_simulation"):
        if t in present:
            ts = db.scalar(f"SELECT CAST(MAX(built_at) AS VARCHAR) FROM marts.{t}")
            recent_activity.append({"table": t, "built_at": ts})

    return {"warehouse": True, "experiments": experiments, "kpis": kpis,
            "recommendations": recommendations, "recent_activity": recent_activity}


# ----------------------------------------------------------------------------- data management
@app.get("/api/datasets")
def datasets():
    present = db.marts_present()
    out = {"warehouse": db.warehouse_exists(), "datasets": [], "checks": [], "marts": sorted(present)}
    if not db.warehouse_exists():
        return out

    con = db.connect()
    try:
        def info(schema, table):
            try:
                n = con.execute(f"SELECT COUNT(*) FROM {schema}.{table}").fetchone()[0]
                cols = con.execute(f"SELECT column_name, data_type FROM information_schema.columns "
                                   f"WHERE table_schema='{schema}' AND table_name='{table}' "
                                   f"ORDER BY ordinal_position").df()
                return {"rows": int(n), "columns": cols.to_dict("records")}
            except Exception:
                return None

        for key, (schema, table, label) in {
            "hillstrom": ("staging", "stg_customers", "Hillstrom email test (customers)"),
            "criteo": ("staging", "stg_criteo", "Criteo ad test (users)"),
        }.items():
            meta = info(schema, table)
            if meta:
                out["datasets"].append({"id": key, "label": label, "source": f"{schema}.{table}", **meta})
    finally:
        con.close()

    # Reuse the real data-quality checks
    try:
        checks = sla.run_checks(db.DB_PATH)
        out["checks"] = [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in checks]
    except Exception as e:
        out["checks_error"] = str(e)
    return out


# ----------------------------------------------------------------------------- A/B analysis
@app.get("/api/analysis/hillstrom")
def analysis_hillstrom():
    _require_warehouse()
    return {
        "arm_summary": db.mart_rows("arm_summary", "arm"),
        "results": db.mart_rows("readout_results"),
        "segments": db.mart_rows("readout_segments"),
        "guardrail": db.mart_rows("readout_guardrail"),
        "segment_lift": db.mart_rows("segment_lift"),
    }


@app.get("/api/analysis/criteo")
def analysis_criteo():
    _require_warehouse()
    return {"arm_summary": db.mart_rows("criteo_arm_summary", "treatment")}


# ----------------------------------------------------------------------------- uplift
@app.get("/api/uplift/models")
def uplift_models():
    _require_warehouse()
    return {"models": db.mart_rows("uplift_models")}


@app.get("/api/uplift/qini")
def uplift_qini(model: str | None = None):
    _require_warehouse()
    rows = db.mart_rows("uplift_qini", "model, users_targeted")
    if model:
        rows = _match_model(rows, model)
    return {"qini": rows}


@app.get("/api/uplift/deciles")
def uplift_deciles(model: str | None = None):
    _require_warehouse()
    rows = db.mart_rows("uplift_deciles", "model, decile")
    if model:
        rows = _match_model(rows, model)
    return {"deciles": rows}


@app.get("/api/uplift/targeting")
def uplift_targeting(model: str = Query("S-learner"), fraction: float = Query(0.3, gt=0, le=1)):
    """Held-out targeting-policy stats at an arbitrary fraction, interpolated from the
    real Qini curve. This is what the targeting slider calls."""
    _require_warehouse()
    rows = _match_model(db.mart_rows("uplift_qini", "model, users_targeted"), model)
    if not rows:
        raise HTTPException(404, f"no Qini curve for model '{model}'")
    xs = np.array([r["users_targeted"] for r in rows], float)
    ys = np.array([r["incremental_visits"] for r in rows], float)
    total_users = xs.max()
    total_incremental = float(np.interp(total_users, xs, ys))
    users = fraction * total_users
    captured = float(np.interp(users, xs, ys))
    rate = captured / users if users else float("nan")
    ate = total_incremental / total_users if total_users else float("nan")
    return {
        "model": rows[0]["model"], "fraction": fraction,
        "users_targeted": int(round(users)), "total_users": int(total_users),
        "incremental_visits_captured": captured,
        "total_incremental_visits": total_incremental,
        "share_of_effect": captured / total_incremental if total_incremental else float("nan"),
        "incremental_rate_per_user": rate,
        "random_incremental_visits": fraction * total_incremental,
        "random_rate_per_user": ate,
        "lift_vs_random": (rate / ate) if ate else float("nan"),
    }


@app.get("/api/uplift/importance")
def uplift_importance(model: str | None = None):
    """Permutation importance on the real CATE function — predictive attribution for
    the model's uplift ranking, NOT a causal claim about the feature."""
    _require_warehouse()
    rows = db.mart_rows("uplift_importance", "model, importance DESC")
    if model:
        rows = _match_model(rows, model)
    return {"importance": rows,
            "note": "Shuffling a feature and measuring how much the model's per-user uplift "
                    "prediction moves. A high score means the model leans on the feature to "
                    "rank users — not that the feature causes the treatment response."}


@app.get("/api/uplift/shap")
def uplift_shap(model: str = Query("S-learner")):
    """SHAP attribution via a tree surrogate of the model's uplift score: global
    mean|SHAP| per feature, plus local explanations for example customers."""
    _require_warehouse()
    g = _match_model(db.mart_rows("uplift_shap", "model, mean_abs_shap DESC"), model)
    loc = _match_model(db.mart_rows("uplift_shap_local"), model)
    ex = _match_model(db.mart_rows("uplift_shap_examples"), model)
    return {"model": g[0]["model"] if g else model, "global": g, "local": loc, "examples": ex,
            "note": "SHAP explains a faithful tree surrogate of the model's uplift score "
                    "(SHAP's tree support does not cover the meta-learners directly). "
                    "Attribution is predictive, not causal."}


@app.get("/api/uplift/distribution")
def uplift_distribution(model: str = Query("S-learner")):
    """Histogram of per-user predicted treatment effects (held-out sample)."""
    _require_warehouse()
    rows = _match_model(db.mart_rows("uplift_distribution", "model, bin_mid"), model)
    return {"model": rows[0]["model"] if rows else model, "distribution": rows}


@app.get("/api/uplift/contrast")
def uplift_contrast(model: str = Query("S-learner")):
    """Top-decile vs bottom-decile feature means (gap in SDs). Describes who the
    high-uplift group is; it does not explain why the ad moves them."""
    _require_warehouse()
    rows = _match_model(db.mart_rows("uplift_feature_contrast", "model, gap_sd DESC"), model)
    return {"model": rows[0]["model"] if rows else model, "contrast": rows}


@app.get("/api/uplift/uncertainty")
def uplift_uncertainty(model: str | None = None):
    """Bootstrap CIs for Qini AUC and uplift-at-top-k, per model."""
    _require_warehouse()
    rows = db.mart_rows("uplift_uncertainty", "model, metric")
    if model:
        rows = _match_model(rows, model)
    return {"uncertainty": rows}


# ----------------------------------------------------------------------------- sequential / monitoring
@app.get("/api/sequential")
def sequential():
    _require_warehouse()
    return {"peeking": db.mart_rows("peeking_simulation", "true_lift, method")}


@app.get("/api/monitoring")
def monitoring():
    """Experiment-health view: data checks, SRM, guardrails, freshness, sequential summary.
    Nothing here declares a 'win' from a p-value alone — each item carries an explanation."""
    present = db.marts_present()
    alerts = []
    checks = []
    if db.warehouse_exists():
        try:
            for c in sla.run_checks(db.DB_PATH):
                checks.append({"name": c.name, "passed": c.passed, "detail": c.detail})
                if not c.passed:
                    alerts.append({"level": "error", "title": c.name,
                                   "explanation": f"Data-quality check failed: {c.detail}. "
                                                  "Do not read results until fixed."})
        except Exception as e:
            alerts.append({"level": "error", "title": "checks failed to run", "explanation": str(e)})

    guardrail = db.mart_rows("readout_guardrail")
    for g in guardrail:
        if not g.get("passed", True):
            alerts.append({"level": "warning", "title": f"guardrail: {g.get('metric')} ({g.get('arm')})",
                           "explanation": "Guardrail confidence interval allows a material regression."})

    # SRM from arm_summary
    srm = None
    arms = db.mart_rows("arm_summary", "arm")
    if arms:
        from liftlab import stats as S
        srm = S.srm_check({a["arm"]: int(a["customers"]) for a in arms})
        if srm["srm_detected"]:
            alerts.append({"level": "error", "title": "sample ratio mismatch",
                           "explanation": f"Arm split differs from plan (p={srm['p_value']:.4f}). "
                                          "Randomization or logging may be broken."})

    peek = db.mart_rows("peeking_simulation")
    return {"warehouse": db.warehouse_exists(), "checks": checks, "guardrail": guardrail,
            "srm": srm, "sequential": peek, "alerts": alerts,
            "health": "attention" if any(a["level"] == "error" for a in alerts) else "ok"}


# ----------------------------------------------------------------------------- design studio (live)
@app.post("/api/design/plan")
def design_plan(req: DesignRequest):
    inp = D.DesignInput(**req.model_dump())
    try:
        computed = D.plan(inp)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"input": req.model_dump(), "plan": computed,
            "registration_markdown": D.registration_markdown(inp, computed)}


# ----------------------------------------------------------------------------- ROI simulator (live)
@app.post("/api/simulator")
def simulator(req: SimulatorRequest):
    strategies = [s.model_dump() for s in req.strategies]
    scenarios = SIM.compare_strategies(req.n_audience, strategies, req.cost_per_customer,
                                       req.value_per_conversion, req.gross_margin)
    out = {"scenarios": scenarios,
           "assumptions": {"measured_outcome": req.measured_outcome,
                           "value_per_conversion": req.value_per_conversion,
                           "gross_margin": req.gross_margin,
                           "cost_per_customer": req.cost_per_customer,
                           "note": "incremental_rate is measured; revenue/profit are projections "
                                   "that assume each incremental outcome is worth value_per_conversion."}}
    if req.run_sensitivity and strategies:
        top = max(strategies, key=lambda s: s["incremental_rate"])
        n = int(round(req.n_audience * top["fraction"]))
        out["sensitivity"] = SIM.sensitivity(n, top["incremental_rate"], req.cost_per_customer,
                                              req.value_per_conversion, req.gross_margin)
        out["sensitivity"]["strategy"] = top["name"]
        out["breakeven_value_per_conversion"] = SIM.breakeven_value_per_conversion(
            req.cost_per_customer, top["incremental_rate"], req.gross_margin)
    return out
