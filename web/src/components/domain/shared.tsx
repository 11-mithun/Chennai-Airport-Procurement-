"use client";
import type { ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { GlassCard } from "@/components/ui/glass-card";
import { useToasts } from "@/components/ui/toast";

export const pct = (x: number, d = 0) => `${(x * 100).toFixed(d)}%`;
export const money = (x: number) => x.toLocaleString("en-IN", { maximumFractionDigits: 0 });
export const j = (b: unknown, method = "POST") => ({ method, body: JSON.stringify(b) });
/** Shows the server's plain-language error as a toast. */
export function useErr() { const push = useToasts((s) => s.push); return (e: unknown) => push(e instanceof ApiError ? e.message : "request failed", "bad"); }
/** A titled card used by the workspace pages. `tone` picks the thin colour bar on top: sky, emerald, amber, violet or rose. */
export function Panel({ title, help, tone = "sky", children }: { title: string; help?: ReactNode; tone?: "sky" | "emerald" | "amber" | "violet" | "rose"; children: ReactNode }) {
  const bar = { sky: "bg-sky-400", emerald: "bg-emerald-400", amber: "bg-amber-400", violet: "bg-violet-400", rose: "bg-rose-400" }[tone];
  return (
    <GlassCard className="scrim relative grid content-start gap-3 overflow-hidden text-sm">
      <span aria-hidden className={`absolute inset-x-0 top-0 h-1 ${bar}`} />
      <div><h2 className="font-display text-lg font-bold">{title}</h2>{help && <p className="text-xs opacity-75">{help}</p>}</div>{children}
    </GlassCard>
  );
}
export const PRIORITY_TONE = { high: "bad", normal: "info", low: "neutral" } as const;
