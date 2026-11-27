"use client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { GlassCard } from "@/components/ui/glass-card";
import { RoleGate } from "./role-gate";
import { HorizonRibbon } from "./horizon-ribbon";
import type { Order } from "@/lib/schemas";

export type Decision = "approve" | "defer" | "reject" | "split";
/** One Order-Now recommendation with its Horizon Ribbon and role-gated decision buttons. @param onDecide called with the chosen action */
export function OrderCard({ order: o, onDecide, onOpenPart, busy }: { order: Order; onDecide: (id: number, a: Decision) => void; onOpenPart?: (partId: number) => void; busy?: boolean }) {
  const now = o.wait_days === 0;
  const open = o.status === "pending" || o.status === "deferred";
  return (
    <GlassCard className="scrim grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><button className="font-semibold underline-offset-2 hover:underline" onClick={() => onOpenPart?.(o.part_id)}>{o.part_no}</button>
          <span className="ml-2 text-sm opacity-70">{o.family} · {o.serial} · {o.supplier}</span></div>
        <div className="flex gap-2"><Badge tone={now ? "bad" : "info"}>{now ? "Order today" : `Can wait ${o.wait_days} days`}</Badge><Badge tone={o.p_aog_now > 0.5 ? "bad" : o.p_aog_now > 0.2 ? "warn" : "ok"}>{(o.p_aog_now * 100).toFixed(0)}% chance it grounds an aircraft</Badge><Badge>{o.status}</Badge></div>
      </div>
      <HorizonRibbon value={{ rulLo: o.rul_lo, rulMean: o.rul_mean, rulHi: o.rul_hi, leadP10: o.lead_p10, leadP50: o.lead_p50, leadP90: o.lead_p90, waitDays: o.wait_days }} />
      {open && (
        <RoleGate perm="orders:decide">
          <div className="flex flex-wrap gap-2">
            <Button size="sm" disabled={busy} onClick={() => onDecide(o.id, "approve")}>Approve order</Button>
            <Button size="sm" variant="glass" disabled={busy || o.qty < 2} onClick={() => onDecide(o.id, "split")}>Split order</Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => onDecide(o.id, "defer")}>Decide later</Button>
            <Button size="sm" variant="danger" disabled={busy} onClick={() => onDecide(o.id, "reject")}>Don’t order</Button>
          </div>
        </RoleGate>
      )}
    </GlassCard>
  );
}
