import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { InventoryPage, NetworkPage, QualityPage } from "@/components/domain/pages-z3";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), usePathname: () => "/" }));
const data: Record<string, unknown> = {
  "/api/network": { nodes: [{ id: 1, code: "SUP-1", region: "Hosur belt", tier: 1 }, { id: 2, code: "SUP-2", region: "Chennai metro", tier: 2 }], edges: [{ parent_id: 1, child_id: 2, kind: "known" }] },
  "/api/network/hidden": [{ parent_id: 2, child_id: 1, parent: "SUP-2", child: "SUP-1", score: 0.91 }],
  "/api/network/spof": { suppliers: [{ id: 1, code: "SUP-1", own_risk: 0.2, propagated_risk: 0.3, betweenness: 0.1, cut_vertex: true, stranded: 3, degree: 2 }, { id: 2, code: "SUP-2", own_risk: 0.1, propagated_risk: 0.1, betweenness: 0, cut_vertex: false, stranded: 0, degree: 1 }],
    meta: { transmission: 0.25, edges_used: 1, n_edges: 1, reliability_informative: false, note: "n" } },
  "/api/quality/index": { suppliers: [{ id: 1, code: "SUP-1", reports: 4, receipts: 20, rate: 0.2, lo: 0.1, hi: 0.3, top_class: "wear" }], meta: { informative: false, skill_vs_global: -0.1, n_suppliers: 1 } },
  "/api/quality/reports": [],
  "/api/inventory/rotables": { parts: [{ part_id: 7, part_no: "PN-7", family: "FD1", removals: 9, open: 1, mean_turnaround_days: 22, recommended_pool: 3, on_hand: 1, shortfall: 2, shops: { "Shop A": { n: 4, n_open: 0, median: 18, p90: 30 } } }], meta: { service_level: 0.99, note: "x" } },
  "/api/inventory/demand": { parts: [{ part_id: 7, part_no: "PN-7", recent_4w: 2, forecast_4w: 1.5, p10: 0, p90: 3, model: "nn", weekly: [0, 1, 0, 2] }], meta: { pdev_nn: 4.7, pdev_tsb: 10.1, pdev_mean: 10, n_test_windows: 440 } },
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }) => schema.parse(data[path]), can: () => true }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("zone 3 pages", () => {
  it("network: labelled supplier map, readable details, hidden links can be decided, weak points listed", async () => {
    wrap(<NetworkPage />);
    await waitFor(() => screen.getByRole("group", { name: /Supplier map: 2 suppliers, 1 supply links/ }));
    fireEvent.click(screen.getByRole("button", { name: /SUP-1, Hosur belt/ })); await waitFor(() => screen.getByText(/Weak point: if this supplier failed, 3 other suppliers would be cut off/)); expect(screen.getByText(/Gets parts from:/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Find a supplier"), { target: { value: "SUP-2" } }); fireEvent.click(screen.getByRole("button", { name: "Clear" })); await waitFor(() => screen.getByText("Biggest weak points")); expect(screen.getByText("How to read this map")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Possible hidden links" })); await waitFor(() => screen.getByText("91%")); expect(screen.getByRole("button", { name: "Yes, confirm" })).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Weak points" })); await waitFor(() => screen.getByText("3 others cut off")); expect(screen.getByText(/rough estimates, not proven predictions/)).toBeTruthy();
  });
  it("quality: says so when the defect index shows no skill", async () => {
    wrap(<QualityPage />); fireEvent.click(screen.getByRole("tab", { name: "Quality score" }));
    await waitFor(() => screen.getByText(/did NOT beat the overall average rate/)); expect(screen.getByText(/0.20 \(0.10 to 0.30\)/)).toBeTruthy();
  });
  it("inventory: shortfall, honest forecaster comparison", async () => {
    wrap(<InventoryPage />); await waitFor(() => screen.getByText("PN-7")); expect(screen.getByText("99% service level", { exact: false })).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Rarely used parts" })); await waitFor(() => screen.getByText(/neural forecaster 4.70/));
  });
});
