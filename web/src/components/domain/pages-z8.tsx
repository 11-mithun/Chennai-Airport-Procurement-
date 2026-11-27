"use client";
import { PartSelect, PoSelect, SupplierSelect } from "./selects";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { AciSchema, BenchSchema, CfSchema, CrcSchema, FedSchema, GovSchema, JointSchema, ModelsSchema, OrdersSchema, ParetoSchema, PoolSchema } from "@/lib/schemas";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { GlassCard } from "@/components/ui/glass-card";
import { Skeleton } from "@/components/ui/skeleton";
import { useToasts } from "@/components/ui/toast";
import { RoleGate } from "./role-gate";
import { Sparkline } from "./sparkline";
import { Term } from "./glossary";

const pct = (x: number, d = 0) => `${(x * 100).toFixed(d)}%`;
const money = (x: number) => x.toLocaleString("en-IN", { maximumFractionDigits: 0 });
const j = (b: unknown) => ({ method: "POST", body: JSON.stringify(b) });
const useErr = () => { const push = useToasts((s) => s.push); return (e: unknown) => push(e instanceof ApiError ? e.message : "request failed", "bad"); };
const Panel = ({ title, help, children }: { title: string; help?: React.ReactNode; children: React.ReactNode }) => <GlassCard className="scrim grid content-start gap-3 text-sm"><div><h2 className="font-display text-lg font-bold">{title}</h2>{help && <p className="mt-0.5 text-[var(--muted)]">{help}</p>}</div>{children}</GlassCard>;
const Slider = ({ label, value, onChange, min = 0, max = 1, step = 0.05 }: { label: string; value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number }) =>
  <label className="grid gap-1 text-sm font-semibold">{label}: {value}<input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>;
