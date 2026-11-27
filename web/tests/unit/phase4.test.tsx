import { describe, expect, it } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { reduceEvent, queryKeysFor } from "@/lib/live";
import { ribbonGeometry } from "@/lib/ribbon";
import { pageCommands } from "@/lib/palette";
import { eventIdAt, isLive } from "@/lib/scrub";
import { Badge } from "@/components/ui/badge";
import { Tabs } from "@/components/ui/tabs";
import { DataTable } from "@/components/ui/data-table";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Sparkline } from "@/components/domain/sparkline";
import { HorizonRibbon } from "@/components/domain/horizon-ribbon";

const ev = (id: number, type = "sim.tick", payload = {}) => ({ id, type, actor: "g", entity: "w", source: "generator", payload });
import type { LiveState } from "@/lib/live";
const base: Pick<LiveState, "events" | "lastId" | "day" | "riskIndex"> = { events: [], lastId: 0, day: null, riskIndex: null };

describe("live store reducer", () => {
  it("applies in order, ignores duplicates, tracks day and risk", () => {
    let s = reduceEvent(base, ev(1, "sim.tick", { day: 5 })); s = reduceEvent(s, ev(2, "model.rescored", { risk_index: 12.5 }));
    expect(s.day).toBe(5); expect(s.riskIndex).toBe(12.5); expect(reduceEvent(s, ev(2))).toBe(s);
  });
  it("caps the ring at 100", () => { let s = base; for (let i = 1; i <= 130; i++) s = { ...s, ...reduceEvent(s, ev(i)) }; expect(s.events).toHaveLength(100); });
  it("maps events to stale queries", () => { expect(queryKeysFor("order.decided")).toContainEqual(["orders"]); expect(queryKeysFor("nothing")).toEqual([]); });
});
describe("ribbon geometry", () => {
  const i = { rulLo: 20, rulMean: 30, rulHi: 40, leadP10: 8, leadP50: 12, leadP90: 20, waitDays: 5 };
  it("computes slack and ordering", () => { const g = ribbonGeometry(i, 500); expect(g.slackDays).toBe(13); expect(g.arrival.xm).toBeLessThan(g.failure.xm); expect(g.tight).toBe(true); expect(ribbonGeometry({ ...i, waitDays: 0 }, 500).tight).toBe(false); });
  it("flags tight when arrival tail passes failure lower tail", () => expect(ribbonGeometry({ ...i, waitDays: 15 }, 500).tight).toBe(true));
  it("renders an accessible svg", () => { render(<HorizonRibbon value={i} />); expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(/slack 13 days/); });
});
describe("palette + scrubber", () => {
  it("filters pages", () => { expect(pageCommands("supplier").map((c) => c.label)).toContain("Supplier profiles"); expect(pageCommands("")).toHaveLength(17); expect(pageCommands("zzzz")).toHaveLength(0); });
  it("clamps scrub", () => { expect(eventIdAt(2, 100)).toBe(100); expect(eventIdAt(-1, 100)).toBe(0); expect(eventIdAt(0.5, 100)).toBe(50); expect(isLive(null, 9)).toBe(true); expect(isLive(3, 9)).toBe(false); });
});
describe("ui components", () => {
  it("tabs switch with click", () => { render(<Tabs tabs={[{ id: "a", label: "A", content: "pa" }, { id: "b", label: "B", content: "pb" }]} />); fireEvent.click(screen.getByRole("tab", { name: "B" })); expect(screen.getByText("pb")).toBeTruthy(); });
  it("table sorts", () => {
    render(<DataTable rows={[{ n: 2 }, { n: 1 }]} rowKey={(r) => r.n} cols={[{ key: "n", header: "N", cell: (r) => String(r.n), sort: (r) => r.n }]} />);
    fireEvent.click(screen.getByText("N")); expect(screen.getAllByRole("row")[1]!.textContent).toBe("1");
  });
  it("dialog closes on Escape", () => { let closed = false; render(<Dialog open onClose={() => (closed = true)} title="T">x</Dialog>); fireEvent.keyDown(document, { key: "Escape" }); expect(closed).toBe(true); });
  it("input shows error", () => { render(<Input label="Name" error="bad" />); expect(screen.getByRole("alert").textContent).toBe("bad"); });
  it("badge + sparkline", () => { render(<><Badge tone="ok">ok</Badge><Sparkline values={[1, 3, 2]} label="trend" /></>); expect(screen.getByRole("img", { name: "trend" })).toBeTruthy(); });
  it("query client wrapper works", () => { render(<QueryClientProvider client={new QueryClient()}>hi</QueryClientProvider>); expect(screen.getByText("hi")).toBeTruthy(); });
});
