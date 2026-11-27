import axe from "axe-core";
import { describe, expect, it, vi } from "vitest";
import { cleanup, render, waitFor, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { CtaBand, Features, Trust } from "@/components/landing/features";
import { Faq, Footer } from "@/components/landing/faq";
import { Hero } from "@/components/landing/hero";
import { HowItWorks } from "@/components/landing/how-it-works";
import { Journey } from "@/components/landing/journey";
import { LandingNav } from "@/components/landing/landing-nav";
import { AnomalyRadar, DailyBriefing, InventoryExtras, LeadExtras, OrderWindow, PriceExtras } from "@/components/domain/pages-z7";

class IO { observe() {} disconnect() {} unobserve() {} }
vi.stubGlobal("IntersectionObserver", IO); vi.stubGlobal("ResizeObserver", IO);
vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
vi.mock("next/image", () => ({ default: ({ fill: _f, priority: _p, ...p }: Record<string, unknown>) => <img alt={String(p.alt ?? "")} src={String(p.src)} /> }));
vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
const dist = { p10: 5, p50: 8, p90: 12, p_on_time: 0.9 };
const data: Record<string, unknown> = {
  "/api/briefing": { day: 9, lines: [{ kind: "orders", text: "3 order recommendations are waiting" }, { kind: "urgent", text: "PN-1 for engine E1: chance of grounding 70%" }], meta: { note: "Every line is a stored value" } },
  "/api/fleet": [{ id: 1, serial: "E1", family: "F", cycle: 5, status: "active", rul: null, tags: [], health: { regime: 0, deviation: 1, health_pct: 40, anomaly_score: 3, anomaly_threshold: 2, anomaly: true, survival: { bin_cycles: 5, S: [1, 0.5] }, surv_median_cycles: 5 } }],
  "/api/fleet/fault-modes": { engines: [{ id: 1, serial: "E1", status: "active", mode: 2, distance: 1 }], modes: [{ mode: 2, size: 1, top_channels: [{ channel: "s6", z: 2.1 }] }], meta: { k: 2, silhouette: 0.5, stability: 0.9, note: "Discovered, not labelled" } },
  "/api/orders": [], "/api/orders/rl-policy": { parts: [{ part_id: 1, part_no: "PN-1", on_hand: 1, on_order: 0, weekly_demand: 0.4, rl_order: 2, base_stock_order: 3 }], meta: { rl_beats_tuned: false, return_rl: -46, return_sS_tuned: -15.6, fqe_error: 24.9 } },
  "/api/lead/drift": { suppliers: [], meta: { n_flagged: 0, n_tested: 14, rule: "PSI rule" } },
  "/api/lead/seasonality": { modes: { sea: { n_monsoon: 80, n_other: 200, late_monsoon: 0.27, late_other: 0.24, diff: 0.03, p_value: 0.58, significant: false } }, meta: { any_significant: false } },
  "/api/lead/expedite/1/1?need_in_days=14": { usual_mode: "road", usual: { ...dist, p50: 20 }, air: dist, expedite_gain_days: 12, success_probability: 0.95, need_in_days: 14, meta: { air_p10_p90_coverage_recent: 0.48, n_air_checked: 120 } },
  "/api/inventory/rotable-transfer": { parts: [{ part_id: 1, part_no: "RT-1", removals_recent_4w: 1, forecast_removals_4w: 0.8, model: "tsb" }], meta: { transfer_helps: false, best: "scratch", pdev_finetuned: 1.65, pdev_scratch: 1.03 } },
  "/api/fx/exposure": { rate: 90, history: [88, 89, 90], open_foreign_inr: 1600000, open_foreign_usd: 17800, var: { var_inr: 38000, p05: -38000, p95: 56000, horizon_days: 30, level: 0.95 }, by_supplier: [], meta: { assumption: "Suppliers outside the local regions invoice in USD" } },
  "/api/price/decision/1": { part_no: "PN-1", options: [{ option: "buy_now", expected_cost: 1000 }, { option: "hold_14d", expected_cost: 1200 }], recommended: "buy_now", forecast_used: false, meta: { note: "holding has no edge" } },
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }) => schema.parse(data[path]), can: () => true }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
// color-contrast needs real layout and colours (jsdom has neither); contrast is checked per theme in the design tokens instead
const violations = async (el: HTMLElement) => (await axe.run(el, { rules: { "color-contrast": { enabled: false }, region: { enabled: false } } })).violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html.slice(0, 80)).join(" | ")}`);

describe("accessibility (axe-core, WCAG A/AA rules except contrast)", () => {
  it("landing sections have no violations", async () => {
    for (const ui of [<LandingNav key="n" />, <Hero key="h" />, <HowItWorks key="w" />, <Journey key="j" />, <Features key="f" />, <Trust key="t" />, <CtaBand key="c" />, <><Faq /><Footer /></>]) { cleanup(); const r = render(ui); expect(await violations(r.container)).toEqual([]); }
  });
  it("phase 7 sections have no violations", async () => {
    for (const ui of [<DailyBriefing key="a" />, <AnomalyRadar key="b" />, <OrderWindow key="c" />, <LeadExtras key="d" />, <InventoryExtras key="e" />, <PriceExtras key="f" />]) {
      cleanup(); const r = wrap(ui); await waitFor(() => expect(r.container.querySelectorAll(".animate-pulse, [aria-busy=true]").length).toBe(0)); expect(await violations(r.container)).toEqual([]);
    }
  });
  it("canary: the checker does detect broken markup (so the passes above mean something)", async () => {
    const r = render(<div><img src="x.png" /><button /><input type="text" /></div>); const v = await violations(r.container);
    expect(v.some((x) => x.startsWith("image-alt"))).toBe(true); expect(v.some((x) => x.startsWith("button-name"))).toBe(true); expect(v.some((x) => x.startsWith("label"))).toBe(true);
  });
});
