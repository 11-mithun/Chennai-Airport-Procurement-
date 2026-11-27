"use client";
import { PartSelect, PoSelect, SupplierSelect } from "./selects";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { BriefingSchema, DecisionSchema, ExpediteSchema, FaultModesSchema, FleetSchema, FxSchema, LeadDriftSchema, NegoSchema, OrdersSchema, RepairSchema, RlSchema, SeasonSchema, SimilarSchema, TransferSchema } from "@/lib/schemas";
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
const Field = ({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) => <label className="grid gap-1 text-sm font-semibold">{label}<input className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" type="number" value={value} onChange={(e) => onChange(e.target.value)} /></label>;

/** Command Center: Daily Briefing. Every line is a stored count or value. */
export function DailyBriefing() {
  const q = useQuery({ queryKey: ["briefing"], queryFn: () => api("/api/briefing", BriefingSchema) });
  return <Panel title="Daily briefing" help="A short list of what changed and what needs a decision today.">{!q.data ? <Skeleton className="h-24" /> : <><ul className="grid gap-1">{q.data.lines.map((l, i) => <li key={i}><Badge tone={l.kind === "urgent" ? "bad" : "info"}>{l.kind}</Badge> {l.text}</li>)}</ul><p className="text-xs opacity-75">Day {q.data.day}. {String(q.data.meta.note)}</p></>}</Panel>;
}

/** Fleet Health: Anomaly Radar (ranking) and discovered Fault Modes. */
export function AnomalyRadar() {
  const fleet = useQuery({ queryKey: ["fleet"], queryFn: () => api("/api/fleet", FleetSchema) });
  const fm = useQuery({ queryKey: ["faultmodes"], queryFn: () => api("/api/fleet/fault-modes", FaultModesSchema), retry: false });
  const rows = (fleet.data ?? []).filter((e) => e.health).map((e) => ({ id: e.id, serial: e.serial, ratio: e.health!.anomaly_score / Math.max(e.health!.anomaly_threshold, 1e-9), flagged: e.health!.anomaly, health: e.health!.health_pct })).sort((a, b) => b.ratio - a.ratio).slice(0, 10);
  const modeOf = new Map((fm.data?.engines ?? []).map((e) => [e.id, e.mode]));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Engines to look at first" help={<>Engines ranked by how <Term k="anomaly">unusual their sensor readings</Term> are compared with their alarm line. On the practice fleet the false-alarm rate is above its 5% target, so use this as a ranking, not a verdict.</>}>
        <DataTable rows={rows} rowKey={(r) => r.id} empty="No health scores yet" cols={[{ key: "s", header: "Engine", cell: (r) => r.serial }, { key: "r", header: "Reading vs alarm line", cell: (r) => <span aria-label={`${r.ratio.toFixed(2)} times the threshold`}>{r.ratio.toFixed(2)}x</span>, sort: (r) => r.ratio },
          { key: "f", header: "Status", cell: (r) => r.flagged ? <Badge tone="warn">unusual readings</Badge> : <Badge>normal</Badge> }, { key: "h", header: "Health", cell: (r) => `${r.health.toFixed(0)}%`, sort: (r) => r.health }, { key: "m", header: "Wear pattern", cell: (r) => modeOf.get(r.id) ?? "n/a" }]} /></Panel>
      <Panel title="Wear patterns" help="Engines grouped by the way their sensor readings differ from normal. The computer found the groups by itself; nobody labelled them.">{!fm.data ? <Skeleton className="h-24" /> : <>
        <p>{fm.data.meta.k === 1 ? "No distinct wear patterns were found: all engines differ from normal in much the same way." : <>{String(fm.data.meta.k)} distinct wear patterns found (<Term k="silhouette">group separation</Term> {Number(fm.data.meta.silhouette).toFixed(2)}{fm.data.meta.stability ? `, repeatability ${Number(fm.data.meta.stability).toFixed(2)}` : ""}).</>}</p>
        {fm.data.meta.separates_degradation_only === true && <p role="note"><Badge tone="warn">read with care</Badge> At least one group is simply engines that still look healthy, so these groups mostly separate healthy engines from worn ones. That is not evidence of different kinds of fault.</p>}
        <ul className="grid gap-1">{fm.data.modes.map((m) => <li key={m.mode}><b>Pattern {m.mode}</b>{m.near_baseline ? " (close to normal)" : ""} ({m.size} engines). Sensors that stand out, as distance from normal: {m.top_channels.map((c) => `${c.channel} ${c.z > 0 ? "+" : ""}${c.z.toFixed(1)}`).join(", ")}</li>)}</ul><p className="text-xs opacity-75">{String(fm.data.meta.note)}</p></>}</Panel>
    </div>
  );
}

