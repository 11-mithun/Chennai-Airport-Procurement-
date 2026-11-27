import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { CompliancePage, CopilotPage, LogisticsPage, ModelOpsPage, PricePage, TenderPage } from "@/components/domain/pages-z45";

const fan = { p10: 1, p50: 2, p90: 3, sd_log: 0.1 };
const data: Record<string, unknown> = {
  "/api/price/commodities": { commodities: [{ commodity: "Titanium", last: 100, change_30d: 0.05, history: [1, 2, 3], forecast_14d: fan }], meta: { skill_vs_rw: -0.04, informative: false } },
  "/api/price/overpay": { pos: [{ po_id: 4, supplier: "SUP-1", part_no: "PN-1", unit_price: 300, should_cost: 200, excess_pct: 0.5, day: 3 }], meta: { n_checked: 40, n_flagged: 2, note: "Flag marks unusual prices" } },
  "/api/rfq/parse": { entities: [{ type: "PN", text: "PN-0001", part_id: 1 }, { type: "QTY", text: "12", part_id: null }], meta: {} },
  "/api/logistics/ports": { ports: [{ port: "Chennai Port", now: 3, avg_30d: 3.2, history: [1, 2, 3], forecast_7d: fan }], meta: { skill_vs_rw: 0.1, informative: true } },
  "/api/logistics/customs": { modes: { air: { p_customs_delay: 0.2, n: 50, events: 9, median_extra_days: 3, p90_extra_days: 8 } }, meta: { informative: false } },
  "/api/compliance/checks": [{ id: 1, day: 5, actor: "quin", po_id: 2, suspect_score: 0.82, verdict: "suspect" }],
  "/api/compliance/trace/1": { po_id: 1, chain: [{ step: "Supplier", detail: "SUP-1 (Hosur belt)" }, { step: "Receipt", detail: "day 9" }], certificates: [] },
  "/api/models": [{ id: 1, name: "rul", version: 2, stage: "production", created_at: "x", metrics: { rmse: 20.1 } }],
  "/api/models/drift": { features: [{ feature: "sensor s2", psi: 0.4, ks_p: 1e-9, drift: true }], retrain_recommended: true, flagged: ["sensor s2"], meta: { rule: "PSI > 0.25" } },
  "/api/models/rul/explain": { features: [{ feature: "s11", importance: 4.2 }], note: "Increase in RMSE" },
  "/api/copilot/ask": { in_scope: true, answer: "The Gap is the order trigger. [1]", citations: [{ n: 1, kind: "gloss", key: "g0", text: "The Gap" }], top_score: 0.9 },
  "/api/brief/1": { supplier: { code: "SUP-1" }, lines: ["SUP-1 quotes about 20 days."], text: "x" },
  "/api/ledger": { rows: [], meta: { n: 0, caveat: "In-sample: overstates real-world benefit." } },
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }) => schema.parse(data[path]), can: () => true }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("pages 10-15", () => {
  it("price: forecaster that does not beat a random walk says so; overpayment note shown", async () => {
    wrap(<PricePage />); await waitFor(() => screen.getByText(/does NOT beat simply assuming prices stay put/)); fireEvent.click(screen.getByRole("tab", { name: "Overpayment check" })); await waitFor(() => screen.getByText(/unusual prices/));
  });
  it("tender: parser returns tagged fields", async () => {
    wrap(<TenderPage />); fireEvent.change(screen.getByLabelText(/Paste a quote-request/), { target: { value: "Please quote 12 of PN-0001" } }); fireEvent.click(screen.getByRole("button", { name: "Extract fields" }));
    await waitFor(() => screen.getByText("PN-0001")); expect(screen.getByText("QTY")).toBeTruthy();
  });
  it("logistics: ports and customs honesty", async () => {
    wrap(<LogisticsPage />); await waitFor(() => screen.getByText("Chennai Port")); fireEvent.click(screen.getByRole("tab", { name: "Customs Time" })); await waitFor(() => screen.getByText(/does NOT explain customs delays/));
  });
  it("compliance: history shows verdicts; trace chain renders", async () => {
    wrap(<CompliancePage />); fireEvent.click(screen.getByRole("tab", { name: "Suspect part check" })); await waitFor(() => screen.getByText("suspect"));
    fireEvent.click(screen.getByRole("tab", { name: "Where a part came from" })); await waitFor(() => screen.getByText(/SUP-1 \(Hosur belt\)/));
  });
  it("model ops: drift recommends retraining, explanation lists channels", async () => {
    wrap(<ModelOpsPage />); await waitFor(() => screen.getByText("rul")); fireEvent.click(screen.getByRole("tab", { name: "Data changes & retraining" })); await waitFor(() => screen.getByText(/retraining is recommended/));
    fireEvent.click(screen.getByRole("tab", { name: "Why predictions were made" })); await waitFor(() => screen.getByText("s11"));
  });
  it("copilot: answer carries citations; ledger carries the in-sample caveat", async () => {
    wrap(<CopilotPage />); fireEvent.change(screen.getByLabelText(/Ask about/), { target: { value: "what is the gap" } }); fireEvent.click(screen.getByRole("button", { name: "Ask" }));
    await waitFor(() => screen.getByText(/The Gap is the order trigger/)); expect(screen.getByText(/\[1\] gloss: g0/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Savings record" })); await waitFor(() => screen.getByText(/overstates real-world benefit/));
  });
});
