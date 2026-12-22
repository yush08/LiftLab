import React from "react";

export function PageHeader({ title, lead, children }: { title: string; lead?: string; children?: React.ReactNode }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-[22px] font-semibold tracking-tight text-primary">{title}</h1>
        {lead && <p className="mt-1.5 text-[14px] leading-relaxed text-secondary">{lead}</p>}
      </div>
      {children}
    </div>
  );
}

export function Card({ title, sub, right, className = "", children }:
  { title?: string; sub?: string; right?: React.ReactNode; className?: string; children: React.ReactNode }) {
  return (
    <section className={`rounded-card border border-hair bg-surface shadow-card ${className}`}>
      {(title || right) && (
        <div className="flex items-start justify-between gap-4 border-b border-hair px-5 py-4">
          <div>
            {title && <h2 className="text-[14px] font-semibold text-primary">{title}</h2>}
            {sub && <p className="mt-0.5 text-[12.5px] text-secondary">{sub}</p>}
          </div>
          {right}
        </div>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function KpiCard({ label, value, sub, accent }:
  { label: string; value: React.ReactNode; sub?: React.ReactNode; accent?: boolean }) {
  return (
    <div className="rounded-card border border-hair bg-surface p-4 shadow-card">
      <div className="text-[12px] font-medium uppercase tracking-wide text-secondary">{label}</div>
      <div className={`mt-2 text-[26px] font-semibold tnum leading-none ${accent ? "text-accent" : "text-primary"}`}>{value}</div>
      {sub && <div className="mt-1.5 text-[12.5px] text-secondary">{sub}</div>}
    </div>
  );
}

export function Badge({ tone = "neutral", children }:
  { tone?: "neutral" | "good" | "warning" | "critical" | "accent"; children: React.ReactNode }) {
  const tones: Record<string, string> = {
    neutral: "bg-surface-2 text-secondary",
    good: "bg-[color-mix(in_srgb,var(--status-good)_16%,transparent)] text-good-ink",
    warning: "bg-[color-mix(in_srgb,var(--status-warning)_22%,transparent)] text-primary",
    critical: "bg-[color-mix(in_srgb,var(--status-critical)_16%,transparent)] text-critical",
    accent: "bg-[color-mix(in_srgb,var(--series-1)_14%,transparent)] text-accent",
  };
  return <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11.5px] font-medium ${tones[tone]}`}>{children}</span>;
}

export function StatusDot({ passed }: { passed: boolean }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`h-2 w-2 rounded-full ${passed ? "bg-good" : "bg-critical"}`} />
      <span className={passed ? "text-good-ink" : "text-critical"}>{passed ? "pass" : "FAIL"}</span>
    </span>
  );
}

/* ---- table ---- */
export function Table({ head, children }: { head: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="-mx-5 overflow-x-auto">
      <table className="w-full min-w-[520px] border-collapse text-[13px]">
        <thead>
          <tr className="border-b border-hair text-left text-[11.5px] uppercase tracking-wide text-secondary">{head}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export const Th = ({ children, right }: { children?: React.ReactNode; right?: boolean }) =>
  <th className={`px-5 py-2.5 font-medium ${right ? "text-right" : ""}`}>{children}</th>;
export const Td = ({ children, right, strong }: { children?: React.ReactNode; right?: boolean; strong?: boolean }) =>
  <td className={`px-5 py-2.5 tnum ${right ? "text-right" : ""} ${strong ? "font-medium text-primary" : "text-secondary"}`}>{children}</td>;
export const Tr = ({ children }: { children: React.ReactNode }) =>
  <tr className="border-b border-hair last:border-0 hover:bg-surface-2/60">{children}</tr>;

/* ---- async states ---- */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 rounded-card border border-hair bg-surface p-8 text-[13px] text-secondary">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-hair border-t-accent" />
      {label}
    </div>
  );
}

export function ErrorState({ title = "Something went wrong", detail }: { title?: string; detail?: string }) {
  return (
    <div className="rounded-card border border-hair bg-surface p-8">
      <div className="flex items-center gap-2 text-[14px] font-semibold text-critical">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="12" r="9" /><line x1="12" y1="8" x2="12" y2="13" /><circle cx="12" cy="16.5" r="0.6" fill="currentColor" /></svg>
        {title}
      </div>
      {detail && <p className="mt-2 max-w-lg text-[13px] leading-relaxed text-secondary">{detail}</p>}
    </div>
  );
}

export function WarehouseMissing() {
  return (
    <ErrorState title="Warehouse not built yet"
      detail="The DuckDB warehouse is empty or missing. Run `python scripts/run_pipeline.py` (or `make fast` to skip the 14M-row Criteo step), then reload this page." />
  );
}

export function EmptyState({ title, detail }: { title: string; detail?: string }) {
  return (
    <div className="rounded-card border border-dashed border-hair bg-surface p-8 text-center">
      <div className="text-[14px] font-medium text-primary">{title}</div>
      {detail && <p className="mx-auto mt-1.5 max-w-sm text-[13px] text-secondary">{detail}</p>}
    </div>
  );
}
