"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { api } from "@/lib/api";
import { CostPrefSchema, EngineDetailSchema, FleetSchema, LeadSchema, ModelsSchema, OrdersSchema, SupplierDetailSchema, SuppliersSchema, AirlineFleetSchema } from "@/lib/schemas";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { GlassCard } from "@/components/ui/glass-card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useToasts } from "@/components/ui/toast";
import { RoleGate } from "./role-gate";
import { Sparkline } from "./sparkline";
import { SurvivalCurve } from "./survival-curve";

const pct = (x: number) => `${(x * 100).toFixed(0)}%`;

export function FleetHealth({ onOpen }: { onOpen?: (id: number) => void }) {
  const air = useQuery({ queryKey: ["airline-fleet"], queryFn: () => api("/api/airline/fleet", AirlineFleetSchema), retry: false });
  const seat = new Map((air.data?.aircraft ?? []).flatMap((a) => a.engines.map((e) => [e.engine_id, `${a.tail} · ${a.type_code} · engine ${e.position}`] as const)));
  const q = useQuery({ queryKey: ["fleet"], queryFn: () => api("/api/fleet", FleetSchema) });
  if (q.isLoading) return <Skeleton className="h-48" />;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {(q.data ?? []).sort((a, b) => (a.rul?.mean ?? 1e9) - (b.rul?.mean ?? 1e9)).map((e) => (
        <GlassCard key={e.id} className="scrim grid gap-2"><div className="flex justify-between gap-2"><span className="grid"><b>{e.serial}</b>{seat.get(e.id) && <span className="text-xs font-normal text-sky-800">{seat.get(e.id)}</span>}</span><Badge>{e.family}</Badge></div>
          <p className="font-display text-3xl font-bold tabular-nums">{e.rul ? Math.round(e.rul.mean) : "—"}<span className="text-sm font-normal"> flights left</span></p>
          <p className="text-xs opacity-70">{e.rul ? `Likely between ${Math.round(e.rul.lo)} and ${Math.round(e.rul.hi)} (8 in 10 chance)` : "not scored yet"} · flight {e.cycle}</p>
          {e.health && <div className="grid gap-1 text-xs"><div className="flex items-center justify-between"><span>Health {e.health.health_pct.toFixed(0)}%</span>{e.health.anomaly ? <Badge tone="warn">anomaly</Badge> : <Badge>normal</Badge>}</div>
            <div className="h-1.5 rounded-full bg-current/15" role="img" aria-label={`Health score ${e.health.health_pct.toFixed(0)} percent`}><div className="h-full rounded-full bg-current" style={{ width: `${Math.max(2, e.health.health_pct)}%` }} /></div>
            <span className="opacity-70">Operating pattern {e.health.regime + 1} · {e.health.surv_median_cycles ? `even odds it lasts about ${e.health.surv_median_cycles} more flights` : "more likely than not to last the next 150 flights"}</span></div>}
          <div className="flex gap-1">{e.tags.map((t, i) => <Badge key={i} tone="info">{t.tag}</Badge>)}</div>
          {onOpen && <Button size="sm" variant="glass" onClick={() => onOpen(e.id)}>Open in Prognostics Lab</Button>}</GlassCard>
      ))}
      {q.data?.length === 0 && <p>No active engines yet. Start the generator.</p>}
    </div>
  );
}

export function PrognosticsLab() {
  const fleet = useQuery({ queryKey: ["fleet"], queryFn: () => api("/api/fleet", FleetSchema) });
  const [sel, setSel] = useState<number | null>(null); const qc = useQueryClient(); const push = useToasts((s) => s.push);
  const id = sel ?? fleet.data?.[0]?.id ?? null;
  const d = useQuery({ queryKey: ["engine", id], queryFn: () => api(`/api/fleet/${id}`, EngineDetailSchema), enabled: id !== null });
  const tag = useMutation({ mutationFn: (t: string) => api(`/api/fleet/${id}/tag`, z.object({}).passthrough(), { method: "POST", body: JSON.stringify({ tag: t }) }),
    onSuccess: () => { push("Engine tagged"); void qc.invalidateQueries({ queryKey: ["engine", id] }); } });
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap gap-2">{(fleet.data ?? []).map((e) => <Button key={e.id} size="sm" variant={e.id === id ? "solid" : "glass"} onClick={() => setSel(e.id)}>{e.serial}</Button>)}</div>
      {d.data && (<GlassCard className="scrim grid gap-3">
        <h2 className="font-display text-2xl font-bold">{d.data.engine.serial} · {d.data.engine.family}</h2>
        <div className="grid gap-3 sm:grid-cols-2"><div><p className="text-sm font-semibold">Flights left, over time</p><Sparkline values={d.data.rul_history.map((h) => h.mean)} label="Flights-left history" w={260} h={48} /></div>
          {(["s2", "s3", "s4", "s7"] as const).map((k) => <div key={k}><p className="text-sm font-semibold">Sensor {k}</p><Sparkline values={d.data.sensors.map((s) => s[k])} label={`sensor ${k}`} w={260} h={32} /></div>)}</div>
        {d.data.health && <div className="grid gap-3 sm:grid-cols-2"><div><p className="text-sm font-semibold">Chance the engine is still running</p><SurvivalCurve S={d.data.health.survival.S} binCycles={d.data.health.survival.bin_cycles} />
          <p className="text-xs opacity-70">{d.data.health.surv_median_cycles ? `Even odds it lasts about ${d.data.health.surv_median_cycles} more flights.` : "Stays above 50% across the horizon."}</p></div>
          <div><p className="text-sm font-semibold">Health over time · operating pattern {d.data.health.regime + 1}</p><Sparkline values={d.data.health_history.map((h) => h.health_pct)} label="health history" w={260} h={48} />
          <p className="text-xs opacity-70">Unusual-behaviour score {d.data.health.anomaly_score.toFixed(2)} (flagged above {d.data.health.anomaly_threshold.toFixed(2)}): {d.data.health.anomaly ? "flagged for a look" : "normal"}</p></div></div>}
        <RoleGate perm="fleet:write"><div className="flex gap-2">{["shop_visit", "borescope", "hold"].map((t) => <Button key={t} size="sm" variant="glass" disabled={tag.isPending} onClick={() => tag.mutate(t)}>{t.replace("_", " ")}</Button>)}</div></RoleGate>
      </GlassCard>)}
      <ModelQuality />
    </div>
  );
}

