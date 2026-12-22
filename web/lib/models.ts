/* Canonical uplift-model short names + color-slot assignment, shared by the
   Uplift page and its charts so labels and colors stay consistent. The backend
   stores long names ("S-learner · treatment as a feature"); we match on the
   leading token. */

export const MODELS = ["S-learner", "T-learner", "X-learner", "Treatment-only", "Random"] as const;
export type ModelName = (typeof MODELS)[number];

/** CATE learners we compute SHAP / importance for (baselines excluded). */
export const CATE_LEARNERS: ModelName[] = ["S-learner", "T-learner", "X-learner"];

export function shortModel(m: string): ModelName {
  if (m.startsWith("S-")) return "S-learner";
  if (m.startsWith("T-l")) return "T-learner";
  if (m.startsWith("X-")) return "X-learner";
  if (m.startsWith("Treatment")) return "Treatment-only";
  return "Random";
}

/** useTokens() key for each model's series color. */
export const MODEL_SLOT: Record<ModelName, "s1" | "s2" | "s3" | "s4" | "baseline"> = {
  "S-learner": "s1", "T-learner": "s2", "X-learner": "s3",
  "Treatment-only": "s4", "Random": "baseline",
};

export const MODEL_BLURB: Record<ModelName, string> = {
  "S-learner": "One model, treatment as a feature.",
  "T-learner": "A separate outcome model per arm.",
  "X-learner": "Cross-fitted effects; robust to unbalanced arms.",
  "Treatment-only": "Response model on treated users — a baseline that ranks likely visitors, not movable ones.",
  "Random": "Targeting at random — the floor.",
};
