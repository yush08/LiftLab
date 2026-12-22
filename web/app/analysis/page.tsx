"use client";
import { useState } from "react";
import { api, type Analysis } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { money, num, pct, pts, pval, signed } from "@/lib/format";
import { Card, ErrorState, KpiCard, Loading, PageHeader, Table, Th, Td, Tr, Badge, WarehouseMissing } from "@/components/ui";
import { IntervalPlot, type Interval } from "@/components/charts/IntervalPlot";

const METRIC_LABEL: Record<string, string> = { converted: "Conversion", visited: "Site visit", spend_2wk: "Spend / customer" };
const ARM_LABEL: Record<string, string> = { mens_email: "Men's email", womens_email: "Women's email", control: "No email" };
const ARM_COLOR: Record<string, string> = { mens_email: "var(--series-1)", womens_email: "var(--series-2)" };

export default function AnalysisPage() {
  const { data, loading, error } = useApi<Analysis>(() => api("/api/analysis/hillstrom"));
  const [metric, setMetric] = useState<"converted" | "spend_2wk">("converted");

  const Header = () => <PageHeader title="Experiment Analysis"
    lead="Hillstrom email test: treatment vs the no-email control, with 95% confidence intervals, a spend-per-buyer guardrail and Holm-corrected segment effects." />;

  if (loading) return <><Header /><Loading /></>;
  if (error) return <><Header /><ErrorState detail={error.message} /></>;
  if (!data) return <><Header /><WarehouseMissing /></>;

  const isPct = metric === "converted";
  const arms = Object.fromEntries(data.arm_summary.map((a) => [a.arm, a]));
  const welch = data.results.filter((r) => r.method === "welch" && r.metric === metric);
  const intervals: Interval[] = welch.map((r) => ({
    label: ARM_LABEL[r.arm] ?? r.arm, value: r.abs_lift, lo: r.ci_low, hi: r.ci_high,
    color: ARM_COLOR[r.arm], display: isPct ? pts(r.abs_lift) : money(r.abs_lift),
  }));

  return (
    <>
      <Header />
      <div className="grid grid-cols-3 gap-4">
        <KpiCard label="No email" value={pct(arms.control?.conversion_rate, 2)} sub="conversion" />
        <KpiCard label="Women's email" value={pct(arms.womens_email?.conversion_rate, 2)} sub="conversion" />
        <KpiCard label="Men's email" value={pct(arms.mens_email?.conversion_rate, 2)} sub="conversion" accent />
      </div>

      <Card className="mt-6" title="Lift vs no email"
        sub={isPct ? "Absolute conversion lift, 95% confidence interval" : "Spend lift per customer, 95% confidence interval"}
        right={
          <div className="flex gap-1 rounded-lg border border-hair p-0.5">
            {(["converted", "spend_2wk"] as const).map((m) => (
              <button key={m} onClick={() => setMetric(m)}
                className={`rounded-md px-3 py-1 text-[12.5px] ${metric === m ? "bg-surface-2 font-medium text-primary" : "text-secondary"}`}>
                {METRIC_LABEL[m]}
              </button>
            ))}
          </div>
        }>
        <div className="py-2"><IntervalPlot items={intervals} /></div>
      </Card>

      <Card className="mt-6" title="All results" sub="Every arm × metric, with the analysis method and Holm-corrected p-values">
        <Table head={<><Th>Arm</Th><Th>Metric</Th><Th>Method</Th><Th right>Control</Th><Th right>Treatment</Th><Th right>Lift</Th><Th right>95% CI</Th><Th right>p (Holm)</Th></>}>
          {data.results.map((r, i) => {
            const p = r.metric !== "spend_2wk";
            const f = (v: number) => (p ? pct(v, 2) : money(v));
            return (
              <Tr key={i}>
                <Td strong>{ARM_LABEL[r.arm] ?? r.arm}</Td>
                <Td>{METRIC_LABEL[r.metric] ?? r.metric}</Td>
                <Td>{r.method}</Td>
                <Td right>{f(r.control_mean)}</Td>
                <Td right>{f(r.treatment_mean)}</Td>
                <Td right strong>{p ? pts(r.abs_lift) : money(r.abs_lift)}</Td>
                <Td right>[{p ? pct(r.ci_low, 2) : money(r.ci_low)}, {p ? pct(r.ci_high, 2) : money(r.ci_high)}]</Td>
                <Td right>{r.p_holm != null ? pval(r.p_holm) : pval(r.p_value)}</Td>
              </Tr>
            );
          })}
        </Table>
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Guardrail: spend per buyer" sub="An email should not just pull forward smaller orders">
          <Table head={<><Th>Arm</Th><Th right>Control</Th><Th right>Treatment</Th><Th right>Diff</Th><Th>Status</Th></>}>
            {data.guardrail.map((g, i) => (
              <Tr key={i}>
                <Td strong>{ARM_LABEL[g.arm] ?? g.arm}</Td>
                <Td right>{money(g.control)}</Td>
                <Td right>{money(g.treatment)}</Td>
                <Td right>{money(g.diff)}</Td>
                <Td><Badge tone={g.passed ? "good" : "critical"}>{g.passed ? "holds" : "breached"}</Badge></Td>
              </Tr>
            ))}
          </Table>
        </Card>

        <Card title="Conversion lift by prior-spend segment" sub="Holm-corrected across 28 comparisons — treat as hypotheses">
          <Table head={<><Th>Arm</Th><Th>Segment</Th><Th right>Lift</Th><Th right>p (Holm)</Th></>}>
            {data.segments.filter((s) => s.metric === "converted").map((s, i) => (
              <Tr key={i}>
                <Td strong>{ARM_LABEL[s.arm] ?? s.arm}</Td>
                <Td>{s.history_segment.replace(/^\d\)\s*/, "")}</Td>
                <Td right>{pts(s.lift)}</Td>
                <Td right>{pval(s.p_holm)}</Td>
              </Tr>
            ))}
          </Table>
        </Card>
      </div>

      <p className="mt-4 text-[12px] leading-relaxed text-secondary">
        Statistical significance is not business significance. A tight interval around a tiny lift can be significant yet not worth acting on — use the Campaign Simulator to translate a lift into money.
      </p>
    </>
  );
}
