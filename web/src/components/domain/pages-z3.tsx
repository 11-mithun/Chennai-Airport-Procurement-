"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { NetworkExplorer, type GRisk } from "./network-graph";
import { z } from "zod";
import { api, ApiError } from "@/lib/api";
import { AdMatchSchema, DemandSchema, HiddenSchema, InterchangeSchema, NetworkSchema, QualityIndexSchema, RotablesSchema, SpofSchema } from "@/lib/schemas";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { GlassCard } from "@/components/ui/glass-card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs } from "@/components/ui/tabs";
import { useToasts } from "@/components/ui/toast";
import { RoleGate } from "./role-gate";
import { Sparkline } from "./sparkline";

const pct = (x: number, d = 0) => `${(x * 100).toFixed(d)}%`;
const post = (path: string, body: unknown) => api(path, z.object({}).passthrough(), { method: "POST", body: JSON.stringify(body) });

export function NetworkPage() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const router = useRouter();
  const net = useQuery({ queryKey: ["network"], queryFn: () => api("/api/network", NetworkSchema) });
  const hid = useQuery({ queryKey: ["hidden"], queryFn: () => api("/api/network/hidden", HiddenSchema) });
  const spof = useQuery({ queryKey: ["spof"], queryFn: () => api("/api/network/spof", SpofSchema) });
  const label = useMutation({
    mutationFn: (v: { parent_id: number; child_id: number; label: "confirmed" | "rejected" }) => post("/api/network/links/label", v),
    onSuccess: () => { push("Thanks, saved"); void qc.invalidateQueries({ queryKey: ["hidden"] }); void qc.invalidateQueries({ queryKey: ["network"] }); void qc.invalidateQueries({ queryKey: ["spof"] }); },
    onError: (e) => push(e instanceof ApiError ? e.message : "failed", "bad"),
  });
  const risk = useMemo(() => new Map((spof.data?.suppliers ?? []).map((s) => [s.id, s as GRisk])), [spof.data]);
  if (!net.data) return <Skeleton className="h-64" />;
  const explorer = <NetworkExplorer nodes={net.data.nodes} edges={net.data.edges} risk={risk} onOpenSupplier={() => router.push("/app/supplier-360")} />;
  const hidden = (
    <div className="grid gap-4"><p className="max-w-3xl text-[var(--muted)]">The system suggests supply links nobody has recorded. If you know a suggestion is real, confirm it. Your answers improve the next round of suggestions.</p>
      <DataTable rows={hid.data ?? []} rowKey={(h) => `${h.parent_id}-${h.child_id}`} empty="No suggestions yet. They appear once the models have been trained." cols={[
        { key: "p", header: "Supplier (upstream)", cell: (h) => h.parent }, { key: "c", header: "Supplies (downstream)", cell: (h) => h.child }, { key: "s", header: "How sure the system is", cell: (h) => pct(h.score), sort: (h) => h.score },
        { key: "a", header: "Is this link real?", cell: (h) => <RoleGate perm="suppliers:write"><span className="flex gap-2"><Button size="sm" disabled={label.isPending} onClick={() => label.mutate({ parent_id: h.parent_id, child_id: h.child_id, label: "confirmed" })}>Yes, confirm</Button>
          <Button size="sm" variant="glass" disabled={label.isPending} onClick={() => label.mutate({ parent_id: h.parent_id, child_id: h.child_id, label: "rejected" })}>No</Button></span></RoleGate> }]} /></div>
  );
  const sp = spof.data;
  const spofTab = !sp ? <Skeleton className="h-48" /> : (
    <div className="grid gap-4"><p className="max-w-3xl text-[var(--muted)]">A problem at one supplier can spread to the suppliers that rely on it. The spread rate (<b>{pct(sp.meta.transmission)}</b>) is learned from how often connected suppliers are late together ({sp.meta.edges_used} of {sp.meta.n_edges} links had enough history). {sp.meta.reliability_informative ? "" : "The base late-delivery chances are rough estimates, not proven predictions."}</p>
      <DataTable rows={sp.suppliers.slice(0, 15)} rowKey={(s) => s.id} cols={[{ key: "c", header: "Supplier", cell: (s) => s.code }, { key: "o", header: "Late on its own", cell: (s) => pct(s.own_risk), sort: (s) => s.own_risk },
        { key: "p", header: "Late including knock-on", cell: (s) => pct(s.propagated_risk), sort: (s) => s.propagated_risk }, { key: "x", header: "If it failed", cell: (s) => s.cut_vertex ? <Badge tone="bad">{s.stranded} others cut off</Badge> : <Badge>nobody cut off</Badge> }]} /></div>
  );
  return <Tabs tabs={[{ id: "explorer", label: "Supplier map", content: explorer }, { id: "hidden", label: "Possible hidden links", content: hidden }, { id: "spof", label: "Weak points", content: spofTab }]} />;
}

