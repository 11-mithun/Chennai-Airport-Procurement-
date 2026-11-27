import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import axe from "axe-core";
import { AciPanel, FederatedPanel, Governance, JointDecision, PoolingPanel, RiskControl } from "@/components/domain/pages-z8";

const plan = { supplier_id: 3, code: "SUP-3", mode: "road", wait_days: 0, carbon_kg: 0.08, freight: 200, expected_cost: 24000, cvar95: 76000, p_aog: 0.7, mean_aog_days: 4.5, mean_early_days: 3 };
const alloc = (s: number) => ({ allocation: [1, 1, 0], expected_backorders: 0.016, expected_transfers: 0.2, p_no_backorder: 0.98, spares: s });
const data: Record<string, unknown> = {
  "/api/orders": [{ id: 5, engine_id: 1, serial: "E1", part_id: 1, part_no: "PN-1", family: "F", criticality: 4, supplier_id: 3, supplier: "SUP-3", qty: 1, day: 1, rul_mean: 20, rul_lo: 10, rul_hi: 30, lead_p10: 5, lead_p50: 9, lead_p90: 15, reliability: 0.8, wait_days: 3, gap_quantile_days: 4, p_aog_now: 0.7, tau: 0.9, status: "pending", decided_by: null, po_ids: [] }],
  "/api/decision/joint": { rec_id: 5, part_no: "PN-1", engine: "E1", best: plan, current_rec_plan: plan, saving_vs_current: 312000, alternatives: [plan], assumptions: {} },
  "/api/decision/counterfactual": { current: "order now", sentences: ["The decision would flip if the engine had 31 days more life left."], flip_at: { rul_days: 31, lead_multiplier: null, aog_cost_multiplier: null } },
  "/api/decision/pareto?n=10&carbon_price=0": { points: [{ rho: 0, concentration_penalty: 0, total_cost: 1000, mean_p_aog: 0.5, hhi: 0.4, suppliers: 3, carbon_kg: 2 }, { rho: 1, concentration_penalty: 0, total_cost: 1500, mean_p_aog: 0.3, hhi: 0.5, suppliers: 2, carbon_kg: 3 }], frontier: [], meta: {} },
  "/api/orders/risk-control?alpha=0.1": { alpha: "0.1", table: { "0.05": { lambda: null, n_cal: 76 }, "0.1": { lambda: 0.12, test_aog_rate: 0.026, test_ci95: 0.036, test_mean_wait: 20.3, n_cal: 76, n_test: 76 } }, recs: [{ rec_id: 5, part_no: "PN-1", engine: "E1", current_wait: 3, controlled_wait: 12 }], meta: { guarantee: "At most alpha of AOG caused by waiting.", caveat: "Small calibration slice." } },
  "/api/models": [{ id: 1, name: "rul_dfl", version: 1, stage: "production", created_at: "x", metrics: { cost_dfl: 2315, cost_mse_shifted: 3015, dfl_vs_mse_shifted: -700, dfl_vs_mse_shifted_ci95: 58 } }],
  "/api/models/governance": { models: [{ model: "commodity_nn", status: "gated", reason: "skill -1.8%", fallback: "random-walk" }, { model: "leadtime_mdn", status: "pass", reason: "coverage 76%", fallback: null }], summary: { pass: 1, gated: 1, untrained: 0 }, meta: { rule: "Gated models fall back to their baseline." } },
  "/api/models/benchmark": { available: false, how_to: "Run scripts/benchmark_cmapss.py", note: "Not run in the build sandbox" },
  "/api/lead/aci": { live: { air: { n: 80, coverage_all: 0.78, coverage_last_40: 0.8, running: [0.7, 0.75, 0.78], alpha_t: [0.2, 0.19] } }, backtest: { coverage_frozen: 0.742, coverage_rolling: 0.783, coverage_aci: 0.817, n_test: 120, target: 0.8 }, meta: { method: "Adaptive conformal inference", target: 0.8 } },
  "/api/federated/reliability": { metrics: { n_airlines: 3, auc_federated_dp: 0.45, auc_federated_nodp: 0.48, auc_local_mean: 0.49, auc_centralised: 0.48, federated_beats_local_mean: false, dp_sweep: [{ noise_multiplier: 1, epsilon: 20.2, auc: 0.45 }] }, suppliers: [], meta: { note: "Airlines are simulated." } },
  "/api/inventory/pooling/1?service=0.95&transfer_cost=0.25": { part_no: "RT-1", stations: ["MAA (home)", "Station B", "Station C"], demand_during_turnaround: [1, 0.8, 0.5], turnaround_days: 25, target: 0.95, independent: alloc(3), pooled: alloc(2), spares_saved: 1, table: [{ spares: 0, independent: alloc(0), pooled: alloc(0) }], meta: { assumptions: "Stations are simulated." } },
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }) => schema.parse(data[path]), can: () => true }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
const violations = async (el: HTMLElement) => (await axe.run(el, { rules: { "color-contrast": { enabled: false }, region: { enabled: false } } })).violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html.slice(0, 80)).join(" | ")}`);

describe("phase 8 panels", () => {
  it("joint decision shows the best plan, counterfactual and the pareto plot", async () => {
    const r = wrap(<JointDecision />); await waitFor(() => screen.getByRole("img", { name: /2 options trading/ })); await waitFor(() => screen.getByRole("option", { name: /PN-1/ })); await waitFor(() => expect((screen.getByRole("button", { name: "Find best plan" }) as HTMLButtonElement).disabled).toBe(false)); fireEvent.click(screen.getByRole("button", { name: "Find best plan" }));
    await waitFor(() => screen.getByText(/SUP-3 by road, order now/)); fireEvent.click(screen.getByRole("button", { name: "What would change it?" })); await waitFor(() => screen.getByText(/31 days more life/)); expect(await violations(r.container)).toEqual([]);
  });
  it("risk control marks infeasible targets and reports held-out rates", async () => { wrap(<RiskControl />); await waitFor(() => screen.getByText(/no safe setting/)); expect(screen.getByText(/2.6% \(±3.6%\)/)).toBeTruthy(); expect(screen.getByText(/Cost-aware life-left model/)).toBeTruthy(); });
  it("governance lists gated models with their fallback; benchmark says not run", async () => { wrap(<Governance />); await waitFor(() => screen.getAllByText(/set aside/).length); expect(screen.getByText("random-walk")).toBeTruthy(); expect(screen.getByText(/Not run yet/)).toBeTruthy(); });
  it("aci, pooling and federated panels state their limits", async () => {
    wrap(<AciPanel />); await waitFor(() => screen.getByText(/81.7% with automatic adjustment/)); wrap(<FederatedPanel />); await waitFor(() => screen.getByText(/did NOT help/)); wrap(<PoolingPanel />); fireEvent.click(screen.getByRole("button", { name: "Work out the best split" })); await waitFor(() => screen.getByText(/saves 1/));
  });
});