/** Honest held-out metrics of the Phase-5 models, straight from the registry (nothing hand-typed). */
function ModelQuality() {
  const q = useQuery({ queryKey: ["models"], queryFn: () => api("/api/models", ModelsSchema) });
  const by = (n: string) => q.data?.find((m) => m.name === n && (m.stage === "production" || n === "rul_cv"))?.metrics as Record<string, any> | undefined;
  const h = by("health_suite"), cv = by("rul_cv"), t = by("trigger_gap");
  if (!h && !cv && !t) return null;
  const f = (x: unknown, n = 2) => (typeof x === "number" ? x.toFixed(n) : "—");
  return (
    <GlassCard className="scrim grid gap-2 text-sm"><h2 className="font-display text-lg font-bold">How reliable are the forecasts? (tested on unseen engines)</h2>
      {cv && <p>Best life-forecast method, picked by testing on engines it had not seen: <b>{String(cv.selected)}</b> ({Object.entries(cv.by_arch as Record<string, any>).map(([k, v]) => `${k} ${f(v.cv_rmse, 1)}`).join(" · ")} average error in flights).</p>}
      {h && <p>Unusual-behaviour detector: tells late-life engines from healthy ones with a score of {f(h.ae_auroc_late_vs_healthy)} (0.50 = a coin flip, 1.00 = perfect); false alarms on healthy engines {f((h.ae_fpr_healthy_test as number) * 100, 0)}% (target {f((h.ae_alpha as number) * 100, 0)}%: not met, small calibration set). Ranking of which engines fail first: {f(h.surv_c_index)} on {String(h.n_engines_test)} test engines (0.50 = a coin flip). {String(h.regimes_k)} operating patterns found.</p>}
      {t && <p>The "order now" warning should be too early only 1 time in 10. It held {f(t["cal_0.9"])} of the time before re-checking and {f(t["conf_cal_0.9"])} after (target 0.90) (n={String(t.conf_n_test)}).</p>}
      <p className="text-xs opacity-70">Numbers describe the generated world, not real aviation data.</p>
    </GlassCard>
  );
}

export function TriggerEngine() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push);
  const cp = useQuery({ queryKey: ["costpref"], queryFn: () => api("/api/orders/costpref", CostPrefSchema) });
  const orders = useQuery({ queryKey: ["orders"], queryFn: () => api("/api/orders?status=pending", OrdersSchema) });
  const [a, setA] = useState(""), [h, setH] = useState("");
  const save = useMutation({ mutationFn: () => api("/api/orders/costpref", CostPrefSchema, { method: "POST", body: JSON.stringify({ c_aog: Number(a || cp.data?.c_aog), c_hold: Number(h || cp.data?.c_hold) }) }),
    onSuccess: () => { push("Cost preference saved; rescoring"); void qc.invalidateQueries({ queryKey: ["costpref"] }); } });
  return (
    <div className="grid gap-4">
      <GlassCard className="scrim grid gap-3"><p>An order is triggered when the chance that the part arrives too late reaches the point where waiting costs more than holding stock: <b>holding cost ÷ (holding cost + cost of a grounding)</b>. Right now that point is <b className="font-mono">{cp.data?.tau.toFixed(4) ?? "—"}</b>.</p>
        <RoleGate perm="orders:decide" fallback={<p className="text-sm opacity-70">Only buyers and managers can change cost preference.</p>}>
          <div className="grid gap-3 sm:grid-cols-3"><Input label="Cost of one grounding (AOG)" type="number" placeholder={String(cp.data?.c_aog ?? "")} value={a} onChange={(e) => setA(e.target.value)} />
            <Input label="Holding cost per day" type="number" placeholder={String(cp.data?.c_hold ?? "")} value={h} onChange={(e) => setH(e.target.value)} />
            <Button className="self-end" disabled={save.isPending} onClick={() => save.mutate()}>Apply</Button></div></RoleGate></GlassCard>
      <DataTable rows={orders.data ?? []} rowKey={(o) => o.id} cols={[
        { key: "p", header: "Part", cell: (o) => o.part_no, sort: (o) => o.part_no }, { key: "e", header: "Engine", cell: (o) => o.serial },
        { key: "w", header: "Wait (days)", cell: (o) => o.wait_days, sort: (o) => o.wait_days }, { key: "g", header: "Safety gap (days; negative = already late)", cell: (o) => o.gap_quantile_days.toFixed(1), sort: (o) => o.gap_quantile_days },
        { key: "a", header: "Chance of grounding now", cell: (o) => pct(o.p_aog_now), sort: (o) => o.p_aog_now }]} />
    </div>
  );
}

