"use client";
import { api, type SystemHealth } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num } from "@/lib/format";
import { shortModel } from "@/lib/models";
import { Card, ErrorState, Loading, PageHeader, StatusDot, Table, Th, Td, Tr, Badge } from "@/components/ui";

const fmtAge = (h: number | null) =>
  h == null ? "—" : h < 1 ? `${Math.round(h * 60)} min ago` : h < 48 ? `${h.toFixed(1)} h ago` : `${(h / 24).toFixed(1)} d ago`;
const fmtDur = (ms: number) => (ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`);

function Stat({ label, value, sub, tone }: { label: string; value: React.ReactNode; sub?: string; tone?: "good" | "critical" }) {
  return (
    <Card>
      <div className="text-[12px] uppercase tracking-wide text-secondary">{label}</div>
      <div className={`mt-1 text-[22px] font-semibold ${tone === "good" ? "text-good" : tone === "critical" ? "text-critical" : "text-primary"}`}>{value}</div>
      {sub && <div className="mt-0.5 text-[12px] text-secondary">{sub}</div>}
    </Card>
  );
}

export default function SystemPage() {
  const { data, loading, error } = useApi<SystemHealth>(() => api("/api/system"));
  const Header = () => <PageHeader title="System Health"
    lead="Production readiness at a glance: API and database status, dataset freshness, model versions, data-validation gates and the last pipeline run. Every value is read live from the warehouse and version registries — nothing here is hardcoded." />;

  if (loading) return <><Header /><Loading /></>;
  if (error) return <><Header /><ErrorState detail={error.message} /></>;
  if (!data) return <><Header /><ErrorState detail="No system data." /></>;

  const healthy = data.health === "ok";
  const down = data.health === "down";
  const steps = Object.entries(data.last_run?.step_durations_ms ?? {});
  const maxDur = Math.max(1, ...steps.map(([, v]) => v));

  return (
    <>
      <Header />

      <div className={`mb-6 flex items-center gap-3 rounded-card border border-hair p-4 ${healthy
        ? "bg-[color-mix(in_srgb,var(--status-good)_8%,var(--surface-1))]"
        : "bg-[color-mix(in_srgb,var(--status-critical)_8%,var(--surface-1))]"}`}>
        <span className={`flex h-9 w-9 items-center justify-center rounded-full ${healthy ? "bg-good" : "bg-critical"} text-white`}>{healthy ? "✓" : "!"}</span>
        <div>
          <div className="text-[14px] font-semibold text-primary">
            {down ? "Warehouse unavailable" : healthy ? "All systems healthy" : "Needs attention"}
          </div>
          <div className="text-[12.5px] text-secondary">
            {data.validation.passed}/{data.validation.total} data checks pass · {data.recent_errors.length} pipeline error{data.recent_errors.length === 1 ? "" : "s"} in last run
          </div>
        </div>
      </div>

      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="API" value={data.api.status === "ok" ? "Online" : "Down"} tone={data.api.status === "ok" ? "good" : "critical"} sub={`v${data.api.version} · up ${fmtDur(data.api.uptime_s * 1000)}`} />
        <Stat label="Database" value={data.database.available ? "Connected" : "Missing"} tone={data.database.available ? "good" : "critical"} sub={data.database.available ? `${num(data.database.size_mb ?? 0)} MB · ${data.database.marts} marts` : "run the pipeline"} />
        <Stat label="Data validation" value={`${data.validation.passed}/${data.validation.total}`} tone={data.validation.total > 0 && data.validation.passed === data.validation.total ? "good" : "critical"} sub="SLA checks passing" />
        <Stat label="Last pipeline run" value={data.last_run ? fmtAge(data.last_run.age_hours) : "—"} sub={data.last_run ? `run ${data.last_run.run_id.slice(0, 8)}${data.last_run.git_commit ? ` · ${data.last_run.git_commit}` : ""}` : "no run recorded"} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Datasets" sub="Version, size and freshness — each number traces to a dataset version id">
          {data.datasets.length ? (
            <Table head={<><Th>Dataset</Th><Th right>Rows</Th><Th>Version</Th><Th>Refreshed</Th></>}>
              {data.datasets.map((d) => (
                <Tr key={d.name}>
                  <Td strong>{d.name}<div className="text-[11.5px] font-normal text-secondary">{d.checksum_kind}: {d.checksum.slice(0, 10)}</div></Td>
                  <Td right>{num(d.rows)}</Td>
                  <Td><code className="text-[12px] text-secondary">{d.version}</code></Td>
                  <Td>{fmtAge(d.age_hours)}</Td>
                </Tr>
              ))}
            </Table>
          ) : <p className="text-[13px] text-secondary">No dataset versions recorded. Run <code>scripts/build_provenance.py</code>.</p>}
        </Card>

        <Card title="Model versions" sub="Each version id ties a model to its config, data and held-out metrics">
          {data.models.length ? (
            <Table head={<><Th>Model</Th><Th>Version</Th><Th right>Qini AUC</Th><Th right>AUUC</Th></>}>
              {data.models.map((m) => (
                <Tr key={m.version}>
                  <Td strong>{shortModel(m.name)}</Td>
                  <Td><code className="text-[12px] text-secondary">{m.version}</code></Td>
                  <Td right>{m.qini_auc == null ? "—" : m.qini_auc.toFixed(4)}</Td>
                  <Td right>{m.auuc == null ? "—" : m.auuc.toFixed(4)}</Td>
                </Tr>
              ))}
            </Table>
          ) : <p className="text-[13px] text-secondary">No model versions recorded.</p>}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Data-quality checks" sub="SLA gate run live against the warehouse">
          <Table head={<><Th>Check</Th><Th>Result</Th></>}>
            {data.validation.checks.map((c) => (
              <Tr key={c.name}><Td strong>{c.name}<div className="text-[11.5px] font-normal text-secondary">{c.detail}</div></Td><Td><StatusDot passed={c.passed} /></Td></Tr>
            ))}
          </Table>
        </Card>

        <div className="space-y-6">
          {steps.length > 0 && (
            <Card title="Last run — step durations" sub="Where pipeline time went">
              <ul className="space-y-2">
                {steps.map(([name, ms]) => (
                  <li key={name} className="grid grid-cols-[120px_1fr_64px] items-center gap-2 text-[12.5px]">
                    <span className="truncate text-secondary">{name}</span>
                    <span className="h-2 rounded-full bg-surface-2"><span className="block h-2 rounded-full bg-accent" style={{ width: `${Math.max(3, (ms / maxDur) * 100)}%` }} /></span>
                    <span className="text-right tabular-nums text-secondary">{fmtDur(ms)}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          <Card title="Reproducibility" sub="The config fingerprint re-runs produce this exact result from">
            {data.last_run ? (
              <div className="space-y-2 text-[12.5px]">
                <div className="flex justify-between"><span className="text-secondary">config fingerprint</span><code className="text-primary">{data.last_run.config_fingerprint}</code></div>
                <div className="flex justify-between"><span className="text-secondary">git commit</span><code className="text-primary">{data.last_run.git_commit ?? "—"}</code></div>
                <div className="flex justify-between"><span className="text-secondary">LiftLab version</span><span className="text-primary">{data.last_run.liftlab_version}</span></div>
                {typeof data.last_run.config?.split_seed !== "undefined" && (
                  <div className="flex justify-between"><span className="text-secondary">seeds (sample / split)</span><span className="text-primary tabular-nums">{String(data.last_run.config.sample_seed)} / {String(data.last_run.config.split_seed)}</span></div>
                )}
              </div>
            ) : <p className="text-[13px] text-secondary">No run recorded yet.</p>}
          </Card>
        </div>
      </div>

      <Card className="mt-6" title="Recent pipeline errors">
        {data.recent_errors.length ? (
          <ul className="space-y-2">
            {data.recent_errors.map((e, i) => (
              <li key={i} className="flex gap-3">
                <Badge tone="critical">{e.stage ?? "error"}</Badge>
                <span className="text-[12.5px] text-secondary">{e.check ? `${e.check}: ` : ""}{e.detail}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-[13px] text-secondary">No errors in the last pipeline run.</p>}
      </Card>
    </>
  );
}
