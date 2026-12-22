"use client";
import React from "react";
import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, ErrorBar, Line, LineChart,
  ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useTokens } from "./useTokens";
import { num } from "@/lib/format";
import { MODELS, MODEL_SLOT, shortModel, type ModelName } from "@/lib/models";
import type {
  QiniPoint, DecileRow, PeekRow, Scenario, ImportanceRow, ShapGlobalRow, ShapLocalRow, DistRow,
} from "@/lib/api";

function TipBox({ title, rows }: { title?: string; rows: { label: string; value: string; color?: string }[] }) {
  return (
    <div className="rounded-lg border border-hair bg-surface px-3 py-2 text-[12px] shadow-card">
      {title && <div className="mb-1 font-medium text-primary">{title}</div>}
      {rows.map((r, i) => (
        <div key={i} className="flex items-center justify-between gap-4 tnum">
          <span className="flex items-center gap-1.5 text-secondary">
            {r.color && <span className="h-2 w-2 rounded-full" style={{ background: r.color }} />}{r.label}
          </span>
          <span className="font-medium text-primary">{r.value}</span>
        </div>
      ))}
    </div>
  );
}

const axis = (t: ReturnType<typeof useTokens>) => ({
  stroke: t.baseline, tick: { fontSize: 11, fill: t.ink2 }, tickLine: false,
});

type Tk = ReturnType<typeof useTokens>;
const slotColor = (t: Tk, m: ModelName) => {
  const k = MODEL_SLOT[m];
  return k === "baseline" ? t.baseline : (t as unknown as Record<string, string>)[k];
};

