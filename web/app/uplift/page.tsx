"use client";
import { useState } from "react";
import {
  api, type ModelRow, type QiniPoint, type DecileRow, type Targeting,
  type ImportanceRow, type ShapView, type DistRow, type ContrastRow,
} from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num, pct, x } from "@/lib/format";
import { Card, EmptyState, ErrorState, KpiCard, Loading, PageHeader, Table, Th, Td, Tr, Badge } from "@/components/ui";
import { Select, Range } from "@/components/form";
import {
  QiniChart, DecileChart, DistributionChart, ImportanceChart, ShapGlobalChart, ShapLocalChart,
} from "@/components/charts/Charts";
import { MODELS, CATE_LEARNERS, MODEL_SLOT, shortModel, MODEL_BLURB, type ModelName } from "@/lib/models";

const slotVar = (m: ModelName) => (MODEL_SLOT[m] === "baseline" ? "var(--baseline)" : `var(--series-${MODEL_SLOT[m].slice(1)})`);

export default function UpliftPage() {
  const models = useApi<{ models: ModelRow[] }>(() => api("/api/uplift/models"));
  const qini = useApi<{ qini: QiniPoint[] }>(() => api("/api/uplift/qini"));
  const [model, setModel] = useState<ModelName>("S-learner");
  const [fraction, setFraction] = useState(0.3);
  const [explModel, setExplModel] = useState<ModelName>("S-learner");
  const [example, setExample] = useState("Highest predicted uplift");

  const deciles = useApi<{ deciles: DecileRow[] }>(() => api(`/api/uplift/deciles?model=${model}`), [model]);
  const targeting = useApi<Targeting>(() => api(`/api/uplift/targeting?model=${model}&fraction=${fraction}`), [model, fraction]);
  const importance = useApi<{ importance: ImportanceRow[]; note: string }>(() => api(`/api/uplift/importance?model=${explModel}`), [explModel]);
  const shap = useApi<ShapView>(() => api(`/api/uplift/shap?model=${explModel}`), [explModel]);
  const dist = useApi<{ distribution: DistRow[] }>(() => api(`/api/uplift/distribution?model=${explModel}`), [explModel]);
  const contrast = useApi<{ contrast: ContrastRow[] }>(() => api(`/api/uplift/contrast?model=${explModel}`), [explModel]);

  const Header = () => <PageHeader title="Uplift Intelligence"
    lead="Criteo ad test: who does advertising actually move? Uplift models rank users by how much the ad changes their chance of a visit, so budget goes to people the ad shifts — not people who would have visited anyway." />;

  if (models.loading || qini.loading) return <><Header /><Loading /></>;
  if (models.error) return <><Header /><ErrorState detail={models.error.message} /></>;
  if (!models.data?.models.length)
    return <><Header /><EmptyState title="No uplift models yet"
      detail="Uplift models are fit on the 14M-row Criteo dataset. Run `python scripts/run_pipeline.py` (full) or `python scripts/build_uplift.py` to populate this page — the fast pipeline skips Criteo." /></>;

  const rows = models.data.models;
  const best = rows.reduce((a, b) => (b.qini_auc > a.qini_auc ? b : a));
  const bestCate = rows.filter((r) => CATE_LEARNERS.includes(shortModel(r.model)))
    .reduce((a, b) => (b.qini_auc > a.qini_auc ? b : a));
  const responseBeatsCate = shortModel(best.model) === "Treatment-only";

  return (
    <>
      <Header />

      {/* model comparison KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        {rows.map((m) => (
          <KpiCard key={m.model} label={shortModel(m.model)} value={m.qini_auc.toFixed(3)}
            sub={`Qini AUC · 95% CI [${m.qini_ci_low.toFixed(3)}, ${m.qini_ci_high.toFixed(3)}]`}
            accent={m.model === best.model} />
        ))}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3" title="Qini curves"
          sub="Cumulative extra visits as you target more users, best-scored first (held-out sample)">
          <QiniChart data={qini.data!.qini} />
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[12px] text-secondary">
            {MODELS.filter((mm) => qini.data!.qini.some((q) => shortModel(q.model) === mm)).map((mm) => (
              <Legend key={mm} color={slotVar(mm)} label={mm} dashed={mm === "Random"} />
            ))}
          </div>
        </Card>

        <Card className="lg:col-span-2" title="Targeting explorer" sub="Held-out policy evaluation at any targeting depth"
          right={
            <Select value={model} onChange={(e) => setModel(e.target.value as ModelName)} className="w-auto py-1.5 text-[12.5px]">
              {MODELS.map((mm) => <option key={mm} value={mm}>{mm}</option>)}
            </Select>
          }>
          <Range label="Target the top" value={fraction} min={0.05} max={1} step={0.05}
            onChange={setFraction} display={pct(fraction, 0)} />
          {targeting.loading && <div className="mt-4"><Loading label="Evaluating…" /></div>}
          {targeting.error && <div className="mt-4 text-[12.5px] text-secondary">No curve for this model.</div>}
          {targeting.data && (
            <div className="mt-5 space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <Mini label="Share of total effect" value={pct(targeting.data.share_of_effect, 0)} accent />
                <Mini label="Lift vs random" value={x(targeting.data.lift_vs_random)} />
                <Mini label="Users targeted" value={num(targeting.data.users_targeted)} />
                <Mini label="Extra visits captured" value={num(targeting.data.incremental_visits_captured)} />
              </div>
              <p className="text-[12px] leading-relaxed text-secondary">
                Targeting the top <b className="text-primary">{pct(fraction, 0)}</b> by {model} score captures{" "}
                <b className="text-primary">{pct(targeting.data.share_of_effect, 0)}</b> of all the extra visits the ad causes —{" "}
                <b className="text-primary">{x(targeting.data.lift_vs_random)}</b> the efficiency of random targeting.
              </p>
            </div>
          )}
        </Card>
      </div>

      {/* decile explorer */}
      <Card className="mt-6" title="Observed vs predicted uplift by decile"
        sub={`${model} · bars are observed held-out lift with 95% CIs; the dashed line is the model's prediction`}
        right={
          <Select value={model} onChange={(e) => setModel(e.target.value as ModelName)} className="w-auto py-1.5 text-[12.5px]">
            {MODELS.map((mm) => <option key={mm} value={mm}>{mm}</option>)}
          </Select>
        }>
        {deciles.data?.deciles.length ? <DecileChart data={deciles.data.deciles} /> : <Loading />}
        <p className="mt-3 text-[12px] leading-relaxed text-secondary">
          A good model puts the biggest observed lift in decile 1 and declines from there, with the prediction tracking the bars.
          Faded bars mark deciles with thin treated-or-control support, where the CI is wide and the point estimate is unreliable.
        </p>
      </Card>

      {/* model comparison table */}
      <Card className="mt-6" title="Model comparison"
        sub="Held-out Qini AUC with a 200-sample bootstrap CI, AUUC, and the train→test gap (overfitting)">
        <Table head={<><Th>Model</Th><Th right>Qini AUC</Th><Th right>95% CI</Th><Th right>AUUC</Th><Th right>Train Qini</Th><Th right>Extra visits / 1k, top 30%</Th></>}>
          {rows.map((m) => {
            const s = shortModel(m.model);
            const gap = m.qini_auc_train != null;
            return (
              <Tr key={m.model}>
                <Td strong>
                  <span className="inline-flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full" style={{ background: slotVar(s) }} />
                    {s} {m.model === best.model && <Badge tone="accent">best Qini</Badge>}
                  </span>
                </Td>
                <Td right>{m.qini_auc.toFixed(4)}</Td>
                <Td right>[{m.qini_ci_low.toFixed(3)}, {m.qini_ci_high.toFixed(3)}]</Td>
                <Td right>{m.auuc.toFixed(4)}</Td>
                <Td right>{gap ? m.qini_auc_train!.toFixed(3) : "—"}</Td>
                <Td right strong>{m.extra_visits_per_1000_top30.toFixed(1)}</Td>
              </Tr>
            );
          })}
        </Table>
        <p className="mt-3 text-[12px] leading-relaxed text-secondary">
          Random's Qini AUC sits near 0, confirming the models carry real signal. A large train→test gap (e.g. the T-learner)
          signals in-sample overfitting that the held-out Qini already discounts.{" "}
          {responseBeatsCate && (
            <>
              <b className="text-primary">Note:</b> the Treatment-only response baseline ranks as well as the CATE learners here.
              On this dataset a visit is driven largely by baseline propensity, so &ldquo;likely to visit&rdquo; and &ldquo;movable by the ad&rdquo;
              overlap heavily — a genuine finding, and a reason to validate any uplift model against this cheap baseline before trusting it.
            </>
          )}
          {!responseBeatsCate && (
            <> The best CATE learner here is the <b className="text-primary">{shortModel(bestCate.model)}</b> (Qini {bestCate.qini_auc.toFixed(3)}).</>
          )}
        </p>
      </Card>

      {/* explainability */}
      <div className="mt-8 flex items-end justify-between">
        <div>
          <h2 className="text-[15px] font-semibold text-primary">Why the model ranks a user as movable</h2>
          <p className="mt-1 max-w-2xl text-[12.5px] leading-relaxed text-secondary">
            Predictive attribution for the uplift score — <b>not</b> causal proof. A feature can dominate the ranking without
            causing the response: it may proxy for baseline behaviour or simply correlate with who was easy to move in this one test.
          </p>
        </div>
        <Select value={explModel} onChange={(e) => setExplModel(e.target.value as ModelName)} className="w-auto py-1.5 text-[12.5px]">
          {CATE_LEARNERS.map((mm) => <option key={mm} value={mm}>{mm}</option>)}
        </Select>
      </div>

      <div className="mt-4 grid gap-6 lg:grid-cols-2">
        <Card title="Global feature importance" sub={`${explModel} · permutation importance on the real uplift prediction`}>
          {importance.data?.importance.length
            ? <><ImportanceChart data={importance.data.importance} />
                <p className="mt-2 text-[11.5px] text-secondary">{importance.data.note}</p></>
            : importance.error ? <ErrorState detail={importance.error.message} /> : <Loading />}
        </Card>
        <Card title="Global SHAP" sub={`${explModel} · mean |SHAP| of a tree surrogate of the uplift score`}>
          {shap.data?.global.length
            ? <><ShapGlobalChart data={shap.data.global} />
                <p className="mt-2 text-[11.5px] text-secondary">{shap.data.note}</p></>
            : shap.error ? <ErrorState detail={shap.error.message} /> : <Loading />}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Treatment-effect distribution" sub={`${explModel} · predicted uplift across held-out users`}>
          {dist.data?.distribution.length ? <DistributionChart data={dist.data.distribution} /> : <Loading />}
          <p className="mt-2 text-[11.5px] leading-relaxed text-secondary">
            Most users sit near zero; a right tail of genuinely movable users is what targeting exploits. A distribution
            piled entirely at zero would mean there is no one worth targeting differently.
          </p>
        </Card>
        <Card title="Local explanation" sub={`${explModel} · why one example customer scores as they do`}
          right={
            <Select value={example} onChange={(e) => setExample(e.target.value)} className="w-auto py-1.5 text-[12.5px]">
              {["Highest predicted uplift", "Median predicted uplift", "Lowest predicted uplift"].map((x) => <option key={x} value={x}>{x}</option>)}
            </Select>
          }>
          {shap.data?.local.length ? (
            <>
              {(() => {
                const ex = shap.data!.examples.find((e) => e.example === example);
                return ex ? (
                  <p className="mb-2 text-[12px] text-secondary">
                    Predicted uplift <b className="text-primary tnum">{pct(ex.predicted_uplift, 2)}</b>
                    <span className="text-secondary"> (baseline {pct(ex.base_value, 2)})</span>
                  </p>
                ) : null;
              })()}
              <ShapLocalChart data={shap.data.local.filter((l) => l.example === example)} />
              <p className="mt-2 text-[11.5px] text-secondary">Green pushes this user&apos;s predicted uplift up, red pushes it down, from the baseline.</p>
            </>
          ) : <Loading />}
        </Card>
      </div>

      <Card className="mt-6" title="Who sits in the high-uplift segment?"
        sub={`${explModel} · mean feature value, top-10% vs bottom-10% predicted uplift (gap in SDs — descriptive, not causal)`}>
        {contrast.data?.contrast.length ? (
          <Table head={<><Th>Feature</Th><Th right>Top decile mean</Th><Th right>Bottom decile mean</Th><Th right>Gap (SD)</Th></>}>
            {contrast.data.contrast.map((c) => (
              <Tr key={c.feature}>
                <Td strong>{c.feature}</Td>
                <Td right>{num(c.top_mean)}</Td>
                <Td right>{num(c.bottom_mean)}</Td>
                <Td right strong>{c.gap_sd >= 0 ? "+" : ""}{c.gap_sd.toFixed(2)}</Td>
              </Tr>
            ))}
          </Table>
        ) : <Loading />}
      </Card>

      <p className="mt-6 text-[12px] leading-relaxed text-secondary">
        {MODEL_BLURB[explModel]} These rankings are <b>predictive</b> on one historical test. Before cutting spend, validate with a
        fresh holdout: target the top 30% for one group and everyone for another, then compare measured lift.
      </p>
    </>
  );
}

const Legend = ({ color, label, dashed }: { color: string; label: string; dashed?: boolean }) => (
  <span className="flex items-center gap-1.5">
    <span className="inline-block h-0.5 w-5 rounded" style={{ background: dashed ? `repeating-linear-gradient(90deg, ${color} 0 5px, transparent 5px 9px)` : color }} />
    {label}
  </span>
);
const Mini = ({ label, value, accent }: { label: string; value: string; accent?: boolean }) => (
  <div className="rounded-lg border border-hair p-3">
    <div className="text-[11.5px] text-secondary">{label}</div>
    <div className={`mt-1 text-[18px] font-semibold tnum ${accent ? "text-accent" : "text-primary"}`}>{value}</div>
  </div>
);