export function QualityPage() {
  const push = useToasts((s) => s.push); const [text, setText] = useState("");
  const qi = useQuery({ queryKey: ["qindex"], queryFn: () => api("/api/quality/index", QualityIndexSchema) });
  const reports = useQuery({ queryKey: ["qreports"], queryFn: () => api("/api/quality/reports", z.array(z.object({ id: z.number(), supplier: z.string(), part_no: z.string(), text: z.string(), predicted: z.string().optional(), confidence: z.number().optional() }))) });
  const ad = useMutation({ mutationFn: () => api("/api/quality/ad-match", AdMatchSchema, { method: "POST", body: JSON.stringify({ text, k: 5 }) }), onError: (e) => push(e instanceof ApiError ? e.message : "failed", "bad") });
  const classifier = (
    <DataTable rows={reports.data ?? []} rowKey={(r) => r.id} empty="No reports" cols={[{ key: "s", header: "Supplier", cell: (r) => r.supplier }, { key: "p", header: "Part", cell: (r) => r.part_no },
      { key: "t", header: "Report", cell: (r) => <span className="line-clamp-2 max-w-md">{r.text}</span> }, { key: "l", header: "Predicted", cell: (r) => r.predicted ? <Badge tone="info">{r.predicted} {r.confidence ? pct(r.confidence) : ""}</Badge> : "—" }]} />
  );
  const m = qi.data?.meta;
  const index = !qi.data ? <Skeleton className="h-48" /> : (
    <div className="grid gap-3"><GlassCard className="scrim text-sm" role="status">{m?.informative ? `Defect rates held up when tested on later deliveries: they beat the overall average rate by ${pct(m.skill_vs_global ?? 0)} (${m.n_suppliers} suppliers).` : "Defect rates did NOT beat the overall average rate on later deliveries, so the differences below are not findings."}</GlassCard>
      <DataTable rows={qi.data.suppliers.slice(0, 20)} rowKey={(s) => s.id} cols={[{ key: "c", header: "Supplier", cell: (s) => s.code }, { key: "r", header: "Reports / receipts", cell: (s) => `${s.reports} / ${s.receipts}` },
        { key: "q", header: "Defect score (likely range)", cell: (s) => `${s.rate.toFixed(2)} (${s.lo.toFixed(2)} to ${s.hi.toFixed(2)})`, sort: (s) => s.rate }, { key: "k", header: "Top class", cell: (s) => s.top_class ?? "—" }]} /></div>
  );
  const matcher = (
    <div className="grid gap-3"><label className="grid gap-1 text-sm font-semibold">Paste an airworthiness notice or service bulletin
      <textarea className="glass scrim min-h-28 rounded-xl p-3 font-normal" value={text} maxLength={1200} onChange={(e) => setText(e.target.value)} /></label>
      <Button className="justify-self-start" disabled={text.trim().length < 10 || ad.isPending} onClick={() => ad.mutate()}>Find affected parts</Button>
      {ad.data && <DataTable rows={ad.data.matches} rowKey={(r) => r.part_id} cols={[{ key: "p", header: "Part", cell: (r) => r.part_no }, { key: "f", header: "Family", cell: (r) => r.family }, { key: "s", header: "Match", cell: (r) => r.score.toFixed(2), sort: (r) => r.score }, { key: "o", header: "On hand", cell: (r) => r.on_hand, sort: (r) => r.on_hand }]} />}
      <p className="text-xs opacity-75">Matching is learned on generated notice wording; notices that name only a family are ambiguous by design.</p></div>
  );
  return <Tabs tabs={[{ id: "classifier", label: "Sort defect reports", content: classifier }, { id: "index", label: "Quality score", content: index }, { id: "ad", label: "Safety notices vs your stock", content: matcher }]} />;
}