/** Trigger Engine: Order Window Timeline + Offline RL reorder policy. */
export function OrderWindow() {
  const q = useQuery({ queryKey: ["orders"], queryFn: () => api("/api/orders", OrdersSchema) });
  const rl = useQuery({ queryKey: ["rl"], queryFn: () => api("/api/orders/rl-policy", RlSchema) });
  const recs = (q.data ?? []).filter((o) => o.status === "pending").sort((a, b) => b.p_aog_now - a.p_aog_now).slice(0, 6); const W = 560, row = 30, max = Math.max(1, ...recs.map((o) => o.rul_hi));
  const x = (v: number) => 120 + (Math.max(0, v) / max) * (W - 130); const m = rl.data?.meta as Record<string, number | boolean | string> | undefined;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Order window" help={<>Each bar shows the days in which an order can still be placed and arrive in time: from the <Term k="rul">life left</Term> minus a slow delivery, to the life left minus a fast one. The dark tick marks our suggested wait.</>}>
        {!recs.length ? <p>No pending recommendations.</p> : <svg viewBox={`0 0 ${W} ${recs.length * row + 18}`} className="w-full" role="img" aria-label={`Order windows for ${recs.length} pending recommendations`}>
          {recs.map((o, i) => { const a = Math.max(o.rul_mean - o.lead_p90, 0), b = Math.max(o.rul_mean - o.lead_p10, 0); return <g key={o.id} transform={`translate(0,${i * row + 4})`}><text x="0" y="15" fontSize="11" fill="currentColor">{o.part_no}</text>
            <rect x={x(a)} y="4" width={Math.max(x(b) - x(a), 3)} height="16" rx="4" fill="#f08a24" fillOpacity="0.75"><title>{`Order between day ${a.toFixed(0)} and ${b.toFixed(0)}; chance of a grounded aircraft now ${pct(o.p_aog_now)}`}</title></rect>
            <line x1={x(o.wait_days)} x2={x(o.wait_days)} y1="1" y2="24" stroke="currentColor" strokeWidth="2" /></g>; })}
          <text x={W - 4} y={recs.length * row + 14} fontSize="10" textAnchor="end" fill="currentColor">days from today</text></svg>}</Panel>
      <Panel title="Learned reorder policy vs a simple rule" help={<>A <Term k="rl">policy the computer learned</Term> by practising in a simulation, compared with a classic <Term k="basestock">simple reorder rule</Term>.</>}>{!rl.data ? <Skeleton className="h-24" /> : <>
        <p>{m?.rl_beats_tuned ? "The learned policy beat a carefully tuned simple rule in simulation." : "The learned policy does NOT beat a carefully tuned simple rule in simulation, so follow the simple-rule column."} Simulated score: learned {Number(m?.return_rl).toFixed(1)}, simple rule {Number(m?.return_sS_tuned).toFixed(1)} (higher is better). The computer's own estimate of how well the learned policy would do was off by {Number(m?.fqe_error).toFixed(0)}, so do not rely on it.</p>
        <DataTable rows={rl.data.parts.slice(0, 8)} rowKey={(r) => r.part_id} cols={[{ key: "p", header: "Part", cell: (r) => r.part_no }, { key: "o", header: "In stock / on order", cell: (r) => `${r.on_hand} / ${r.on_order}` }, { key: "d", header: "Used per week", cell: (r) => r.weekly_demand.toFixed(2) }, { key: "r", header: "Learned policy orders", cell: (r) => r.rl_order }, { key: "b", header: "Simple rule orders", cell: (r) => r.base_stock_order }]} /></>}</Panel>
    </div>
  );
}

