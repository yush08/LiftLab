"use client";
import { useEffect, useState } from "react";

export interface Tokens {
  s1: string; s2: string; s3: string; s4: string; s5: string;
  ink: string; ink2: string; hair: string; baseline: string; surface: string;
  good: string; warning: string; critical: string; up: string;
  seq100: string; seq300: string; seq450: string; seq600: string;
}

function read(): Tokens {
  if (typeof window === "undefined") {
    // SSR fallback (light)
    return { s1: "#257de0", s2: "#f47230", s3: "#00b894", s4: "#f2a600", s5: "#ee7fac",
      ink: "#191919", ink2: "#666666", hair: "#e7e7e7", baseline: "#c2c2c2", surface: "#ffffff",
      good: "#0aac23", warning: "#fbb315", critical: "#dc3c3d", up: "#006c10",
      seq100: "#cce3fd", seq300: "#6aabf1", seq450: "#257de0", seq600: "#1757ac" };
  }
  const cs = getComputedStyle(document.documentElement);
  const g = (n: string) => cs.getPropertyValue(n).trim();
  return {
    s1: g("--series-1"), s2: g("--series-2"), s3: g("--series-3"), s4: g("--series-4"), s5: g("--series-5"),
    ink: g("--text-primary"), ink2: g("--text-secondary"), hair: g("--hair"), baseline: g("--baseline"),
    surface: g("--surface-1"), good: g("--status-good"), warning: g("--status-warning"),
    critical: g("--status-critical"), up: g("--delta-up"),
    seq100: g("--seq-100"), seq300: g("--seq-300"), seq450: g("--seq-450"), seq600: g("--seq-600"),
  };
}

/** Resolve design tokens to concrete hex, re-reading when the theme changes. */
export function useTokens(): Tokens {
  const [tokens, setTokens] = useState<Tokens>(read);
  useEffect(() => {
    const update = () => setTokens(read());
    update();
    const obs = new MutationObserver(update);
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", update);
    return () => { obs.disconnect(); mq.removeEventListener("change", update); };
  }, []);
  return tokens;
}