export function InventoryPage() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push); const [pid, setPid] = useState<number | null>(null);
  const rot = useQuery({ queryKey: ["rotables"], queryFn: () => api("/api/inventory/rotables", RotablesSchema) });
  const dem = useQuery({ queryKey: ["demand"], queryFn: () => api("/api/inventory/demand", DemandSchema) });
  const ic = useQuery({ queryKey: ["ic", pid], queryFn: () => api(`/api/inventory/interchange/${pid}`, InterchangeSchema), enabled: pid !== null });
  const lab = useMutation({ mutationFn: (v: { part_b: number; label: string }) => post("/api/inventory/interchange/label", { part_a: pid, ...v }),
    onSuccess: () => { push("Saved"); void qc.invalidateQueries({ queryKey: ["ic", pid] }); }, onError: (e) => push(e instanceof ApiError ? e.message : "failed", "bad") });
  const move = useMutation({ mutationFn: (v: { part_id: number; kind: "issue" | "receive" }) => post("/api/inventory/move", { ...v, qty: 1 }),
    onSuccess: () => { push("Stock updated"); void qc.invalidateQueries({ queryKey: ["rotables"] }); void qc.invalidateQueries({ queryKey: ["ic"] }); }, onError: (e) => push(e instanceof ApiError ? e.message : "failed", "bad") });
  const rotTab = !rot.data ? <Skeleton className="h-48" /> : (
    <div className="grid gap-3"><GlassCard className="scrim text-sm">Spare pool sized for a {pct(rot.data.meta.service_level)} service level (from the cost of a grounding versus the cost of holding stock). {rot.data.meta.note}</GlassCard>
      <DataTable rows={rot.data.parts} rowKey={(p) => p.part_id} cols={[{ key: "p", header: "Part", cell: (p) => p.part_no }, { key: "m", header: "Mean turnaround (d)", cell: (p) => p.mean_turnaround_days.toFixed(0), sort: (p) => p.mean_turnaround_days },
        { key: "s", header: "Shop medians (d)", cell: (p) => Object.entries(p.shops).map(([k, v]) => `${k.replace("Shop ", "")}:${v.median.toFixed(0)}`).join("  ") },
        { key: "r", header: "Pool / on hand", cell: (p) => `${p.recommended_pool} / ${p.on_hand}`, sort: (p) => p.recommended_pool }, { key: "f", header: "Shortfall", cell: (p) => p.shortfall ? <Badge tone="warn">{p.shortfall}</Badge> : <Badge tone="ok">0</Badge>, sort: (p) => p.shortfall },
        { key: "a", header: "Stock", cell: (p) => <RoleGate perm="inventory:write"><span className="flex gap-1"><Button disabled={move.isPending} onClick={() => move.mutate({ part_id: p.part_id, kind: "receive" })}>Receive 1</Button><Button disabled={move.isPending} onClick={() => move.mutate({ part_id: p.part_id, kind: "issue" })}>Issue 1</Button></span></RoleGate> }]} /></div>
  );
  const dm = dem.data?.meta as Record<string, number | string> | undefined;
  const demTab = !dem.data ? <Skeleton className="h-48" /> : (
    <div className="grid gap-3">{dm?.pdev_nn !== undefined && <GlassCard className="scrim text-sm">Held-out Poisson deviance: neural forecaster {Number(dm.pdev_nn).toFixed(2)}, TSB {Number(dm.pdev_tsb).toFixed(2)}, mean {Number(dm.pdev_mean).toFixed(2)} (lower is better; {String(dm.n_test_windows)} windows, generated demand).</GlassCard>}
      <DataTable rows={dem.data.parts.slice(0, 25)} rowKey={(p) => p.part_id} cols={[{ key: "p", header: "Part", cell: (p) => p.part_no }, { key: "w", header: "Last 16 weeks", cell: (p) => <Sparkline values={p.weekly} label={`weekly demand ${p.part_no}`} w={110} h={26} /> },
        { key: "r", header: "Last 4 wks", cell: (p) => p.recent_4w, sort: (p) => p.recent_4w }, { key: "f", header: "Next 4 wks (low to high)", cell: (p) => `${p.forecast_4w.toFixed(1)} (${p.p10} to ${p.p90})`, sort: (p) => p.forecast_4w }, { key: "m", header: "Model", cell: (p) => p.model }]} /></div>
  );
  const icTab = (
    <div className="grid gap-3"><label className="grid gap-1 text-sm font-semibold">Part<select className="glass scrim rounded-xl p-2 font-normal w-full min-w-0" value={pid ?? ""} onChange={(e) => setPid(e.target.value ? Number(e.target.value) : null)}>
      <option value="">Choose a part</option>{(rot.data?.parts ?? []).concat().map((p) => <option key={p.part_id} value={p.part_id}>{p.part_no}</option>)}</select></label>
      {ic.data && <><p className="text-sm">Own stock {ic.data.own_on_hand}; with confirmed alternates {ic.data.cover_with_confirmed}.</p>
        <DataTable rows={ic.data.candidates} rowKey={(c) => c.part_id} empty="No candidates" cols={[{ key: "p", header: "Candidate", cell: (c) => c.part_no }, { key: "s", header: "Similarity", cell: (c) => c.similarity.toFixed(2), sort: (c) => c.similarity },
          { key: "o", header: "On hand", cell: (c) => c.on_hand }, { key: "l", header: "Decision", cell: (c) => <RoleGate perm="inventory:write"><span className="flex items-center gap-1">{c.label && <Badge tone="ok">{c.label}</Badge>}<Button disabled={lab.isPending} onClick={() => lab.mutate({ part_b: c.part_id, label: "confirmed" })}>Confirm</Button><Button disabled={lab.isPending} onClick={() => lab.mutate({ part_b: c.part_id, label: "rejected" })}>Reject</Button></span></RoleGate> }]} /></>}
      <p className="text-xs opacity-75">Candidates come from learned part embeddings within the same family; only a person can confirm interchangeability.</p></div>
  );
  return <Tabs tabs={[{ id: "rot", label: "Repair turnaround", content: rotTab }, { id: "dem", label: "Rarely used parts", content: demTab }, { id: "ic", label: "Alternative parts", content: icTab }]} />;
}