const Field = ({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) => <label className="grid gap-1 text-sm font-semibold">{label}<input className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" type="number" value={value} onChange={(e) => onChange(e.target.value)} /></label>;
const waitText = (w: number) => (w === 0 ? "order now" : `wait ${w} days`);

/** Trigger Engine: joint decision (supplier x mode x wait), Pareto slider, counterfactuals. */
export function JointDecision() {
  const err = useErr(); const [rec, setRec] = useState(""); const [rho, setRho] = useState(0.5); const [carbon, setCarbon] = useState("0");
  const orders = useQuery({ queryKey: ["orders"], queryFn: () => api("/api/orders", OrdersSchema) }); const pend = (orders.data ?? []).filter((o) => o.status === "pending").slice(0, 25);
  const joint = useMutation({ mutationFn: () => api("/api/decision/joint", JointSchema, j({ rec_id: Number(rec || pend[0]?.id), risk_aversion: rho, carbon_price: Number(carbon) })), onError: err });
  const cf = useMutation({ mutationFn: () => api("/api/decision/counterfactual", CfSchema, j({ rec_id: Number(rec || pend[0]?.id), risk_aversion: rho })), onError: err });
  const par = useQuery({ queryKey: ["pareto", carbon], queryFn: () => api(`/api/decision/pareto?n=10&carbon_price=${Number(carbon) || 0}`, ParetoSchema), retry: false });
  const near = par.data ? [...par.data.points].sort((a, b) => Math.abs(a.rho - rho) - Math.abs(b.rho - rho)).filter((p) => p.rho === [...par.data.points].sort((a, b) => Math.abs(a.rho - rho) - Math.abs(b.rho - rho))[0]!.rho) : [];
  const W = 320, H = 150, xs = par.data?.points.map((p) => p.total_cost) ?? [0, 1], ys = par.data?.points.map((p) => p.mean_p_aog) ?? [0, 1]; const x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1), y1 = Math.max(...ys, 0.01);
  const px = (v: number) => 30 + ((v - x0) / (x1 - x0)) * (W - 40), py = (v: number) => H - 20 - (v / y1) * (H - 30); const b = joint.data?.best;
  return (
    <Panel title="Best plan: supplier, shipping method and timing together" help={<>Pick a pending order and how cautious to be. We then look for the combination of supplier, shipping method and order timing with the best result. <Term k="cvar">Worst-case cost</Term> shows how bad a plan can get.</>}>
      <div className="grid gap-3 sm:grid-cols-3"><label className="grid gap-1 text-sm font-semibold">Recommendation<select className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" value={rec} onChange={(e) => setRec(e.target.value)}>{pend.map((o) => <option key={o.id} value={o.id}>{o.part_no} · {o.serial}</option>)}</select></label>
        <Slider label="How cautious to be (0 = best average cost, 1 = protect against the worst cases)" value={rho} onChange={setRho} /><Field label="Cost per kg of CO₂ emitted" value={carbon} onChange={setCarbon} /></div>
      <div className="flex flex-wrap gap-2"><Button disabled={!pend.length || joint.isPending} onClick={() => joint.mutate()}>Find best plan</Button><Button disabled={!pend.length || cf.isPending} onClick={() => cf.mutate()}>What would change it?</Button></div>
      {b && <><p>Best plan: <b>{b.code} by {b.mode}, {waitText(b.wait_days)}</b>. Expected cost {money(b.expected_cost)}; in the worst 5% of cases the cost is {money(b.cvar95)}; chance of a grounded aircraft {pct(b.p_aog)}; about {b.carbon_kg.toFixed(1)} kg of CO₂.{joint.data?.saving_vs_current ? ` Compared with the current recommendation this saves ${money(joint.data.saving_vs_current)} on the cost measure you chose.` : ""}</p>
        <DataTable rows={joint.data!.alternatives} rowKey={(p) => `${p.supplier_id}-${p.mode}`} cols={[{ key: "s", header: "Supplier", cell: (p) => p.code }, { key: "m", header: "Shipped by", cell: (p) => p.mode }, { key: "w", header: "Timing", cell: (p) => waitText(p.wait_days) }, { key: "e", header: "Expected cost", cell: (p) => money(p.expected_cost), sort: (p) => p.expected_cost },
          { key: "c", header: "Cost in worst cases", cell: (p) => money(p.cvar95) }, { key: "a", header: "Chance of grounding", cell: (p) => pct(p.p_aog) }, { key: "k", header: "CO₂ (kg)", cell: (p) => p.carbon_kg.toFixed(1) }]} /></>}
      {cf.data && <div role="status"><p className="font-semibold">Currently: {cf.data.current}.</p><ul className="list-disc pl-5">{cf.data.sentences.map((s, i) => <li key={i}>{s}</li>)}</ul></div>}
      <div><p className="font-semibold">Cost against grounding risk, across all pending orders</p>{!par.data ? <Skeleton className="h-24" /> : <>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-md" role="img" aria-label={`${par.data.points.length} options trading total cost against chance of a grounded aircraft`}>
          <line x1="30" x2={W - 8} y1={H - 20} y2={H - 20} stroke="currentColor" strokeOpacity="0.4" /><line x1="30" x2="30" y1="6" y2={H - 20} stroke="currentColor" strokeOpacity="0.4" />
          {par.data.points.map((p, i) => <circle key={i} cx={px(p.total_cost)} cy={py(p.mean_p_aog)} r={2 + p.hhi * 5} fill={near.includes(p) ? "#e5532d" : "#f08a24"} fillOpacity={near.includes(p) ? 0.95 : 0.4}><title>{`caution level ${p.rho}, penalty for relying on few suppliers ${p.concentration_penalty}: cost ${money(p.total_cost)}, chance of grounding ${pct(p.mean_p_aog)}, concentration ${p.hhi.toFixed(2)}`}</title></circle>)}
          <text x={W / 2} y={H - 4} fontSize="9" textAnchor="middle" fill="currentColor">total expected cost</text><text x="4" y="12" fontSize="9" fill="currentColor">chance of grounding</text></svg>
        <p className="text-xs opacity-75">The slider above highlights (in red) the options for the caution level you chose. A bigger dot means more of the business sits with a few suppliers (<Term k="hhi">concentration</Term>). {par.data.frontier?.length ?? 0} of {par.data.points.length} options are best trade-offs: none of the others is both cheaper and safer.</p></>}</div>
      <p className="text-xs opacity-75">The cost of a grounded aircraft, freight rates, emission factors and part weights are set by assumption, not learned from data.</p>
    </Panel>
  );
}

