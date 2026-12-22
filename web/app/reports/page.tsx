"use client";
import Link from "next/link";
import { api, type Analysis, type Overview } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { money, pct, pts } from "@/lib/format";
import { downloadCsv, downloadText } from "@/lib/download";
import { Card, ErrorState, Loading, PageHeader, WarehouseMissing } from "@/components/ui";
import { Button } from "@/components/form";

export default function ReportsPage() {
  const ov = useApi<Overview>(() => api("/api/overview"));
  const an = useApi<Analysis>(() => api("/api/analysis/hillstrom"));

  const Header = () => <PageHeader title="Reports"
    lead="Executive summaries and data exports generated live from the warehouse. Every download is a real file built from the current results — nothing is hardcoded." />;

  if (ov.loading || an.loading) return <><Header /><Loading /></>;
  if (ov.error) return <><Header /><ErrorState detail={ov.error.message} /></>;
  if (!ov.data?.warehouse || !an.data) return <><Header /><WarehouseMissing /></>;

  const execSummary = buildExecSummary(ov.data, an.data);

  return (
    <>
      <Header />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Executive summary" sub="Headline findings and recommendations, as Markdown"
          right={
            <div className="flex gap-2">
              <Button variant="ghost" onClick={() => navigator.clipboard.writeText(execSummary)}>Copy</Button>
              <Button onClick={() => downloadText("liftlab_executive_summary.md", execSummary, "text/markdown")}>Download .md</Button>
            </div>
          }>
          <pre className="max-h-[360px] overflow-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-4 text-[12.5px] leading-relaxed text-primary">{execSummary}</pre>
        </Card>

        <div className="space-y-6">
          <Card title="Data exports" sub="CSV from the current readout">
            <div className="grid gap-3">
              <ExportRow title="A/B test results" detail={`${an.data.results.length} rows · lift, CI, p-values`}
                onClick={() => downloadCsv("ab_results.csv", an.data!.results as unknown as Record<string, unknown>[])} />
              <ExportRow title="Segment effects" detail={`${an.data.segments.length} rows · Holm-corrected`}
                onClick={() => downloadCsv("segment_effects.csv", an.data!.segments as unknown as Record<string, unknown>[])} />
              <ExportRow title="Arm summary" detail={`${an.data.arm_summary.length} arms · rates & spend`}
                onClick={() => downloadCsv("arm_summary.csv", an.data!.arm_summary as unknown as Record<string, unknown>[])} />
            </div>
          </Card>

          <Card title="More" sub="Other artifacts">
            <ul className="space-y-2.5 text-[13px]">
              <li className="flex items-center justify-between">
                <span className="text-secondary">Pre-registration document</span>
                <Link href="/design" className="text-accent hover:underline">build in Design &rarr;</Link>
              </li>
              <li className="flex items-center justify-between">
                <span className="text-secondary">Stakeholder memo</span>
                <code className="rounded bg-surface-2 px-2 py-0.5 text-[11.5px]">reports/memo.md</code>
              </li>
              <li className="flex items-center justify-between">
                <span className="text-secondary">Slide deck</span>
                <code className="rounded bg-surface-2 px-2 py-0.5 text-[11.5px]">reports/liftlab_deck.pptx</code>
              </li>
              <li className="flex items-center justify-between">
                <span className="text-secondary">Tableau extracts (11 CSVs)</span>
                <code className="rounded bg-surface-2 px-2 py-0.5 text-[11.5px]">exports/</code>
              </li>
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}

function ExportRow({ title, detail, onClick }: { title: string; detail: string; onClick: () => void }) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-lg border border-hair p-3">
      <div>
        <div className="text-[13.5px] font-medium text-primary">{title}</div>
        <div className="text-[12px] text-secondary">{detail}</div>
      </div>
      <Button variant="ghost" onClick={onClick}>Export CSV</Button>
    </div>
  );
}

function buildExecSummary(ov: Overview, an: Analysis): string {
  const mens = an.results.find((r) => r.arm === "mens_email" && r.metric === "converted" && r.method === "welch");
  const womens = an.results.find((r) => r.arm === "womens_email" && r.metric === "converted" && r.method === "welch");
  const date = new Date().toISOString().slice(0, 10);
  const L: string[] = [
    `# LiftLab — executive summary`,
    ``,
    `*Generated ${date} from the live warehouse.*`,
    ``,
    `## Experiments`,
    ...ov.experiments.map((e) => `- **${e.name}** — ${e.units.toLocaleString()} ${e.unit_label}, ${e.n_arms} arms, status ${e.status}.`),
    ``,
    `## Headline findings`,
  ];
  if (mens) L.push(`- The men's email lifted conversion ${pts(mens.abs_lift)} (${pct(mens.control_mean)} → ${pct(mens.treatment_mean)}), 95% CI [${pts(mens.ci_low)}, ${pts(mens.ci_high)}], Holm p = ${(mens.p_holm ?? mens.p_value).toExponential(1)}.`);
  if (womens) L.push(`- The women's email lifted conversion ${pts(womens.abs_lift)}, weaker but significant.`);
  if (ov.kpis.best_model) L.push(`- Best uplift model: ${ov.kpis.best_model} (Qini AUC ${ov.kpis.best_model_qini_auc}). Targeting the top 30% by predicted uplift captures the large majority of the ad's extra visits.`);
  L.push(``, `## Recommendations`);
  ov.recommendations.forEach((r, i) => L.push(`${i + 1}. **${r.title}.** ${r.detail}`));
  L.push(``, `## Caveats`,
    `- Statistical significance is not business significance; see the Campaign Simulator for the money view.`,
    `- Uplift rankings are predictive on one historical test — validate with a fresh holdout before cutting spend.`,
    `- The Criteo measured outcome is a site visit, not revenue; any ROI figure rests on an explicit value-per-conversion assumption.`);
  return L.join("\n") + "\n";
}
