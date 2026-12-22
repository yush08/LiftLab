"use client";
import Link from "next/link";
import { api, type Overview } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num, pct, pts } from "@/lib/format";
import { Card, ErrorState, KpiCard, Loading, PageHeader, Badge, WarehouseMissing } from "@/components/ui";

export default function OverviewPage() {
  const { data, loading, error } = useApi<Overview>(() => api("/api/overview"));

  if (loading) return <><Header /><Loading /></>;
  if (error) return <><Header /><ErrorState detail={error.message} /></>;
  if (!data?.warehouse) return <><Header /><WarehouseMissing /></>;

  const k = data.kpis;
  return (
    <>
      <Header />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard label="Experiments" value={num(k.total_experiments)} sub={`${k.completed_experiments} completed · ${k.active_experiments} active`} />
        <KpiCard label="Avg treatment effect" value={k.avg_treatment_effect_pts != null ? `+${k.avg_treatment_effect_pts}` : "—"} sub="pts, primary metric" accent />
        <KpiCard label="Best uplift model" value={k.best_model ?? "—"} sub={k.best_model_qini_auc != null ? `Qini AUC ${k.best_model_qini_auc}` : undefined} />
        <KpiCard label="Datasets" value="2" sub="Hillstrom · Criteo" />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-5">
        <Card title="Experiments" className="lg:col-span-3">
          <div className="space-y-3">
            {data.experiments.map((e) => (
              <div key={e.id} className="flex items-center justify-between gap-4 rounded-lg border border-hair p-3.5">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-[14px] font-medium text-primary">{e.name}</span>
                    <Badge tone={e.status === "completed" ? "good" : "accent"}>{e.status}</Badge>
                  </div>
                  <div className="mt-0.5 text-[12.5px] text-secondary">
                    {num(e.units)} {e.unit_label} · {e.n_arms} arms · primary: {e.primary_metric}
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  {e.primary_lift_abs != null ? (
                    <>
                      <div className="text-[15px] font-semibold text-good-ink tnum">{pts(e.primary_lift_abs)}</div>
                      {e.primary_ci && <div className="text-[11.5px] text-secondary tnum">95% CI [{pts(e.primary_ci[0], 2).replace(" pts","")}, {pts(e.primary_ci[1], 2)}]</div>}
                    </>
                  ) : <Link href="/uplift" className="text-[12.5px] text-accent hover:underline">view uplift &rarr;</Link>}
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card title="Key recommendations" className="lg:col-span-2">
          <ul className="space-y-3.5">
            {data.recommendations.map((r, i) => (
              <li key={i} className="flex gap-3">
                <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${r.strength === "strong" ? "bg-good" : "bg-accent"}`} />
                <div>
                  <div className="text-[13.5px] font-medium text-primary">{r.title}</div>
                  <p className="mt-0.5 text-[12.5px] leading-relaxed text-secondary">{r.detail}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card title="Recent activity" sub="Last warehouse refresh per table" className="mt-6">
        <div className="flex flex-wrap gap-x-8 gap-y-2 text-[12.5px] text-secondary">
          {data.recent_activity.map((a) => (
            <span key={a.table} className="tnum">{a.table}: <span className="text-primary">{a.built_at?.slice(0, 19).replace("T", " ")}</span></span>
          ))}
        </div>
      </Card>
    </>
  );
}

const Header = () => (
  <PageHeader title="Overview"
    lead="Two public randomized experiments, read the way an analytics team would: what to send, who to target, and when a result can be trusted. Every number here is read live from the warehouse." />
);