/** Lead Time: drift, expedite success, monsoon effect. */
export function LeadExtras() {
  const err = useErr(); const [sid, setSid] = useState("1"); const [pid, setPid] = useState("1"); const [need, setNeed] = useState("14");
  const drift = useQuery({ queryKey: ["leaddrift"], queryFn: () => api("/api/lead/drift", LeadDriftSchema) }); const se = useQuery({ queryKey: ["season"], queryFn: () => api("/api/lead/seasonality", SeasonSchema) });
  const ex = useMutation({ mutationFn: () => api(`/api/lead/expedite/${sid}/${pid}?need_in_days=${need}`, ExpediteSchema), onError: err });
  const cov = ex.data?.meta.air_p10_p90_coverage_recent;
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Panel title="Is delivery time changing?" help={<>Checks whether suppliers now deliver noticeably faster or slower than they used to. The <Term k="psi">change score</Term> measures how big the shift is.</>}>{!drift.data ? <Skeleton className="h-24" /> : <><p>{String(drift.data.meta.n_flagged)} of {String(drift.data.meta.n_tested)} suppliers are taking noticeably longer or shorter than before. {String(drift.data.meta.rule)}</p>
        <DataTable rows={drift.data.suppliers.slice(0, 5)} rowKey={(s) => s.feature} cols={[{ key: "s", header: "Supplier", cell: (s) => s.feature }, { key: "p", header: "Change score", cell: (s) => s.psi === null ? "n/a" : s.psi.toFixed(2) }, { key: "m", header: "Actual ÷ promised, before to after", cell: (s) => `${s.mean_before.toFixed(2)} to ${s.mean_after.toFixed(2)}` }, { key: "d", header: "Changed?", cell: (s) => s.drift ? <Badge tone="bad">yes</Badge> : <Badge>no</Badge> }]} /></>}</Panel>
      <Panel title="Can air freight rescue it?" help="If a part is running late, how likely is it that switching to air freight gets it here in time?"><SupplierSelect label="Supplier" value={sid} onChange={setSid} /><PartSelect label="Part" value={pid} onChange={setPid} /><Field label="Needed within (days)" value={need} onChange={setNeed} />
        <Button className="justify-self-start" disabled={ex.isPending} onClick={() => ex.mutate()}>Check air freight</Button>
        {ex.data && <><p>Switching from {ex.data.usual_mode} to air freight: the typical delivery drops from {ex.data.usual.p50.toFixed(0)} to {ex.data.air.p50.toFixed(0)} days (about {ex.data.expedite_gain_days.toFixed(0)} days saved). Chance air freight arrives within {ex.data.need_in_days} days: <b>{pct(ex.data.success_probability)}</b>.</p>
          {typeof cov === "number" && <p className="text-xs opacity-80">Caution: on recent air shipments our likely range held only {pct(cov)} of the time (it should hold 80%){cov < 0.7 ? ", so this chance is probably too confident" : ""}.</p>}</>}</Panel>
      <Panel title="Monsoon and cyclone season" help="Do deliveries run later in the wet season (October to December)?">{!se.data ? <Skeleton className="h-24" /> : <><p>{se.data.meta.any_significant ? "A noticeable October to December effect was found for at least one shipping method." : "No noticeable October to December lateness effect for any shipping method, so no seasonal adjustment is applied."}</p>
        <DataTable rows={Object.entries(se.data.modes).map(([m, v]) => ({ m, ...v }))} rowKey={(r) => r.m} cols={[{ key: "m", header: "Shipped by", cell: (r) => r.m }, { key: "a", header: "Late in Oct to Dec", cell: (r) => r.late_monsoon === undefined ? "n/a" : pct(r.late_monsoon) }, { key: "b", header: "Late otherwise", cell: (r) => r.late_other === undefined ? "n/a" : pct(r.late_other) }, { key: "p", header: "Could be chance? (p-value)", cell: (r) => r.p_value === null ? "n/a" : r.p_value.toFixed(2) }]} /><p className="text-xs opacity-75">Dates in this practice data are artificial (day 0 = 1 January). A small p-value (below 0.05) means the difference is unlikely to be chance.</p></>}</Panel>
    </div>
  );
}