/* ---------------- Qini curves (all models present) ---------------- */
export function QiniChart({ data }: { data: QiniPoint[] }) {
  const t = useTokens();
  const present = MODELS.filter((m) => data.some((d) => shortModel(d.model) === m));
  const byX = new Map<number, Record<string, number>>();
  for (const p of data) {
    const k = p.users_targeted / 1000;
    const row = byX.get(k) ?? { users: k };
    row[shortModel(p.model)] = p.incremental_visits;
    byX.set(k, row);
  }
  const rows = [...byX.values()].sort((a, b) => a.users - b.users);
  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
        <CartesianGrid vertical={false} stroke={t.hair} />
        <XAxis dataKey="users" type="number" {...axis(t)}
          label={{ value: "Users targeted, best first (thousands)", position: "bottom", offset: 6, fontSize: 11, fill: t.ink2 }} />
        <YAxis {...axis(t)} label={{ value: "Extra visits from the ad", angle: -90, position: "insideLeft", fontSize: 11, fill: t.ink2, dy: 60 }} />
        <Tooltip cursor={{ stroke: t.baseline, strokeDasharray: "3 3" }} content={({ active, payload, label }) =>
          active && payload?.length ? (
            <TipBox title={`${num(Number(label))}k users targeted`}
              rows={payload.map((p) => ({ label: p.name as string, value: num(p.value as number), color: p.stroke }))} />
          ) : null} />
        {present.map((m) => (
          <Line key={m} dataKey={m} name={m} stroke={slotColor(t, m)} strokeWidth={2}
            strokeDasharray={m === "Random" ? "5 4" : undefined} dot={false} connectNulls
            isAnimationActive={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

/* ---------------- Uplift by decile, with observed CI + predicted ---------------- */
export function DecileChart({ data }: { data: DecileRow[] }) {
  const t = useTokens();
  const m = data.length ? shortModel(data[0].model) : "S-learner";
  const ok = (v: number | null) => (v == null || Number.isNaN(v) ? null : v);
  const rows = data.map((d) => {
    const obs = ok(d.observed_uplift);
    const lo = ok(d.ci_low), hi = ok(d.ci_high);
    return {
      decile: d.decile,
      observed: obs == null ? null : obs * 100,
      predicted: ok(d.predicted_uplift) == null ? null : d.predicted_uplift * 100,
      err: (obs == null || lo == null || hi == null)
        ? ([0, 0] as [number, number])
        : ([(obs - lo) * 100, (hi - obs) * 100] as [number, number]),
      reliable: d.reliable,
    };
  });
  return (
    <ResponsiveContainer width="100%" height={300}>
      <ComposedChart data={rows} margin={{ top: 8, right: 12, bottom: 20, left: 8 }}>
        <CartesianGrid vertical={false} stroke={t.hair} />
        <XAxis dataKey="decile" {...axis(t)}
          label={{ value: "Decile of predicted uplift (1 = highest)", position: "bottom", offset: 6, fontSize: 11, fill: t.ink2 }} />
        <YAxis {...axis(t)} unit=" pt" />
        <ReferenceLine y={0} stroke={t.baseline} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-1) 10%, transparent)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? (
              <TipBox title={`Decile ${label}`} rows={[
                { label: "Observed visit lift", value: `${(payload[0].payload.observed as number).toFixed(2)} pts`, color: slotColor(t, m) },
                { label: "Predicted uplift", value: `${(payload[0].payload.predicted as number).toFixed(2)} pts`, color: t.ink2 },
                ...(payload[0].payload.reliable ? [] : [{ label: "⚠ thin support", value: "wide CI" }]),
              ]} />
            ) : null} />
        <Bar dataKey="observed" radius={[4, 4, 0, 0]} isAnimationActive={false}>
          {rows.map((r, i) => (
            <Cell key={i} fill={r.reliable ? slotColor(t, m) : t.hair}
              stroke={r.reliable ? undefined : t.baseline} />
          ))}
          <ErrorBar dataKey="err" width={4} strokeWidth={1.3} stroke={t.ink2} direction="y" />
        </Bar>
        <Line dataKey="predicted" name="predicted" stroke={t.ink2} strokeWidth={1.6}
          strokeDasharray="4 3" dot={{ r: 2, fill: t.ink2 }} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/* ---------------- Treatment-effect distribution (histogram) ---------------- */
export function DistributionChart({ data }: { data: DistRow[] }) {
  const t = useTokens();
  const rows = data.map((d) => ({ mid: d.bin_mid * 100, count: d.count }));
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 20, left: 8 }}>
        <CartesianGrid vertical={false} stroke={t.hair} />
        <XAxis dataKey="mid" type="number" {...axis(t)} domain={["dataMin", "dataMax"]}
          tickFormatter={(v) => (v as number).toFixed(1)}
          label={{ value: "Predicted uplift per user (pts)", position: "bottom", offset: 6, fontSize: 11, fill: t.ink2 }} />
        <YAxis {...axis(t)} label={{ value: "Users", angle: -90, position: "insideLeft", fontSize: 11, fill: t.ink2, dy: 20 }} />
        <ReferenceLine x={0} stroke={t.baseline} strokeDasharray="3 3"
          label={{ value: "no effect", fontSize: 10, fill: t.ink2, position: "top" }} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-1) 10%, transparent)" }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <TipBox title={`${(payload[0].payload.mid as number).toFixed(2)} pts`}
                rows={[{ label: "Users", value: num(payload[0].payload.count as number), color: t.s1 }]} />
            ) : null} />
        <Bar dataKey="count" isAnimationActive={false}>
          {rows.map((r, i) => <Cell key={i} fill={r.mid >= 0 ? t.s1 : t.baseline} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ---------------- Global permutation importance ---------------- */
const sum = (d: ImportanceRow[]) => d.reduce((a, b) => a + b.importance, 0);
export function ImportanceChart({ data }: { data: ImportanceRow[] }) {
  const t = useTokens();
  const rows = [...data].sort((a, b) => a.importance - b.importance)
    .map((d) => ({ feature: d.feature, share: d.importance_share * 100,
      err: [d.importance_sd / (sum(data) || 1) * 100, d.importance_sd / (sum(data) || 1) * 100] as [number, number] }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, rows.length * 24)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 36, bottom: 16, left: 8 }}>
        <CartesianGrid horizontal={false} stroke={t.hair} />
        <XAxis type="number" {...axis(t)} unit="%"
          label={{ value: "Share of the model's uplift ranking", position: "bottom", offset: 4, fontSize: 11, fill: t.ink2 }} />
        <YAxis type="category" dataKey="feature" width={44} {...axis(t)} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-1) 10%, transparent)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? <TipBox title={label as string}
              rows={[{ label: "Importance share", value: `${(payload[0].value as number).toFixed(1)}%`, color: t.s1 }]} /> : null} />
        <Bar dataKey="share" radius={[0, 4, 4, 0]} fill={t.s1} isAnimationActive={false} barSize={14}>
          <ErrorBar dataKey="err" width={3} strokeWidth={1} stroke={t.ink2} direction="x" />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ---------------- Global SHAP (mean |SHAP|) ---------------- */
