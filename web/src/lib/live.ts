import { create } from "zustand";
import { LiveEventSchema, type LiveEvent } from "./schemas";

export type LiveStatus = "connecting" | "open" | "closed";
export interface LiveState {
  status: LiveStatus; events: LiveEvent[]; lastId: number; day: number | null; riskIndex: number | null;
  apply: (e: LiveEvent) => void; setStatus: (s: LiveStatus) => void;
}
const RING = 100;

/** Pure reducer: how one server event changes the shared live state. */
export function reduceEvent(s: Pick<LiveState, "events" | "lastId" | "day" | "riskIndex">, e: LiveEvent) {
  if (e.id <= s.lastId) return s; // duplicate / replay after reconnect
  const p = e.payload as { day?: unknown; risk_index?: unknown };
  return {
    events: [e, ...s.events].slice(0, RING), lastId: e.id,
    day: typeof p.day === "number" ? p.day : s.day,
    riskIndex: e.type === "model.rescored" && typeof p.risk_index === "number" ? p.risk_index : s.riskIndex,
  };
}

export const useLive = create<LiveState>((set) => ({
  status: "connecting", events: [], lastId: 0, day: null, riskIndex: null,
  apply: (e) => set((s) => reduceEvent(s, e)),
  setStatus: (status) => set({ status }),
}));

/** Which cached queries a server event makes stale (every page is live). */
export function queryKeysFor(type: string): string[][] {
  const k = (...a: string[]) => a.map((x) => [x]);
  if (type === "sim.tick" || type === "model.rescored" || type === "sim.ready") return k("dashboard", "fleet", "orders", "lead", "pos");
  if (type === "order.decided" || type === "costpref.set") return k("orders", "pos", "dashboard", "parts");
  if (type === "receipt.logged") return k("lead", "pos", "suppliers", "parts");
  if (type === "inventory.moved") return k("parts", "passport");
  if (type === "network.labelled") return k("network", "hidden");
  if (type === "quality.reported") return k("quality");
  if (type === "fleet.tagged") return k("fleet");
  if (type === "supplier.shortlisted") return k("suppliers", "supplier");
  if (type.startsWith("model.")) return k("models", "orders");
  return [];
}

/** Opens the single EventSource; returns a disposer. */
export function connectLive(onEvent: (e: LiveEvent) => void, make: (u: string) => EventSource = (u) => new EventSource(u)): () => void {
  const es = make("/api/events/stream");
  const { setStatus, apply } = useLive.getState();
  es.onopen = () => setStatus("open");
  es.onerror = () => setStatus(es.readyState === 2 ? "closed" : "connecting");
  es.onmessage = (m) => {
    const parsed = LiveEventSchema.safeParse(JSON.parse(m.data as string));
    if (parsed.success) { apply(parsed.data); onEvent(parsed.data); }
  };
  return () => es.close();
}
