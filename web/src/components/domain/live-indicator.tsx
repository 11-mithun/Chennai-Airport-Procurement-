"use client";
import { useLive } from "@/lib/live";
import { Badge } from "@/components/ui/badge";
/** SSE connection state + virtual day + latest risk index. */
export function LiveIndicator() {
  const { status, day, riskIndex } = useLive();
  return (
    <div className="flex items-center gap-2 text-sm" role="status">
      <Badge tone={status === "open" ? "ok" : status === "connecting" ? "warn" : "bad"}>{status === "open" ? "live" : status}</Badge>
      {day !== null && <span className="font-mono">day {day}</span>}
      {riskIndex !== null && <span className="font-mono">risk {riskIndex.toFixed(1)}</span>}
    </div>
  );
}
