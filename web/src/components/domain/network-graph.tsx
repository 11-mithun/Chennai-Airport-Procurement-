"use client";
import { motion, useReducedMotion } from "framer-motion";
import { useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";

export interface GNode { id: number; code: string; region: string; tier: number }
export interface GEdge { parent_id: number; child_id: number; kind: string }
export interface GRisk { own_risk: number; propagated_risk: number; cut_vertex: boolean; stranded: number; degree: number }

const W = 1000, PAD = 70, pct = (x: number) => `${Math.round(x * 100)}%`;
export const riskColor = (r: number) => (r < 0.15 ? "oklch(0.72 0.12 165)" : r < 0.3 ? "oklch(0.82 0.15 85)" : "oklch(0.68 0.19 35)");
const riskWord = (r: number) => (r < 0.15 ? "low" : r < 0.3 ? "medium" : "high");

/** Layered layout: suppliers that supply others sit on the left, the ones they supply to the right. Unconnected suppliers get their own labelled band. */
export function layoutGraph(nodes: GNode[], edges: GEdge[]) {
  const ids = new Set(nodes.map((n) => n.id)); const es = edges.filter((e) => ids.has(e.parent_id) && ids.has(e.child_id) && e.parent_id !== e.child_id);
  const connected = new Set<number>(); es.forEach((e) => { connected.add(e.parent_id); connected.add(e.child_id); });
  const depth = new Map<number, number>(); connected.forEach((i) => depth.set(i, 0));
  for (let pass = 0; pass < 8; pass++) { let ch = false; es.forEach((e) => { const d = (depth.get(e.parent_id) ?? 0) + 1; if (d > (depth.get(e.child_id) ?? 0) && d <= 6) { depth.set(e.child_id, d); ch = true; } }); if (!ch) break; }
  const layers: number[][] = []; [...connected].sort((a, b) => a - b).forEach((i) => { const d = depth.get(i) ?? 0; (layers[d] ??= []).push(i); });
  const L = layers.filter(Boolean); const idx = new Map<number, number>(); L.forEach((l) => l.forEach((i, k) => idx.set(i, k)));
  const nb = (i: number) => es.filter((e) => e.parent_id === i || e.child_id === i).map((e) => (e.parent_id === i ? e.child_id : e.parent_id));
  for (let s = 0; s < 4; s++) (s % 2 ? [...L].reverse() : L).forEach((l) => { const bc = new Map(l.map((i) => { const n = nb(i).map((j) => idx.get(j) ?? 0); return [i, n.length ? n.reduce((a, b) => a + b, 0) / n.length : idx.get(i) ?? 0] as const; })); l.sort((a, b) => bc.get(a)! - bc.get(b)!); l.forEach((i, k) => idx.set(i, k)); });
  const rows = Math.max(1, ...L.map((l) => l.length)); const gh = Math.max(380, rows * 38 + 40); const pos = new Map<number, { x: number; y: number }>();
  L.forEach((l, li) => l.forEach((i, k) => pos.set(i, { x: PAD + (L.length > 1 ? (li / (L.length - 1)) * (W - 2 * PAD) : (W - 2 * PAD) / 2), y: 50 + ((k + 0.5) / l.length) * (gh - 70) })));
  const iso = nodes.filter((n) => !connected.has(n.id)).sort((a, b) => a.code.localeCompare(b.code)); const per = Math.floor((W - 2 * PAD) / 86); const isoTop = gh + 36;
  iso.forEach((n, k) => pos.set(n.id, { x: PAD + (k % per) * 86 + 20, y: isoTop + 34 + Math.floor(k / per) * 46 }));
  const H = iso.length ? isoTop + 44 + Math.ceil(iso.length / per) * 46 + 10 : gh + 10;
  return { pos, es, H, gh, isoTop, isolated: iso.length, layers: L.length };
}

/** The labelled supplier map with details panel. Selection and hover dim everything except the supplier and its direct links. */
export function NetworkExplorer({ nodes, edges, risk, onOpenSupplier }: { nodes: GNode[]; edges: GEdge[]; risk: Map<number, GRisk>; onOpenSupplier?: (id: number) => void }) {
  const reduce = useReducedMotion(); const g = useMemo(() => layoutGraph(nodes, edges), [nodes, edges]); const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const [sel, setSel] = useState<number | null>(null); const [hov, setHov] = useState<number | null>(null); const [q, setQ] = useState(""); const [region, setRegion] = useState("");
  const [view, setView] = useState({ x: 0, y: 0, k: 1 }); const drag = useRef<{ x: number; y: number; vx: number; vy: number } | null>(null);
  const regions = useMemo(() => [...new Set(nodes.map((n) => n.region))].sort(), [nodes]); const focus = hov ?? sel;
  const near = useMemo(() => { const s = new Set<number>(); if (focus === null) return s; s.add(focus); g.es.forEach((e) => { if (e.parent_id === focus) s.add(e.child_id); if (e.child_id === focus) s.add(e.parent_id); }); return s; }, [focus, g.es]);
  const match = (n: GNode) => (!q || n.code.toLowerCase().includes(q.toLowerCase())) && (!region || n.region === region); const filtering = !!q || !!region;
  const dimNode = (n: GNode) => (focus !== null ? !near.has(n.id) : filtering ? !match(n) : false);
  const showAll = nodes.length <= 70; const top = [...risk.entries()].sort((a, b) => b[1].propagated_risk * (1 + b[1].stranded) - a[1].propagated_risk * (1 + a[1].stranded)).slice(0, 5);
  const s = sel === null ? null : byId.get(sel); const sr = sel === null ? undefined : risk.get(sel); const up = g.es.filter((e) => e.child_id === sel).map((e) => byId.get(e.parent_id)).filter(Boolean) as GNode[]; const down = g.es.filter((e) => e.parent_id === sel).map((e) => byId.get(e.child_id)).filter(Boolean) as GNode[];
  const zoom = (f: number) => setView((v) => { const k = Math.min(3, Math.max(1, v.k * f)); return { k, x: Math.min(Math.max(v.x, 0), W - W / k), y: Math.min(Math.max(v.y, 0), g.H - g.H / k) }; });
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
      <div className="grid gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <label className="grid gap-1 text-sm font-medium">Find a supplier<input className="rounded-xl border border-[var(--line)] bg-white px-3 py-2 font-normal" placeholder="Type a code, e.g. SUP-0012" value={q} onChange={(e) => setQ(e.target.value)} /></label>
          <label className="grid gap-1 text-sm font-medium">Region<select className="rounded-xl border border-[var(--line)] bg-white px-3 py-2 font-normal" value={region} onChange={(e) => setRegion(e.target.value)}><option value="">All regions</option>{regions.map((r) => <option key={r}>{r}</option>)}</select></label>
          <div className="ml-auto flex items-end gap-2" role="group" aria-label="Zoom"><Button size="sm" variant="glass" aria-label="Zoom in" onClick={() => zoom(1.4)}>+</Button><Button size="sm" variant="glass" aria-label="Zoom out" onClick={() => zoom(1 / 1.4)}>−</Button><Button size="sm" variant="glass" onClick={() => setView({ x: 0, y: 0, k: 1 })}>Reset view</Button></div>
        </div>
        <div className="overflow-hidden rounded-2xl border border-[var(--line)] bg-white shadow-sm">
          <svg viewBox={`${view.x} ${view.y} ${W / view.k} ${g.H / view.k}`} className="block w-full touch-none select-none" role="group" aria-label={`Supplier map: ${nodes.length} suppliers, ${g.es.length} supply links. Larger circles have a higher chance of delivering late; dashed red rings mark weak points.`}
            onPointerDown={(e) => { if ((e.target as Element).closest("[data-node]")) return; drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; (e.currentTarget as Element).setPointerCapture(e.pointerId); }}
            onPointerMove={(e) => { const d = drag.current; if (!d || view.k === 1) return; const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(); setView((v) => ({ ...v, x: Math.min(Math.max(d.vx - ((e.clientX - d.x) / r.width) * (W / v.k), 0), W - W / v.k), y: Math.min(Math.max(d.vy - ((e.clientY - d.y) / r.height) * (g.H / v.k), 0), g.H - g.H / v.k) })); }}
            onPointerUp={() => { drag.current = null; }} onClick={(e) => { if (!(e.target as Element).closest("[data-node]")) setSel(null); }}>
            <defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 8 4 0 8z" fill="oklch(0.55 0.02 255)" /></marker></defs>
            <text x={PAD} y="20" fontSize="12" fill="oklch(0.46 0.02 255)">◀ Upstream: supply other suppliers</text><text x={W - PAD} y="20" fontSize="12" textAnchor="end" fill="oklch(0.46 0.02 255)">Downstream: receive from others ▶</text>
            {g.es.map((e, i) => { const a = g.pos.get(e.parent_id), b = g.pos.get(e.child_id); if (!a || !b) return null; const hot = focus !== null && (e.parent_id === focus || e.child_id === focus); const dx = (b.x - a.x) / 2; const rb = 7 + (risk.get(e.child_id)?.propagated_risk ?? 0.1) * 16 + 4;  // stop the arrow at the circle's edge, not its centre
              return <path key={i} d={`M${a.x},${a.y} C${a.x + dx},${a.y} ${b.x - dx},${b.y} ${b.x - rb},${b.y}`} fill="none" stroke={hot ? "oklch(0.3 0.04 255)" : "oklch(0.7 0.015 255)"} strokeWidth={hot ? 2 : 1.1} strokeDasharray={e.kind === "confirmed" ? "5 4" : undefined} opacity={focus !== null && !hot ? 0.12 : filtering ? 0.35 : 0.8} markerEnd="url(#arr)" />; })}
            {g.isolated > 0 && <><line x1={PAD - 20} x2={W - PAD + 20} y1={g.isoTop} y2={g.isoTop} stroke="oklch(0.9 0.01 255)" /><text x={PAD - 20} y={g.isoTop + 18} fontSize="12" fontWeight="600" fill="oklch(0.35 0.03 255)">No known supply links ({g.isolated} suppliers)</text></>}
            {nodes.map((n) => { const p = g.pos.get(n.id); if (!p) return null; const r = risk.get(n.id); const rad = 7 + (r?.propagated_risk ?? 0.1) * 16; const dim = dimNode(n); const label = showAll || n.id === sel || n.id === hov || (r?.cut_vertex ?? false); const on = n.id === sel;
              return (
                <motion.g key={n.id} data-node role="button" tabIndex={0} aria-label={`${n.code}, ${n.region}, tier ${n.tier}${r ? `, ${riskWord(r.propagated_risk)} chance of late delivery` : ""}${r?.cut_vertex ? ", weak point" : ""}`} aria-pressed={on}
                  style={{ cursor: "pointer", outline: "none" }} initial={reduce ? false : { opacity: 0, scale: 0.6 }} animate={{ opacity: dim ? 0.2 : 1, scale: 1 }} transition={{ duration: 0.25 }} whileHover={reduce ? undefined : { scale: 1.12 }}
                  onMouseEnter={() => setHov(n.id)} onMouseLeave={() => setHov(null)} onFocus={() => setHov(n.id)} onBlur={() => setHov(null)} onClick={() => setSel(n.id === sel ? null : n.id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSel(n.id === sel ? null : n.id); } }}>
                  <title>{`${n.code} (${n.region}, tier ${n.tier})`}</title>
                  {on && <circle cx={p.x} cy={p.y} r={rad + 7} fill="none" stroke="oklch(0.3 0.04 255)" strokeWidth="2" />}
                  <circle cx={p.x} cy={p.y} r={rad} fill={riskColor(r?.propagated_risk ?? 0.1)} stroke={r?.cut_vertex ? "oklch(0.55 0.2 25)" : "white"} strokeWidth={r?.cut_vertex ? 3 : 1.5} strokeDasharray={r?.cut_vertex ? "4 2" : undefined} />
                  {label && <text x={p.x} y={p.y + rad + 12} fontSize="9.5" textAnchor="middle" fill="oklch(0.3 0.03 255)" style={{ paintOrder: "stroke", stroke: "white", strokeWidth: 3 }}>{n.code.replace("SUP-", "S-")}</text>}
                </motion.g>
              ); })}
          </svg>
        </div>
        <ul className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-[var(--muted)]" aria-label="Legend">
          <li className="flex items-center gap-2"><span aria-hidden className="inline-flex items-end gap-1"><i className="inline-block size-2.5 rounded-full bg-[oklch(0.72_0.12_165)]" /><i className="inline-block size-3.5 rounded-full bg-[oklch(0.82_0.15_85)]" /><i className="inline-block size-5 rounded-full bg-[oklch(0.68_0.19_35)]" /></span>Bigger and warmer = more likely to deliver late (including knock-on effects)</li>
          <li className="flex items-center gap-2"><span aria-hidden className="inline-block size-4 rounded-full border-[3px] border-dashed border-[oklch(0.55_0.2_25)]" />Weak point: many others depend on it</li>
          <li className="flex items-center gap-2"><span aria-hidden>→</span>supplies · <span aria-hidden>- - →</span>link confirmed by a person</li>
        </ul>
      </div>
      <aside aria-label="Selected supplier details" className="grid content-start gap-3 rounded-2xl border border-[var(--line)] bg-white p-5 shadow-sm" aria-live="polite">
        {s && sr ? (
          <motion.div key={s.id} className="grid gap-3 text-sm" initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>
            <div><p className="text-xl font-semibold">{s.code}</p><p className="text-[var(--muted)]">{s.region} · tier {s.tier}</p></div>
            <p>Chance of delivering late: <b>{pct(sr.own_risk)}</b> on its own, <b>{pct(sr.propagated_risk)}</b> once problems at its suppliers are counted ({riskWord(sr.propagated_risk)} risk).</p>
            <p><b>Gets parts from:</b> {up.length ? up.map((u) => u.code).join(", ") : "no known supplier"}</p><p><b>Supplies:</b> {down.length ? down.map((u) => u.code).join(", ") : "no known customer supplier"}</p>
            <p className={sr.cut_vertex ? "rounded-xl bg-[oklch(0.96_0.03_25)] p-3" : "text-[var(--muted)]"}>{sr.cut_vertex ? `Weak point: if this supplier failed, ${sr.stranded} other supplier${sr.stranded === 1 ? "" : "s"} would be cut off from supply.` : "Not a weak point: no other supplier would be cut off if it failed."}</p>
            <div className="flex gap-2">{onOpenSupplier && <Button size="sm" onClick={() => onOpenSupplier(s.id)}>Open supplier profile</Button>}<Button size="sm" variant="ghost" onClick={() => setSel(null)}>Clear</Button></div>
          </motion.div>
        ) : (
          <div className="grid gap-3 text-sm"><p className="text-base font-semibold">How to read this map</p>
            <p className="text-[var(--muted)]">Each circle is a supplier. Lines show who supplies whom, left to right. Click a supplier to see its details, or hover to highlight its links.</p>
            <p className="font-semibold">Biggest weak points</p>
            <ol className="grid gap-1.5">{top.map(([id, r]) => <li key={id}><button className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-black/5 active:scale-[0.99]" onClick={() => setSel(id)}><span>{byId.get(id)?.code}</span><span className="text-[var(--muted)]">{pct(r.propagated_risk)} late{r.cut_vertex ? ` · cuts off ${r.stranded}` : ""}</span></button></li>)}</ol></div>
        )}
      </aside>
    </div>
  );
}
