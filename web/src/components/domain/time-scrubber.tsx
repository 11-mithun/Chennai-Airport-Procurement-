"use client";
import { useQuery } from "@tanstack/react-query";
import { create } from "zustand";
import { api } from "@/lib/api";
import { eventIdAt, isLive } from "@/lib/scrub";
import { ReplaySchema } from "@/lib/schemas";
import { Button } from "@/components/ui/button";

export const useScrub = create<{ upto: number | null; set: (n: number | null) => void }>((s) => ({ upto: null, set: (upto) => s({ upto }) }));

/** Time Scrubber: replays the recorded event log up to a point (history only, no hypotheticals). Pages read `useScrub().upto` to show past state. */
export function TimeScrubber() {
  const { upto, set } = useScrub();
  const head = useQuery({ queryKey: ["replay", "head"], queryFn: () => api("/api/replay?upto=0", ReplaySchema), refetchInterval: 10_000 });
  const max = head.data?.max_event_id ?? 0;
  const at = useQuery({ queryKey: ["replay", upto], queryFn: () => api(`/api/replay?upto=${upto}`, ReplaySchema), enabled: upto !== null && max > 0 });
  const live = isLive(upto, max);
  return (
    <div className="glass flex flex-wrap items-center gap-3 rounded-full px-4 py-2 text-sm">
      <label htmlFor="scrub" className="font-semibold">Time</label>
      <input id="scrub" type="range" min={0} max={1000} value={live ? 1000 : Math.round((upto! / Math.max(1, max)) * 1000)} aria-valuetext={live ? "live" : `event ${upto}`}
        onChange={(e) => { const id = eventIdAt(Number(e.target.value) / 1000, max); set(id >= max ? null : id); }} className="w-40 accent-[var(--a2)]" />
      <span className="font-mono">{live ? "live" : at.data ? `day ${at.data.day} · ${at.data.pos_created} POs · ${at.data.decisions} decisions` : "…"}</span>
      {!live && <Button size="sm" variant="glass" onClick={() => set(null)}>Back to live</Button>}
    </div>
  );
}