/** Trigger Engine: keeps the chance of waiting too long under a limit you choose. */
export function RiskControl() {
  const [alpha, setAlpha] = useState("0.1"); const q = useQuery({ queryKey: ["crc", alpha], queryFn: () => api(`/api/orders/risk-control?alpha=${alpha}`, CrcSchema) });
  const models = useQuery({ queryKey: ["models"], queryFn: () => api("/api/models", ModelsSchema) }); const dfl = models.data?.find((m) => m.name === "rul_dfl" && m.stage === "production")?.metrics as Record<string, number> | undefined;
  return (
    <Panel title="Order timing with a safety limit" help={<>Choose the highest share of grounded aircraft you can accept as a result of waiting. We then work out the longest wait that stays within it, <Term k="conformal">checked against real past outcomes</Term>.</>}>
      <label className="grid gap-1 text-sm font-semibold sm:max-w-xs">Highest acceptable share of grounded aircraft caused by waiting<select className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" value={alpha} onChange={(e) => setAlpha(e.target.value)}><option>0.05</option><option>0.1</option><option>0.2</option></select></label>
      {!q.data ? <Skeleton className="h-24" /> : <><p>{q.data.meta.guarantee}</p>
        <DataTable rows={Object.entries(q.data.table).map(([a, v]) => ({ a, ...v }))} rowKey={(r) => r.a} cols={[{ key: "a", header: "Target", cell: (r) => pct(Number(r.a)) }, { key: "l", header: "Possible?", cell: (r) => r.lambda === null ? <Badge tone="warn">no safe setting</Badge> : <Badge tone="ok">yes</Badge> },
          { key: "t", header: "Rate on unseen data", cell: (r) => r.test_aog_rate === undefined ? "n/a" : `${pct(r.test_aog_rate, 1)} (±${pct(r.test_ci95 ?? 0, 1)})` }, { key: "w", header: "Average wait (days)", cell: (r) => r.test_mean_wait?.toFixed(1) ?? "n/a" }]} />
        <DataTable rows={q.data.recs.slice(0, 6)} rowKey={(r) => r.rec_id} empty="No pending recommendations at this setting" cols={[{ key: "p", header: "Part", cell: (r) => r.part_no }, { key: "e", header: "Engine", cell: (r) => r.engine }, { key: "c", header: "Current wait", cell: (r) => r.current_wait ?? "n/a" }, { key: "w", header: "Wait with safety limit", cell: (r) => r.controlled_wait }]} />
        <p className="text-xs opacity-75">{q.data.meta.caveat}</p></>}
      {dfl && <p>Cost-aware life-left model: ordering cost {dfl.cost_dfl?.toFixed(0)}, against {dfl.cost_mse_shifted?.toFixed(0)} for the standard model after its best adjustment (difference {dfl.dfl_vs_mse_shifted?.toFixed(0)} ± {dfl.dfl_vs_mse_shifted_ci95?.toFixed(0)}; negative = better). It is trained directly on the cost of ordering too early or too late.</p>}
    </Panel>
  );
}