export function LeadTime() {
  const q = useQuery({ queryKey: ["lead"], queryFn: () => api("/api/lead", LeadSchema) });
  if (!q.data) return <Skeleton className="h-48" />;
  return (
    <div className="grid gap-4">
      <DataTable rows={q.data.by_region} rowKey={(r) => r.region} cols={[{ key: "r", header: "Region", cell: (r) => r.region }, { key: "n", header: "Receipts", cell: (r) => r.n, sort: (r) => r.n },
        { key: "m", header: "Mean lead (d)", cell: (r) => r.mean_days.toFixed(1), sort: (r) => r.mean_days }, { key: "x", header: "Actual / promised", cell: (r) => r.ratio.toFixed(2), sort: (r) => r.ratio },
        { key: "d", header: "Delayed", cell: (r) => pct(r.delay_rate), sort: (r) => r.delay_rate }]} />
      <GlassCard className="scrim"><p className="mb-2 font-semibold">Delay causes</p><div className="flex flex-wrap gap-2">{q.data.causes.map((c) => <Badge key={c.cause} tone={c.cause === "none" ? "ok" : "warn"}>{c.cause}: {c.n}</Badge>)}</div></GlassCard>
      <GlassCard className="scrim"><p className="mb-2 font-semibold">In transit (day {q.data.day})</p>
        <DataTable rows={q.data.in_transit} rowKey={(r) => r.po_id} empty="Nothing in transit" cols={[{ key: "p", header: "PO", cell: (r) => r.po_id }, { key: "s", header: "Supplier", cell: (r) => r.supplier }, { key: "m", header: "Mode", cell: (r) => r.mode },
          { key: "d", header: "Due day", cell: (r) => r.promised_day, sort: (r) => r.promised_day }]} /></GlassCard>
    </div>
  );
}

export function Supplier360() {
  const list = useQuery({ queryKey: ["suppliers"], queryFn: () => api("/api/suppliers", SuppliersSchema) });
  const [sel, setSel] = useState<number | null>(null);
  const d = useQuery({ queryKey: ["supplier", sel], queryFn: () => api(`/api/suppliers/${sel}`, SupplierDetailSchema), enabled: sel !== null });
  const informative = (list.data ?? []).some((x) => x.reliability.informative);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <GlassCard className="scrim text-sm lg:col-span-2" role="status">{informative ? "Supplier on-time rates held up when tested on later deliveries, so the differences below are meaningful." : "Supplier on-time rates are NOT a reliable guide yet: on later deliveries they did no better than the overall average. Treat the differences below as rough estimates, not findings."}</GlassCard>
      <DataTable rows={list.data ?? []} rowKey={(s) => s.id} cols={[{ key: "c", header: "Supplier", cell: (s) => <button className="underline" onClick={() => setSel(s.id)}>{s.code}</button>, sort: (s) => s.code },
        { key: "r", header: "Region", cell: (s) => s.region }, { key: "o", header: informative ? "On-time (likely range)" : "On-time (rough estimate)", cell: (s) => `${pct(s.reliability.mean)} (${pct(s.reliability.lo)}–${pct(s.reliability.hi)})`, sort: (s) => s.reliability.mean },
        { key: "n", header: "n", cell: (s) => s.reliability.n, sort: (s) => s.reliability.n }]} />
      {d.data && <GlassCard className="scrim grid content-start gap-2"><h2 className="font-display text-2xl font-bold">{d.data.supplier.code}</h2>
        <p className="text-sm">{d.data.supplier.region} · tier {d.data.supplier.tier} · quoted lead {d.data.supplier.base_lead_days.toFixed(0)} d · {d.data.sdr_count} quality reports</p>
        <p className="text-xs opacity-70">Reliability differences between suppliers are within noise on current data (see Model Report); treat intervals, not point values.</p>
        <p className="font-semibold">Recent receipts</p><Sparkline values={d.data.receipts.map((r) => r.lead_days / Math.max(r.promised, 1)).reverse()} label="actual over promised lead" w={240} />
        <p className="font-semibold">Parts offered</p><ul className="text-sm">{d.data.parts.slice(0, 8).map((p) => <li key={p.id}>{p.part_no} · {p.unit_price.toFixed(0)}{p.shortlisted ? " ★" : ""}</li>)}</ul></GlassCard>}
    </div>
  );
}
