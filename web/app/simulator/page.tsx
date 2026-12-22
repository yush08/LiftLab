"use client";
import { useEffect, useMemo, useState } from "react";
import { api, post, type SimResult, type Targeting } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { money, num, pct, x, signed } from "@/lib/format";
import { downloadCsv } from "@/lib/download";
import { Card, KpiCard, PageHeader, Table, Th, Td, Tr, Loading, ErrorState, Badge } from "@/components/ui";
import { Field, NumberInput, Button } from "@/components/form";
import { RoiChart } from "@/components/charts/Charts";
import { SensitivityHeatmap } from "@/components/charts/Heatmap";

interface Strat { name: string; fraction: number; incremental_rate: number }

const FALLBACK: Strat[] = [
  { name: "Top 10%", fraction: 0.1, incremental_rate: 0.038 },
  { name: "Top 20%", fraction: 0.2, incremental_rate: 0.031 },
  { name: "Top 30%", fraction: 0.3, incremental_rate: 0.026 },
  { name: "Top 50%", fraction: 0.5, incremental_rate: 0.018 },
  { name: "Full audience", fraction: 1.0, incremental_rate: 0.0095 },
  { name: "Random (all)", fraction: 1.0, incremental_rate: 0.0095 },
];

export default function SimulatorPage() {
  const [audience, setAudience] = useState(1_000_000);
  const [cost, setCost] = useState(0.05);
  const [value, setValue] = useState(2.5);
  const [margin, setMargin] = useState(0.5);
  const [strategies, setStrategies] = useState<Strat[]>(FALLBACK);
  const [source, setSource] = useState<"model" | "default">("default");

  // Try to seed incremental rates from the real Criteo S-learner targeting curve.
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const fracs = [0.1, 0.2, 0.3, 0.5];
        const tops = await Promise.all(fracs.map((f) => api<Targeting>(`/api/uplift/targeting?model=S-learner&fraction=${f}`)));
        const ate = tops[0].random_rate_per_user;
        if (!active) return;
        setStrategies([
          ...fracs.map((f, i) => ({ name: `Top ${f * 100}%`, fraction: f, incremental_rate: round4(tops[i].incremental_rate_per_user) })),
          { name: "Full audience", fraction: 1.0, incremental_rate: round4(ate) },
          { name: "Random (all)", fraction: 1.0, incremental_rate: round4(ate) },
        ]);
        setSource("model");
      } catch { /* keep fallback */ }
    })();
    return () => { active = false; };
  }, []);

  const body = useMemo(() => ({
    n_audience: audience, cost_per_customer: cost, value_per_conversion: value, gross_margin: margin,
    measured_outcome: "site visit", run_sensitivity: true,
    strategies: strategies.map((s) => ({ name: s.name, fraction: s.fraction, incremental_rate: s.incremental_rate })),
  }), [audience, cost, value, margin, strategies]);

  const { data, loading, error } = useApi<SimResult>(() => post("/api/simulator", body), [JSON.stringify(body)]);

  const setRate = (i: number, v: number) =>
    setStrategies((s) => s.map((row, j) => (j === i ? { ...row, incremental_rate: v } : row)));

  const best = data?.scenarios.reduce((a, b) => (b.roi > a.roi ? b : a));

  return (
    <>
      <PageHeader title="Campaign Simulator"
        lead="Translate a measured incremental rate into a business case: incremental conversions, spend, ROAS and ROI across targeting strategies, with a sensitivity view on the uncertain assumptions." />

      <div className="mb-6 rounded-card border border-hair bg-[color-mix(in_srgb,var(--status-warning)_9%,var(--surface-1))] p-4 text-[12.5px] leading-relaxed text-primary">
        <b>What is measured vs assumed.</b> The incremental rate comes from the randomized Criteo test, where the measured outcome is a site <b>visit</b>, not a purchase. Revenue, ROAS and ROI below are <b>projections</b> that assume each incremental visit is worth the transaction value you set. They are a planning tool, not a measured financial result.
      </div>

      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className="space-y-6">
          <Card title="Assumptions">
            <div className="space-y-4">
              <Field label="Audience size"><NumberInput value={audience} step={100000} min={1} onChange={(e) => setAudience(Number(e.target.value))} /></Field>
              <Field label="Cost per customer" hint="$"><NumberInput value={cost} step={0.01} min={0} onChange={(e) => setCost(Number(e.target.value))} /></Field>
              <Field label="Value per conversion" hint="$ (assumed)"><NumberInput value={value} step={0.1} min={0} onChange={(e) => setValue(Number(e.target.value))} /></Field>
              <Field label="Gross margin" hint="0–1"><NumberInput value={margin} step={0.05} min={0.01} max={1} onChange={(e) => setMargin(Number(e.target.value))} /></Field>
            </div>
          </Card>
          <Card title="Incremental rates" sub={source === "model" ? "Seeded from the Criteo S-learner (editable)" : "Defaults (Criteo unavailable) — editable"}
            right={<Badge tone={source === "model" ? "good" : "neutral"}>{source === "model" ? "from model" : "defaults"}</Badge>}>
            <div className="space-y-2.5">
              {strategies.map((s, i) => (
                <div key={i} className="flex items-center justify-between gap-2">
                  <span className="text-[12.5px] text-secondary">{s.name}</span>
                  <NumberInput value={s.incremental_rate} step={0.001} min={0} className="w-24 py-1 text-right"
                    onChange={(e) => setRate(i, Number(e.target.value))} />
                </div>
              ))}
            </div>
          </Card>
        </div>

        <div className="space-y-6">
          {loading && <Loading label="Simulating…" />}
          {error && <ErrorState detail={error.message} />}
          {data && best && (
            <>
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <KpiCard label="Best strategy" value={best.strategy} sub={`ROI ${pct(best.roi, 0)}`} accent />
                <KpiCard label="Incremental conv." value={num(best.incremental_conversions)} sub={best.strategy} />
                <KpiCard label="Spend" value={money(best.spend, 0)} sub={best.strategy} />
                <KpiCard label="Break-even value" value={data.breakeven_value_per_conversion != null ? money(data.breakeven_value_per_conversion) : "—"} sub="per conversion" />
              </div>

              <Card title="ROI by targeting strategy" sub="Projected return on ad spend (profit ÷ spend)">
                <RoiChart scenarios={data.scenarios} />
              </Card>

              <Card title="Scenario detail"
                right={<Button variant="ghost" onClick={() => downloadCsv("campaign_scenarios.csv", data.scenarios as unknown as Record<string, unknown>[])}>Export CSV</Button>}>
                <Table head={<><Th>Strategy</Th><Th right>Targeted</Th><Th right>Inc. conv.</Th><Th right>Inc. revenue</Th><Th right>Spend</Th><Th right>Profit</Th><Th right>ROAS</Th><Th right>ROI</Th></>}>
                  {data.scenarios.map((s) => (
                    <Tr key={s.strategy}>
                      <Td strong>{s.strategy}</Td>
                      <Td right>{num(s.customers_targeted)}</Td>
                      <Td right>{num(s.incremental_conversions)}</Td>
                      <Td right>{money(s.incremental_revenue, 0)}</Td>
                      <Td right>{money(s.spend, 0)}</Td>
                      <Td right strong>{money(s.incremental_gross_profit, 0)}</Td>
                      <Td right>{x(s.roas)}</Td>
                      <Td right strong>{pct(s.roi, 0)}</Td>
                    </Tr>
                  ))}
                </Table>
              </Card>

              {data.sensitivity && (
                <Card title="Sensitivity" sub={`ROI for "${data.sensitivity.strategy}" as the incremental rate and transaction value vary`}>
                  <SensitivityHeatmap rateMultipliers={data.sensitivity.rate_multipliers}
                    valueMultipliers={data.sensitivity.value_multipliers} grid={data.sensitivity.roi_grid} />
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}

const round4 = (v: number) => Math.round(v * 10000) / 10000;