/** Model Ops: governance and benchmark. */
export function Governance() {
  const err = useErr(); const qc = useQueryClient(); const push = useToasts((s) => s.push); const q = useQuery({ queryKey: ["gov"], queryFn: () => api("/api/models/governance", GovSchema) });
  const apply = useMutation({ mutationFn: () => api("/api/models/governance/apply", z0, j({})), onSuccess: () => { push("Review saved to the audit log"); void qc.invalidateQueries({ queryKey: ["gov"] }); }, onError: err });
  const bench = useQuery({ queryKey: ["bench"], queryFn: () => api("/api/models/benchmark", BenchSchema) });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Which predictions can be trusted" help="Every prediction model is checked against a simple guess. If it is not clearly better, the app sets it aside and uses the simple method instead.">{!q.data ? <Skeleton className="h-32" /> : <><p>{q.data.summary.pass} models passed their checks, <b>{q.data.summary.gated} were <Term k="gated">set aside</Term></b>{q.data.summary.untrained ? `, ${q.data.summary.untrained} not trained yet` : ""}. {q.data.meta.rule}</p>
        <DataTable rows={q.data.models} rowKey={(m) => m.model} cols={[{ key: "m", header: "Model", cell: (m) => m.model, sort: (m) => m.model }, { key: "s", header: "Status", cell: (m) => <Badge tone={m.status === "pass" ? "ok" : m.status === "gated" ? "warn" : "neutral"}>{m.status === "pass" ? "passed" : m.status === "gated" ? "set aside" : m.status}</Badge> }, { key: "r", header: "Evidence", cell: (m) => <span className="text-xs">{m.reason}</span> }, { key: "f", header: "Used instead", cell: (m) => m.fallback ?? "—" }]} />
        <RoleGate perm="models:promote"><Button className="justify-self-start" disabled={apply.isPending} onClick={() => apply.mutate()}>Save a record of this review</Button></RoleGate></>}</Panel>
      <Panel title="Test on real NASA engine data" help={<>The life-left model is also tried on <Term k="cmapss">public NASA engine records</Term>, which we did not generate. Lower numbers are better.</>}>{!bench.data ? <Skeleton className="h-24" /> : bench.data.available && bench.data.results ? <DataTable rows={Object.entries(bench.data.results.subsets).map(([k, v]) => ({ k, ...v }))} rowKey={(r) => r.k} cols={[{ key: "k", header: "Test group", cell: (r) => r.k }, { key: "r", header: "Average miss (flights)", cell: (r) => r.rmse.toFixed(1) }, { key: "n", header: "NASA penalty score", cell: (r) => r.nasa_score.toFixed(0) }, { key: "e", header: "Test engines", cell: (r) => r.n_test_engines }]} />
        : <><p>Not run yet. {bench.data.note}</p><p className="text-xs opacity-75">{bench.data.how_to}</p></>}</Panel>
    </div>
  );
}
import { z } from "zod";
const z0 = z.object({}).passthrough();

/** Lead Time: adaptive conformal coverage dashboard. */
export function AciPanel() {
  const q = useQuery({ queryKey: ["aci"], queryFn: () => api("/api/lead/aci", AciSchema) }); const bt = q.data?.backtest;
  return (
    <Panel title="Do delivery-time ranges hold up?" help={<>Our delivery-time ranges are meant to contain the real outcome {q.data ? pct(q.data.meta.target) : "most"} of the time. This checks whether they do, using <Term k="conformal">automatic adjustment against real outcomes</Term>.</>}>{!q.data ? <Skeleton className="h-24" /> : <><p>{q.data.meta.method}.</p>
      {bt && <p>On the latest {bt.n_test} shipments, the range held {pct(bt.coverage_frozen, 1)} of the time when never updated, {pct(bt.coverage_rolling, 1)} when refreshed regularly, and <b>{bt.coverage_aci === null ? "n/a" : pct(bt.coverage_aci, 1)} with automatic adjustment</b>.</p>}
      <div className="grid gap-3 sm:grid-cols-3">{Object.entries(q.data.live).map(([m, v]) => <div key={m}><p className="font-semibold">{m}: held {pct(v.coverage_all)} overall, {pct(v.coverage_last_40)} over the last 40</p><Sparkline values={v.running} label={`${m} how often the range was right`} w={150} h={28} /></div>)}</div></>}</Panel>
  );
}

