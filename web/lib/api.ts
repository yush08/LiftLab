/* Typed client for the LiftLab FastAPI backend.
   Base URL from NEXT_PUBLIC_API_URL (default http://localhost:8000). */

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, `Cannot reach the API at ${API_BASE}. Is the backend running?`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch { /* keep statusText */ }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const post = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "POST", body: JSON.stringify(body) });

/* ---- response types (mirror api/ schemas) ---- */
export interface Kpis {
  total_experiments: number;
  active_experiments: number;
  completed_experiments: number;
  avg_treatment_effect_pts: number | null;
  best_model: string | null;
  best_model_qini_auc: number | null;
}
export interface Experiment {
  id: string; name: string; status: string; units: number; unit_label: string;
  primary_metric: string; n_arms: number;
  primary_lift_abs: number | null; primary_ci: [number, number] | null;
}
export interface Recommendation { title: string; detail: string; strength: string; }
export interface Overview {
  warehouse: boolean; experiments: Experiment[]; kpis: Kpis;
  recommendations: Recommendation[]; recent_activity: { table: string; built_at: string }[];
}

export interface ResultRow {
  metric: string; arm: string; control_mean: number; treatment_mean: number;
  abs_lift: number; rel_lift: number; ci_low: number; ci_high: number;
  p_value: number; method: string; n_control: number; n_treatment: number; p_holm?: number;
}
export interface SegmentRow {
  arm: string; history_segment: string; metric: string; lift: number;
  ci_low: number; ci_high: number; p_value: number; p_holm: number;
}
export interface GuardrailRow {
  arm: string; metric: string; control: number; treatment: number; diff: number;
  ci_low: number; ci_high: number; p_value: number; passed: boolean;
}
export interface ArmRow {
  arm: string; customers: number; visit_rate: number; conversion_rate: number;
  spend_per_customer: number; total_spend: number; spend_per_buyer: number;
}
export interface Analysis {
  arm_summary: ArmRow[]; results: ResultRow[]; segments: SegmentRow[];
  guardrail: GuardrailRow[]; segment_lift: unknown[];
}

export interface ModelRow {
  model: string; qini_auc: number; auuc: number; qini_auc_train: number | null;
  qini_ci_low: number; qini_ci_high: number; uplift_top30: number; uplift_all: number;
  extra_visits_per_1000_top30: number; extra_visits_per_1000_random: number;
  n_test: number; n_test_treated: number; n_test_control: number;
}
export interface QiniPoint { model: string; users_targeted: number; incremental_visits: number; }
export interface DecileRow {
  model: string; decile: number; users: number; users_treated: number; users_control: number;
  observed_uplift: number; predicted_uplift: number; ci_low: number; ci_high: number; reliable: boolean;
}
export interface ImportanceRow {
  model: string; feature: string; importance: number; importance_sd: number; importance_share: number;
}
export interface ShapGlobalRow { model: string; feature: string; mean_abs_shap: number; }
export interface ShapLocalRow { model: string; example: string; feature: string; feature_value: number; shap_value: number; }
export interface ShapExampleRow { model: string; example: string; base_value: number; predicted_uplift: number; }
export interface ShapView {
  model: string; global: ShapGlobalRow[]; local: ShapLocalRow[]; examples: ShapExampleRow[]; note: string;
}
export interface DistRow { model: string; bin_lo: number; bin_hi: number; bin_mid: number; count: number; }
export interface ContrastRow { model: string; feature: string; top_mean: number; bottom_mean: number; gap_sd: number; }
export interface UncertaintyRow { model: string; metric: string; estimate: number; ci_low: number; ci_high: number; n_boot: number; }
export interface Targeting {
  model: string; fraction: number; users_targeted: number; total_users: number;
  incremental_visits_captured: number; total_incremental_visits: number;
  share_of_effect: number; incremental_rate_per_user: number;
  random_incremental_visits: number; random_rate_per_user: number; lift_vs_random: number;
}

export interface Check { name: string; passed: boolean; detail: string; }
export interface Alert { level: string; title: string; explanation: string; }
export interface Monitoring {
  warehouse: boolean; checks: Check[]; guardrail: GuardrailRow[];
  srm: { chi2: number; p_value: number; srm_detected: boolean } | null;
  sequential: PeekRow[]; alerts: Alert[]; health: string;
}
export interface PeekRow { method: string; true_lift: number; reject_rate: number; avg_stop_day: number; }

export interface DatasetInfo {
  id: string; label: string; source: string; rows: number;
  columns: { column_name: string; data_type: string }[];
}
export interface Datasets { warehouse: boolean; datasets: DatasetInfo[]; checks: Check[]; marts: string[]; }

export interface PlanResult {
  input: Record<string, unknown>;
  plan: {
    n_per_arm_balanced: number; per_arm_counts: number[]; total_n: number;
    realized_mde_abs: number; allocation: number[]; duration_days: number | null;
    alpha: number; power: number;
  };
  registration_markdown: string;
}

export interface Scenario {
  strategy: string; fraction_targeted: number; customers_targeted: number;
  incremental_rate: number; incremental_conversions: number; incremental_revenue: number;
  spend: number; cost_per_incremental_conversion: number; incremental_gross_profit: number;
  roas: number; roi: number;
}
export interface SimResult {
  scenarios: Scenario[];
  assumptions: Record<string, unknown>;
  sensitivity?: { rate_multipliers: number[]; value_multipliers: number[]; roi_grid: (number | null)[][]; strategy: string };
  breakeven_value_per_conversion?: number;
}

/* ---- Phase 9: system health / provenance ---- */
export interface SysDataset {
  name: string; version: string; rows: number; source: string; location: string;
  checksum: string; checksum_kind: string; built_at: string; age_hours: number | null;
}
export interface SysModel {
  name: string; version: string; algorithm: string;
  qini_auc: number | null; auuc: number | null; n_test: number | null; built_at: string;
}
export interface SysRun {
  run_id: string; git_commit: string | null; liftlab_version: string;
  config_fingerprint: string; finished_at: string; age_hours: number | null;
  n_errors: number; step_durations_ms: Record<string, number>; config: Record<string, unknown>;
}
export interface SystemHealth {
  api: { status: string; version: string; uptime_s: number };
  database: { available: boolean; path: string; size_mb?: number; marts?: number };
  datasets: SysDataset[];
  models: SysModel[];
  last_run: SysRun | null;
  validation: { checks: Check[]; passed: number; total: number; error?: string };
  recent_errors: { stage?: string; check?: string; detail?: string }[];
  health: "ok" | "attention" | "down" | "unknown";
}
