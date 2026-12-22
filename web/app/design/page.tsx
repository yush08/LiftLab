"use client";
import { useMemo, useState } from "react";
import { post, type PlanResult } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num, pct } from "@/lib/format";
import { downloadText } from "@/lib/download";
import { Card, KpiCard, PageHeader, ErrorState, Loading } from "@/components/ui";
import { Field, NumberInput, Select, TextInput, Button } from "@/components/form";

export default function DesignPage() {
  const [name, setName] = useState("Men's email vs no email");
  const [metricType, setMetricType] = useState<"proportion" | "mean">("proportion");
  const [baseline, setBaseline] = useState(0.0057);
  const [sd, setSd] = useState(10);
  const [effect, setEffect] = useState(0.002);
  const [alpha, setAlpha] = useState(0.05);
  const [power, setPower] = useState(0.8);
  const [nArms, setNArms] = useState(2);
  const [daily, setDaily] = useState(5000);

  const body = useMemo(() => ({
    name, metric_type: metricType, expected_abs_effect: effect, alpha, power, n_arms: nArms,
    daily_traffic: daily, baseline_rate: metricType === "proportion" ? baseline : null,
    baseline_sd: metricType === "mean" ? sd : null,
    hypothesis_null: "The treatment does not change the primary metric.",
    hypothesis_alt: "The treatment changes the primary metric.",
    primary_metric: name, guardrail_metrics: ["spend per buyer"],
  }), [name, metricType, baseline, sd, effect, alpha, power, nArms, daily]);

  const valid = effect > 0 && (metricType === "mean" ? sd > 0 : baseline > 0 && baseline < 1);
  const { data, loading, error } = useApi<PlanResult | null>(
    () => (valid ? post<PlanResult>("/api/design/plan", body) : Promise.resolve(null)),
    [JSON.stringify(body), valid]);

  return (
    <>
      <PageHeader title="Experiment Design"
        lead="Size an experiment before running it: hypotheses, the minimum effect worth detecting, sample size, duration, and a pre-registration document." />
      <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
        <Card title="Design inputs">
          <div className="space-y-4">
            <Field label="Experiment name"><TextInput value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Primary metric type">
              <Select value={metricType} onChange={(e) => setMetricType(e.target.value as "proportion" | "mean")}>
                <option value="proportion">Proportion (e.g. conversion rate)</option>
                <option value="mean">Mean (e.g. spend)</option>
              </Select>
            </Field>
            {metricType === "proportion" ? (
              <Field label="Baseline rate" hint="control conversion">
                <NumberInput value={baseline} step={0.001} min={0} max={1} onChange={(e) => setBaseline(Number(e.target.value))} />
              </Field>
            ) : (
              <Field label="Baseline SD" hint="of the metric">
                <NumberInput value={sd} step={0.1} min={0} onChange={(e) => setSd(Number(e.target.value))} />
              </Field>
            )}
            <Field label="Minimum detectable effect" hint="absolute">
              <NumberInput value={effect} step={metricType === "proportion" ? 0.0005 : 0.1} min={0} onChange={(e) => setEffect(Number(e.target.value))} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Significance α"><NumberInput value={alpha} step={0.01} min={0.001} max={0.5} onChange={(e) => setAlpha(Number(e.target.value))} /></Field>
              <Field label="Power"><NumberInput value={power} step={0.05} min={0.5} max={0.99} onChange={(e) => setPower(Number(e.target.value))} /></Field>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Arms"><NumberInput value={nArms} step={1} min={2} max={10} onChange={(e) => setNArms(Number(e.target.value))} /></Field>
              <Field label="Daily traffic" hint="eligible/day"><NumberInput value={daily} step={500} min={1} onChange={(e) => setDaily(Number(e.target.value))} /></Field>
            </div>
          </div>
        </Card>

        <div className="space-y-6">
          {!valid && <ErrorState title="Enter valid inputs" detail="Baseline must be between 0 and 1 (proportion) or SD > 0 (mean), and the detectable effect must be positive." />}
          {valid && loading && <Loading label="Computing plan…" />}
          {valid && error && <ErrorState detail={error.message} />}
          {valid && data && (
            <>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <KpiCard label="Per arm" value={num(data.plan.n_per_arm_balanced)} sub="balanced" accent />
                <KpiCard label="Total N" value={num(data.plan.total_n)} />
                <KpiCard label="Realized MDE" value={metricType === "proportion" ? pct(data.plan.realized_mde_abs, 3) : data.plan.realized_mde_abs.toFixed(3)} sub="absolute" />
                <KpiCard label="Duration" value={data.plan.duration_days != null ? `${data.plan.duration_days}d` : "—"} sub="at stated traffic" />
              </div>

              <Card title="Pre-registration" sub="Generated from the inputs above — register it before reading any result"
                right={
                  <div className="flex gap-2">
                    <Button variant="ghost" onClick={() => navigator.clipboard.writeText(data.registration_markdown)}>Copy</Button>
                    <Button onClick={() => downloadText(`registration_${name.replace(/\W+/g, "_").toLowerCase()}.md`, data.registration_markdown, "text/markdown")}>Download .md</Button>
                  </div>
                }>
                <pre className="max-h-[420px] overflow-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-4 text-[12.5px] leading-relaxed text-primary">{data.registration_markdown}</pre>
              </Card>
            </>
          )}
        </div>
      </div>
    </>
  );
}
