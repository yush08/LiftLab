import type { Config } from "tailwindcss";

/* Colors are CSS variables (see app/globals.css) so light/dark swap in one place.
   Components reference semantic roles, never raw hex. */
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        page: "var(--page)",
        surface: "var(--surface-1)",
        "surface-2": "var(--surface-2)",
        primary: "var(--text-primary)",
        secondary: "var(--text-secondary)",
        hair: "var(--hair)",
        baseline: "var(--baseline)",
        accent: "var(--series-1)",
        "accent-2": "var(--series-2)",
        "accent-3": "var(--series-3)",
        good: "var(--status-good)",
        warning: "var(--status-warning)",
        serious: "var(--status-serious)",
        critical: "var(--status-critical)",
        "good-ink": "var(--delta-up)",
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', '"Segoe UI"', 'sans-serif'],
      },
      borderRadius: { card: "12px" },
      boxShadow: {
        card: "0 1px 2px rgba(11,11,11,0.04), 0 1px 3px rgba(11,11,11,0.06)",
      },
    },
  },
  plugins: [],
};
export default config;
