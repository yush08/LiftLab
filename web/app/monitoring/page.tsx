"use client";
import { api, type Monitoring } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { money, pval } from "@/lib/format";
import { Card, ErrorState, Loading, PageHeader, StatusDot, Table, Th, Td, Tr, Badge, WarehouseMissing } from "@/components/ui";
import { PeekingChart } from "@/components/charts/Charts";

export default function MonitoringPage() {
  const { data, loading, error } = useApi<Monitoring>(() => api("/api/monitoring"));

  const Header = () => <PageHeader title="Experiment Monitoring"
    lead="Experiment health at a glance: data-quality gates, sample-ratio check, guardrails and sequential-testing behaviour. No experiment is declared a win from a p-value alone — every alert carries an explanation." />;

  if (loading) return <><Header /><Loading /></>;
  if (error) return <><Header /><ErrorState detail={error.message} /></>;
  if (!data?.warehouse) return <><Header /><WarehouseMissing /></>;

  const healthy = data.health === "ok";
  const passed = data.checks.filter((c) => c.passed).length;

  return (
    <>
      <Header />
      <div className={`mb-6 flex items-center gap-3 rounded-card border p-4 ${healthy
        ? "border-hair bg-[color-mix(in_srgb,var(--status-good)_8%,var(--surface-1))]"
        : "border-hair bg-[color-mix(in_srgb,var(--status-critical)_8%,var(--surface-1))]"}`}>
        <span className={`flex h-9 w-9 items-center justify-center rounded-full ${healthy ? "bg-good" : "bg-critical"} text-white`}>
          {healthy ? "✓" : "!"}
        </span>
        <div>
          <div className="text-[14px] font-semibold text-primary">{healthy ? "All systems healthy" : "Needs attention"}</div>
          <div className="text-[12.5px] text-secondary">{passed}/{data.checks.length} data checks pass · {data.alerts.length} active alert{data.alerts.length === 1 ? "" : "s"}</div>
        </div>
      </div>

      {data.alerts.length > 0 && (
        <Card className="mb-6" title="Alerts">
          <ul className="space-y-3">
            {data.alerts.map((a, i) => (
              <li key={i} className="flex gap-3">
                <Badge tone={a.level === "error" ? "critical" : "warning"}>{a.level}</Badge>
                <div>
                  <div className="text-[13.5px] font-medium text-primary">{a.title}</div>
                  <p className="mt-0.5 text-[12.5px] text-secondary">{a.explanation}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Data-quality checks" sub="SLA gate — a failure blocks the refresh">
          <Table head={<><Th>Check</Th><Th>Result</Th></>}>
            {data.checks.map((c) => (
              <Tr key={c.name}><Td strong>{c.name}<div className="text-[11.5px] font-normal text-secondary">{c.detail}</div></Td><Td><StatusDot passed={c.passed} /></Td></Tr>
            ))}
          </Table>
        </Card>

        <div className="space-y-6">
          <Card title="Sample ratio check" sub="Is the arm split as randomized?">
            {data.srm ? (
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-[13px] text-secondary">χ² = {data.srm.chi2.toFixed(3)} · p = {pval(data.srm.p_value)}</div>
                  <p className="mt-1 max-w-xs text-[12px] text-secondary">A very small p would mean randomization or logging is broken; flagged below 0.001.</p>
                </div>
                <Badge tone={data.srm.srm_detected ? "critical" : "good"}>{data.srm.srm_detected ? "mismatch" : "OK"}</Badge>
              </div>
            ) : <p className="text-[13px] text-secondary">No arm summary available.</p>}
          </Card>

          <Card title="Guardrails">
            {data.guardrail.length ? (
              <Table head={<><Th>Metric (arm)</Th><Th right>Diff</Th><Th>Status</Th></>}>
                {data.guardrail.map((g, i) => (
                  <Tr key={i}><Td strong>{g.metric} ({g.arm})</Td><Td right>{money(g.diff)}</Td>
                    <Td><Badge tone={g.passed ? "good" : "critical"}>{g.passed ? "holds" : "breached"}</Badge></Td></Tr>
                ))}
              </Table>
            ) : <p className="text-[13px] text-secondary">No guardrails recorded.</p>}
          </Card>
        </div>
      </div>

      {data.sequential.length > 0 && (
        <Card className="mt-6" title="Sequential testing" sub="False-positive rate under each stopping rule (10,000 simulated A/A tests)">
          <PeekingChart data={data.sequential.filter((p) => p.true_lift === 0)} />
          <p className="mt-2 text-[12px] leading-relaxed text-secondary">
            Peeking daily and stopping at p &lt; 0.05 inflates the false-win rate ~5×. The sequential boundary holds it near 5% while still stopping real wins about a week early.
          </p>
        </Card>
      )}
    </>
  );
}
