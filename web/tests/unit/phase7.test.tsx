import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SimilarSuppliers, AnomalyRadar, DailyBriefing, InventoryExtras, LeadExtras, OrderWindow, PriceExtras } from "@/components/domain/pages-z7";

const dist = { p10: 5, p50: 8, p90: 12, p_on_time: 0.9 };
const data: Record<string, unknown> = {
  "/api/briefing": { day: 9, lines: [{ kind: "orders", text: "3 order recommendations are waiting" }, { kind: "urgent", text: "PN-1 for engine E1: chance of grounding 70%" }], meta: { note: "Every line is a stored value" } },
  "/api/fleet": [{ id: 1, serial: "E1", family: "F", cycle: 5, status: "active", rul: null, tags: [], health: { regime: 0, deviation: 1, health_pct: 40, anomaly_score: 3, anomaly_threshold: 2, anomaly: true, survival: { bin_cycles: 5, S: [1, 0.5] }, surv_median_cycles: 5 } }],
  "/api/fleet/fault-modes": { engines: [{ id: 1, serial: "E1", status: "active", mode: 2, distance: 1 }], modes: [{ mode: 1, size: 8, near_baseline: true, top_channels: [{ channel: "s8", z: 0.7 }] }, { mode: 2, size: 1, near_baseline: false, top_channels: [{ channel: "s6", z: 2.1 }] }], meta: { k: 2, silhouette: 0.5, stability: 0.9, separates_degradation_only: true, note: "Discovered, not labelled" } },
  "/api/orders": [], "/api/orders/rl-policy": { parts: [{ part_id: 1, part_no: "PN-1", on_hand: 1, on_order: 0, weekly_demand: 0.4, rl_order: 2, base_stock_order: 3 }], meta: { rl_beats_tuned: false, return_rl: -46, return_sS_tuned: -15.6, fqe_error: 24.9 } },
  "/api/lead/drift": { suppliers: [], meta: { n_flagged: 0, n_tested: 14, rule: "PSI rule" } },
  "/api/lead/seasonality": { modes: { sea: { n_monsoon: 80, n_other: 200, late_monsoon: 0.27, late_other: 0.24, diff: 0.03, p_value: 0.58, significant: false } }, meta: { any_significant: false } },
  "/api/lead/expedite/1/1?need_in_days=14": { usual_mode: "road", usual: { ...dist, p50: 20 }, air: dist, expedite_gain_days: 12, success_probability: 0.95, need_in_days: 14, meta: { air_p10_p90_coverage_recent: 0.48, n_air_checked: 120 } },
  "/api/inventory/rotable-transfer": { parts: [{ part_id: 1, part_no: "RT-1", removals_recent_4w: 1, forecast_removals_4w: 0.8, model: "tsb" }], meta: { transfer_helps: false, best: "scratch", pdev_finetuned: 1.65, pdev_scratch: 1.03 } },
  "/api/suppliers/1/similar": { supplier: "SUP-1", similar: [{ id: 7, code: "SUP-7", region: "Hosur belt", tier: 2, similarity: 0.93 }], meta: { id_top1: 0.29, chance_top1: 0.07, note: "Similarity of behaviour." } },
  "/api/fx/exposure": { rate: 90, history: [88, 89, 90], open_foreign_inr: 1600000, open_foreign_usd: 17800, var: { var_inr: 38000, p05: -38000, p95: 56000, horizon_days: 30, level: 0.95 }, by_supplier: [], meta: { assumption: "Suppliers outside the local regions invoice in USD" } },
  "/api/price/decision/1": { part_no: "PN-1", options: [{ option: "buy_now", expected_cost: 1000 }, { option: "hold_14d", expected_cost: 1200 }], recommended: "buy_now", forecast_used: false, meta: { note: "holding has no edge" } },
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }) => schema.parse(data[path]), can: () => true }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("phase 7 sections", () => {
  it("briefing shows stored lines", async () => { wrap(<DailyBriefing />); await waitFor(() => screen.getByText(/3 order recommendations/)); expect(screen.getByText(/chance of grounding 70%/)).toBeTruthy(); });
  it("radar ranks engines with the threshold ratio and shows fault modes", async () => { wrap(<AnomalyRadar />); await waitFor(() => screen.getByText("1.50x")); await waitFor(() => screen.getByText(/group separation/)); expect(screen.getByText(/s6 \+2.1/)).toBeTruthy(); expect(screen.getByText(/not evidence of different kinds of fault/)).toBeTruthy(); });
  it("offline RL says plainly that it does not beat base-stock", async () => { wrap(<OrderWindow />); await waitFor(() => screen.getByText(/does NOT beat a carefully tuned simple rule/)); expect(screen.getByText(/do not rely on it/)).toBeTruthy(); });
  it("lead extras: no seasonality and an overconfidence caution on expedite", async () => {
    wrap(<LeadExtras />); await waitFor(() => screen.getByText(/No noticeable October to December/)); fireEvent.click(screen.getByRole("button", { name: "Check air freight" })); await waitFor(() => screen.getByText(/probably too confident/));
  });
  it("inventory: failed transfer is reported as failed", async () => { wrap(<InventoryExtras />); await waitFor(() => screen.getByText(/Learning from everyday parts did NOT help/)); });
  it("price: fx exposure and a hold-has-no-edge decision", async () => { wrap(<PriceExtras />); await waitFor(() => screen.getByText(/currency moves over the next/)); fireEvent.click(screen.getByRole("button", { name: "Suggest an option" })); await waitFor(() => screen.getByText(/Recommended:/)); });
  it("similar suppliers shows matches and states how reliable the embedding is", async () => {
    wrap(<SimilarSuppliers />); fireEvent.click(screen.getByRole("button", { name: "Find similar" })); await waitFor(() => screen.getByText("SUP-7")); expect(screen.getByText(/right 29% of the time/)).toBeTruthy();
  });
});