export function ShapGlobalChart({ data }: { data: ShapGlobalRow[] }) {
  const t = useTokens();
  const rows = [...data].sort((a, b) => a.mean_abs_shap - b.mean_abs_shap)
    .map((d) => ({ feature: d.feature, v: d.mean_abs_shap * 100 }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, rows.length * 24)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 24, bottom: 16, left: 8 }}>
        <CartesianGrid horizontal={false} stroke={t.hair} />
        <XAxis type="number" {...axis(t)}
          label={{ value: "Mean |SHAP| on uplift (pts)", position: "bottom", offset: 4, fontSize: 11, fill: t.ink2 }} />
        <YAxis type="category" dataKey="feature" width={44} {...axis(t)} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-3) 12%, transparent)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? <TipBox title={label as string}
              rows={[{ label: "Mean |SHAP|", value: `${(payload[0].value as number).toFixed(3)} pts`, color: t.s3 }]} /> : null} />
        <Bar dataKey="v" radius={[0, 4, 4, 0]} fill={t.s3} isAnimationActive={false} barSize={14} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ---------------- Local SHAP for one example (diverging) ---------------- */
export function ShapLocalChart({ data }: { data: ShapLocalRow[] }) {
  const t = useTokens();
  const rows = [...data].sort((a, b) => Math.abs(a.shap_value) - Math.abs(b.shap_value))
    .map((d) => ({ feature: d.feature, v: d.shap_value * 100, fv: d.feature_value }));
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, rows.length * 24)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 24, bottom: 16, left: 8 }}>
        <CartesianGrid horizontal={false} stroke={t.hair} />
        <XAxis type="number" {...axis(t)}
          label={{ value: "SHAP contribution to this user's uplift (pts)", position: "bottom", offset: 4, fontSize: 11, fill: t.ink2 }} />
        <YAxis type="category" dataKey="feature" width={44} {...axis(t)} />
        <ReferenceLine x={0} stroke={t.baseline} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-1) 8%, transparent)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? <TipBox title={label as string} rows={[
              { label: "SHAP", value: `${(payload[0].payload.v as number) >= 0 ? "+" : ""}${(payload[0].payload.v as number).toFixed(3)} pts`,
                color: (payload[0].payload.v as number) >= 0 ? t.good : t.critical },
              { label: "feature value", value: num(payload[0].payload.fv as number) },
            ]} /> : null} />
        <Bar dataKey="v" radius={[2, 2, 2, 2]} isAnimationActive={false} barSize={14}>
          {rows.map((r, i) => <Cell key={i} fill={r.v >= 0 ? t.good : t.critical} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ---------------- Peeking / false-positive rate ---------------- */
export function PeekingChart({ data }: { data: PeekRow[] }) {
  const t = useTokens();
  const label = (m: string) => m.startsWith("Fixed") ? "Look once (day 28)" : m.startsWith("Naive") ? "Check daily, p<0.05" : "Sequential boundary";
  const rows = data.map((d) => ({ name: label(d.method), rate: d.reject_rate * 100 }));
  return (
    <ResponsiveContainer width="100%" height={210}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 40, bottom: 4, left: 8 }}>
        <CartesianGrid horizontal={false} stroke={t.hair} />
        <XAxis type="number" {...axis(t)} unit="%" />
        <YAxis type="category" dataKey="name" width={150} {...axis(t)} />
        <ReferenceLine x={5} stroke={t.ink2} strokeDasharray="3 3"
          label={{ value: "5% target", fontSize: 10, fill: t.ink2, position: "top" }} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-1) 10%, transparent)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? <TipBox title={label as string}
              rows={[{ label: "False-positive rate", value: `${(payload[0].value as number).toFixed(1)}%`, color: t.s1 }]} /> : null} />
        <Bar dataKey="rate" radius={[0, 4, 4, 0]} fill={t.s1} isAnimationActive={false} barSize={26} />
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ---------------- ROI by targeting strategy ---------------- */
export function RoiChart({ scenarios }: { scenarios: Scenario[] }) {
  const t = useTokens();
  const rows = scenarios.map((s) => ({ name: s.strategy, roi: s.roi * 100 }));
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={rows} margin={{ top: 8, right: 12, bottom: 24, left: 8 }}>
        <CartesianGrid vertical={false} stroke={t.hair} />
        <XAxis dataKey="name" {...axis(t)} interval={0} angle={-12} textAnchor="end" height={48} />
        <YAxis {...axis(t)} unit="%" />
        <ReferenceLine y={0} stroke={t.baseline} />
        <Tooltip cursor={{ fill: "color-mix(in srgb, var(--series-1) 10%, transparent)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? <TipBox title={label as string}
              rows={[{ label: "ROI", value: `${(payload[0].value as number).toFixed(1)}%`, color: (payload[0].value as number) >= 0 ? t.good : t.critical }]} /> : null} />
        <Bar dataKey="roi" radius={[4, 4, 0, 0]} isAnimationActive={false}>
          {rows.map((r, i) => <Cell key={i} fill={r.roi >= 0 ? t.s1 : t.critical} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