/** Inventory: pooled spares with lateral transfers. */
export function PoolingPanel() {
  const err = useErr(); const [pid, setPid] = useState("1"); const [svc, setSvc] = useState(0.95); const [tc, setTc] = useState(0.25);
  const pool = useMutation({ mutationFn: () => api(`/api/inventory/pooling/${pid}?service=${svc}&transfer_cost=${tc}`, PoolSchema), onError: err }); const d = pool.data;
  return (
    <Panel title="Sharing spares between stations" help="If stations can lend each other spare parts, fewer spares are needed in total to meet the same service level."><div className="grid gap-3 sm:grid-cols-3"><PartSelect label="Repairable part (only repairable parts are listed)" rotableOnly value={pid} onChange={setPid} /><Slider label="Share of requests to meet from stock" value={svc} onChange={setSvc} min={0.8} max={0.99} step={0.01} /><Slider label="Cost of moving a spare between stations (as a share of a backorder)" value={tc} onChange={setTc} min={0} max={1} step={0.05} /></div>
      <Button className="justify-self-start" disabled={pool.isPending} onClick={() => pool.mutate()}>Work out the best split</Button>
      {d && <><p>For {d.part_no}: keeping separate stocks needs <b>{d.independent.spares ?? "more than 10"}</b> spares to meet {pct(d.target)} of requests; sharing spares between stations needs <b>{d.pooled.spares ?? "more than 10"}</b>{d.spares_saved ? ` (saves ${d.spares_saved})` : ""}. Suggested split {d.stations.map((s, i) => `${s}: ${d.pooled.allocation[i]}`).join(", ")}.</p>
        <DataTable rows={d.table.slice(0, 7)} rowKey={(r) => r.spares} cols={[{ key: "n", header: "Spares", cell: (r) => r.spares }, { key: "i", header: "Unmet requests, separate stocks", cell: (r) => r.independent.expected_backorders.toFixed(3) }, { key: "p", header: "Unmet requests, shared", cell: (r) => r.pooled.expected_backorders.toFixed(3) }, { key: "t", header: "Moves between stations", cell: (r) => r.pooled.expected_transfers.toFixed(2) }]} />
        <p className="text-xs opacity-75">{String(d.meta.assumptions)}</p></>}</Panel>
  );
}

/** Supplier 360: federated reliability across simulated airlines. */
export function FederatedPanel() {
  const q = useQuery({ queryKey: ["fed"], queryFn: () => api("/api/federated/reliability", FedSchema) }); const m = q.data?.metrics as Record<string, number | boolean | Array<{ noise_multiplier: number; epsilon: number; auc: number }>> | undefined;
  const sweep = (m?.dp_sweep ?? []) as Array<{ noise_multiplier: number; epsilon: number; auc: number }>;
  return (
    <Panel title="Learning together without sharing data" help="Several airlines can build one shared supplier-reliability model without handing over their own records. Here the airlines are simulated.">{!q.data || !m ? <Skeleton className="h-24" /> : <><p>{String(m.n_airlines)} simulated airlines trained one model without sharing their records. <Term k="auc">Separation score</Term> on shipments the model had not seen: shared model with privacy protection {Number(m.auc_federated_dp).toFixed(2)}, shared without it {Number(m.auc_federated_nodp).toFixed(2)}, one airline alone {Number(m.auc_local_mean).toFixed(2)}, all data pooled {Number(m.auc_centralised).toFixed(2)} (0.50 = no better than a coin flip). {m.federated_beats_local_mean ? "Sharing helped." : "Sharing did NOT help: lateness is hardly predictable from these features."}</p>
      <DataTable rows={sweep} rowKey={(s) => s.noise_multiplier} cols={[{ key: "n", header: "Privacy noise level", cell: (s) => s.noise_multiplier }, { key: "e", header: "Privacy budget (lower = more private)", cell: (s) => s.epsilon.toFixed(1) }, { key: "a", header: "Separation score", cell: (s) => s.auc.toFixed(2) }]} />
      <p className="text-xs opacity-75">{String(q.data.meta.note)} With only a few participants these privacy levels are weak. The value here is showing the method and being honest about its limits, not a strong guarantee. <Term k="epsilon">What the budget means</Term>.</p></>}</Panel>
  );
}
