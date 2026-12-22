"use client";
import React from "react";

export function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <div className="mb-1 flex items-baseline justify-between">
        <span className="text-[12.5px] font-medium text-primary">{label}</span>
        {hint && <span className="text-[11px] text-secondary">{hint}</span>}
      </div>
      {children}
    </label>
  );
}

const base = "w-full rounded-lg border border-hair bg-surface px-3 py-2 text-[13px] text-primary outline-none focus:border-accent";

export function NumberInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input type="number" {...props} className={`${base} tnum ${props.className ?? ""}`} />;
}
export function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input type="text" {...props} className={`${base} ${props.className ?? ""}`} />;
}
export function Select({ children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return <select {...props} className={`${base} appearance-none ${props.className ?? ""}`}>{children}</select>;
}

export function Range({ label, value, min, max, step, onChange, display }:
  { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; display: string }) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between">
        <span className="text-[12.5px] font-medium text-primary">{label}</span>
        <span className="text-[13px] font-semibold text-accent tnum">{display}</span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-surface-2 accent-[var(--series-1)]" />
    </div>
  );
}

export function Button({ children, variant = "primary", ...props }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  const styles = variant === "primary"
    ? "bg-accent text-white hover:brightness-110"
    : "border border-hair text-secondary hover:text-primary hover:bg-surface-2";
  return (
    <button {...props} className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3.5 py-2 text-[13px] font-medium transition ${styles} ${props.className ?? ""}`}>
      {children}
    </button>
  );
}
