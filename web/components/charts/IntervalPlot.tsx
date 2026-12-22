"use client";
import React from "react";

export interface Interval {
  label: string;
  value: number;
  lo: number;
  hi: number;
  color?: string;      // CSS var, e.g. "var(--series-1)"
  display: string;     // preformatted value label
}

/** Forest plot: dot + 95% CI line per row, direct-labeled, with a zero reference.
    Pure HTML/CSS so it inherits theme tokens and needs no color resolution. */
export function IntervalPlot({ items, unit }: { items: Interval[]; unit?: string }) {
  if (!items.length) return null;
  const los = items.map((i) => i.lo), his = items.map((i) => i.hi);
  let dmin = Math.min(0, ...los), dmax = Math.max(0, ...his);
  const pad = (dmax - dmin) * 0.12 || 1;
  dmin -= pad; dmax += pad;
  const pos = (v: number) => ((v - dmin) / (dmax - dmin)) * 100;

  return (
    <div className="space-y-3.5">
      {items.map((it, i) => (
        <div key={i} className="grid grid-cols-[130px_1fr] items-center gap-3">
          <div className="truncate text-[13px] text-secondary">{it.label}</div>
          <div className="relative h-6">
            {/* zero line */}
            <div className="absolute inset-y-0 w-px bg-baseline" style={{ left: `${pos(0)}%` }} />
            {/* CI bar */}
            <div className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full"
              style={{ left: `${pos(it.lo)}%`, width: `${pos(it.hi) - pos(it.lo)}%`, background: it.color ?? "var(--series-1)" }} />
            {/* point */}
            <div className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface"
              style={{ left: `${pos(it.value)}%`, background: it.color ?? "var(--series-1)" }} />
            {/* direct label */}
            <div className="absolute top-1/2 -translate-y-1/2 pl-2 text-[12px] font-medium text-primary tnum"
              style={{ left: `${pos(it.hi)}%` }}>{it.display}</div>
          </div>
        </div>
      ))}
      {unit && <div className="grid grid-cols-[130px_1fr] gap-3"><span /><div className="text-[11px] text-secondary">{unit}</div></div>}
    </div>
  );
}
