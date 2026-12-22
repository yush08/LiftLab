export const pct = (v: number | null | undefined, d = 2) =>
  v == null || Number.isNaN(v) ? "—" : `${(v * 100).toFixed(d)}%`;

export const pts = (v: number | null | undefined, d = 2) =>
  v == null || Number.isNaN(v) ? "—" : `${v >= 0 ? "+" : ""}${(v * 100).toFixed(d)} pts`;

export const num = (v: number | null | undefined, d = 0) =>
  v == null || Number.isNaN(v) ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });

export const money = (v: number | null | undefined, d = 2) =>
  v == null || Number.isNaN(v) ? "—" : `$${v.toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d })}`;

export const x = (v: number | null | undefined, d = 2) =>
  v == null || Number.isNaN(v) ? "—" : `${v.toFixed(d)}×`;

export const signed = (v: number | null | undefined, d = 2) =>
  v == null || Number.isNaN(v) ? "—" : `${v >= 0 ? "+" : ""}${v.toFixed(d)}`;

export const pval = (v: number | null | undefined) => {
  if (v == null || Number.isNaN(v)) return "—";
  if (v < 0.0001) return v.toExponential(1);
  return v.toFixed(4);
};
