"use client";
import React from "react";

/** Diverging heatmap for ROI sensitivity: red (loss) → neutral → blue (gain),
    neutral gray at ROI = 0. Rows = incremental-rate multipliers (top high),
    cols = transaction-value multipliers. */
export function SensitivityHeatmap({ rateMultipliers, valueMultipliers, grid }:
  { rateMultipliers: number[]; valueMultipliers: number[]; grid: (number | null)[][] }) {
  const vals = grid.flat().filter((v): v is number => v != null);
  const absMax = Math.max(0.0001, ...vals.map((v) => Math.abs(v)));

  const color = (v: number | null) => {
    if (v == null) return "var(--surface-2)";
    const m = Math.min(1, Math.abs(v) / absMax);
    // mix toward blue for gains, red for losses, from a neutral gray midpoint
    const target = v >= 0 ? "var(--series-1)" : "var(--status-critical)";
    return `color-mix(in srgb, ${target} ${Math.round(m * 78)}%, var(--surface-2))`;
  };
  const textColor = (v: number | null) =>
    v == null ? "var(--text-secondary)" : Math.abs(v) / absMax > 0.55 ? "#ffffff" : "var(--text-primary)";

  const rows = [...grid].reverse();
  const rowLabels = [...rateMultipliers].reverse();

  return (
    <div className="overflow-x-auto">
      <table className="border-separate border-spacing-[2px] text-[12px]">
        <thead>
          <tr>
            <th className="px-2 py-1 text-right font-medium text-secondary">rate ↓ / value →</th>
            {valueMultipliers.map((v, i) => (
              <th key={i} className="px-2 py-1 text-center font-medium text-secondary tnum">{v.toFixed(2)}×</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, ri) => (
            <tr key={ri}>
              <td className="px-2 py-1 text-right font-medium text-secondary tnum">{rowLabels[ri].toFixed(2)}×</td>
              {row.map((v, ci) => (
                <td key={ci} className="h-10 w-16 rounded-md text-center tnum font-medium"
                  style={{ background: color(v), color: textColor(v) }}
                  title={v == null ? "n/a" : `ROI ${(v * 100).toFixed(0)}%`}>
                  {v == null ? "—" : `${(v * 100).toFixed(0)}%`}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[11.5px] text-secondary">
        Each cell is campaign ROI if the incremental rate and transaction value differ from plan by the row/column multiplier. Blue = profit, red = loss.
      </p>
    </div>
  );
}