/** Inventory: repair vs buy and rotable transfer. */
export function InventoryExtras() {
  const err = useErr(); const [pid, setPid] = useState("1"); const [sid, setSid] = useState("1"); const [need, setNeed] = useState("30");
  const rv = useMutation({ mutationFn: () => api("/api/inventory/repair-vs-buy", RepairSchema, j({ part_id: Number(pid), supplier_id: Number(sid), need_in_days: Number(need) })), onError: err });
  const tr = useQuery({ queryKey: ["transfer"], queryFn: () => api("/api/inventory/rotable-transfer", TransferSchema) }); const m = tr.data?.meta as Record<string, number | boolean | string> | undefined;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Repair or buy new?" help="For a repairable part, compare sending it for repair with buying a replacement."><div className="grid grid-cols-3 gap-2"><PartSelect label="Repairable part" rotableOnly value={pid} onChange={setPid} /><SupplierSelect label="Supplier" value={sid} onChange={setSid} /><Field label="Needed within (days)" value={need} onChange={setNeed} /></div>
        <Button className="justify-self-start" disabled={rv.isPending} onClick={() => rv.mutate()}>Compare</Button>
        {rv.data && <><p>Recommended: <b>{rv.data.recommended}</b>.</p><DataTable rows={rv.data.options} rowKey={(o) => o.option} cols={[{ key: "o", header: "Option", cell: (o) => o.option }, { key: "p", header: "Price", cell: (o) => money(o.price) }, { key: "m", header: "Typical days", cell: (o) => o.median_days.toFixed(0) }, { key: "l", header: "Chance of being late", cell: (o) => pct(o.p_late) }, { key: "e", header: "Expected cost", cell: (o) => money(o.expected_cost) }]} /><p className="text-xs opacity-75">{rv.data.meta.note}</p></>}</Panel>
      <Panel title="Forecasting repairable parts" help={<>Repairable parts are used rarely, so there is little history. Can learning from everyday <Term k="rotable">consumable parts</Term> help?</>}>{!tr.data ? <Skeleton className="h-24" /> : <><p>{m?.transfer_helps ? "A forecast first trained on everyday parts, then adjusted for repairable ones, beat one trained from scratch." : <>Learning from everyday parts did NOT help: the best method was &quot;{String(m?.best)}&quot; (<Term k="deviance">forecast error</Term> {Number(m?.pdev_finetuned).toFixed(2)} when adjusted, against {Number(m?.pdev_scratch).toFixed(2)} from scratch), so removals are forecast with the simple baseline.</>}</p>
        <DataTable rows={tr.data.parts.slice(0, 6)} rowKey={(r) => r.part_id} cols={[{ key: "p", header: "Repairable part", cell: (r) => r.part_no }, { key: "r", header: "Last 4 weeks", cell: (r) => r.removals_recent_4w }, { key: "f", header: "Next 4 weeks", cell: (r) => r.forecast_removals_4w.toFixed(1), sort: (r) => r.forecast_removals_4w }, { key: "m", header: "Forecast method", cell: (r) => r.model }]} /></>}</Panel>
    </div>
  );
}

