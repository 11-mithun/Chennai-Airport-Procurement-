"use client";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { PassportSchema } from "@/lib/schemas";
import { Sheet } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";

/** Part Passport: one part's identity, stock, offers with supplier reliability, open POs and live recommendations. @param partId null = closed */
export function PartPassport({ partId, onClose }: { partId: number | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ["passport", partId], queryFn: () => api(`/api/parts/${partId}/passport`, PassportSchema), enabled: partId !== null });
  const d = q.data;
  return (
    <Sheet open={partId !== null} onClose={onClose} title={d ? `Passport · ${d.part.part_no}` : "Part Passport"}>
      {q.isLoading && <div className="grid gap-3"><Skeleton className="h-8" /><Skeleton className="h-24" /></div>}
      {q.isError && <p role="alert">Could not load this part.</p>}
      {d && (
        <div className="grid gap-4 text-sm">
          <div className="flex flex-wrap gap-2"><Badge>{d.part.family}</Badge><Badge tone="warn">criticality {d.part.criticality}</Badge><Badge tone={d.part.is_rotable ? "info" : "neutral"}>{d.part.is_rotable ? "rotable" : "consumable"}</Badge><Badge>{d.part.source}</Badge></div>
          <p>On hand <b className="font-mono">{d.on_hand}</b> · unit cost <b className="font-mono">{d.part.unit_cost.toFixed(0)}</b> · {d.sdr_count} quality reports</p>
          <section><h3 className="font-semibold">Offers</h3><ul className="grid gap-1">{d.offers.map((o) => <li key={o.supplier_id} className="flex justify-between"><span>{o.code} · {o.region}</span><span className="font-mono">{o.unit_price.toFixed(0)} · on-time {(o.reliability.mean * 100).toFixed(0)}% ({(o.reliability.lo * 100).toFixed(0)}–{(o.reliability.hi * 100).toFixed(0)}, n={o.reliability.n})</span></li>)}</ul></section>
          <section><h3 className="font-semibold">Recent POs</h3>{d.pos.length === 0 ? <p className="opacity-60">none</p> : <ul>{d.pos.map((p) => <li key={p.id} className="flex justify-between"><span>PO {p.id} · {p.origin}</span><span className="font-mono">{p.qty}× · {p.status}</span></li>)}</ul>}</section>
          <section><h3 className="font-semibold">Live recommendations</h3>{d.recs.length === 0 ? <p className="opacity-60">none</p> : <ul>{d.recs.map((r) => <li key={r.id}>engine {r.engine_id} · {r.status}{r.p_aog_now !== null && ` · chance of grounding ${(r.p_aog_now * 100).toFixed(0)}%`}</li>)}</ul>}</section>
        </div>
      )}
    </Sheet>
  );
}