/** Price: Buy/Hold/Hedge and INR/USD exposure. */
export function PriceExtras() {
  const err = useErr(); const [pid, setPid] = useState("1");
  const fx = useQuery({ queryKey: ["fx"], queryFn: () => api("/api/fx/exposure", FxSchema), retry: false });
  const dec = useMutation({ mutationFn: () => api(`/api/price/decision/${pid}`, DecisionSchema), onError: err });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Panel title="Buy now, wait or hedge?" help="Hedging means locking in a price in advance so a later rise does not hurt."><PartSelect label="Part" value={pid} onChange={setPid} /><Button className="justify-self-start" disabled={dec.isPending} onClick={() => dec.mutate()}>Suggest an option</Button>
        {dec.data && <><p>Recommended: <b>{dec.data.recommended.replace(/_/g, " ")}</b>. {dec.data.meta.note}</p><DataTable rows={dec.data.options} rowKey={(o) => o.option} cols={[{ key: "o", header: "Option", cell: (o) => o.option.replace(/_/g, " ") }, { key: "e", header: "Expected cost", cell: (o) => money(o.expected_cost) }]} /></>}</Panel>
      <Panel title="Currency risk (rupee vs dollar)" help="Some suppliers invoice in US dollars, so a weaker rupee makes open orders cost more.">{!fx.data ? <Skeleton className="h-24" /> : <><p>Rate {fx.data.rate.toFixed(2)} INR per USD. Open foreign-invoiced orders: {money(fx.data.open_foreign_inr)} INR (about {money(fx.data.open_foreign_usd)} USD).</p>
        <Sparkline values={fx.data.history} label="INR per USD, last 120 days" w={260} h={40} />{fx.data.var && <p>In {pct(fx.data.var.level)} of cases, currency moves over the next {fx.data.var.horizon_days} days cost us no more than <b>{money(fx.data.var.var_inr)} INR</b> (outcomes range from {money(fx.data.var.p05)} to {money(fx.data.var.p95)} INR).</p>}
        <p className="text-xs opacity-75">{String(fx.data.meta.assumption)}</p></>}</Panel>
    </div>
  );
}

/** Tender: Negotiation Brief. */
export function NegotiationBrief() {
  const err = useErr(); const [sid, setSid] = useState("1"); const [pid, setPid] = useState("1"); const [offer, setOffer] = useState("");
  const nb = useMutation({ mutationFn: () => api("/api/negotiation/brief", NegoSchema, j({ supplier_id: Number(sid), part_id: Number(pid), offer_price: offer ? Number(offer) : undefined })), onError: err });
  return <RoleGate perm="rfq:write"><Panel title="Negotiation brief" help="Talking points for a conversation with a supplier, based on our data about them."><div className="grid grid-cols-3 gap-2"><SupplierSelect label="Supplier" value={sid} onChange={setSid} /><PartSelect label="Part" value={pid} onChange={setPid} /><Field label="Their offer (optional)" value={offer} onChange={setOffer} /></div>
    <Button className="justify-self-start" disabled={nb.isPending} onClick={() => nb.mutate()}>Prepare brief</Button>{nb.data && <><ul className="grid gap-1">{nb.data.lines.map((l, i) => <li key={i}>{l}</li>)}</ul><p className="font-semibold">Points in your favour</p><ul className="list-disc pl-5">{nb.data.leverage.map((l, i) => <li key={i}>{l}</li>)}</ul><p className="text-xs opacity-75">{nb.data.meta.note}</p></>}</Panel></RoleGate>;
}

/** Supplier 360: suppliers that behave alike (learned embeddings). */
export function SimilarSuppliers() {
  const err = useErr(); const [sid, setSid] = useState("1");
  const sim = useMutation({ mutationFn: () => api(`/api/suppliers/${sid}/similar`, SimilarSchema), onError: err });
  const m = sim.data?.meta;
  return <Panel title="Suppliers that behave alike" help={<>Suppliers whose delivery patterns look similar, <Term k="embed">found by the computer</Term>. Useful when you need an alternative.</>}><SupplierSelect label="Supplier" value={sid} onChange={setSid} /><Button className="justify-self-start" disabled={sim.isPending} onClick={() => sim.mutate()}>Find similar</Button>
    {sim.data && <><DataTable rows={sim.data.similar} rowKey={(s) => s.id} cols={[{ key: "c", header: "Supplier", cell: (s) => s.code }, { key: "r", header: "Region", cell: (s) => s.region }, { key: "t", header: "Tier", cell: (s) => s.tier }, { key: "s", header: "How alike", cell: (s) => s.similarity.toFixed(2), sort: (s) => s.similarity }]} />
      <p className="text-xs opacity-75">{m?.note} In a test where the model had to recognise a supplier from its later delivery behaviour, it was right {typeof m?.id_top1 === "number" ? pct(m.id_top1) : "n/a"} of the time (guessing would be right {typeof m?.chance_top1 === "number" ? pct(m.chance_top1) : "n/a"}), so treat matches as hints.</p></>}</Panel>;
}
