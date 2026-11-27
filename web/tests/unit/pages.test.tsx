import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { FleetHealth, LeadTime, Supplier360 } from "@/components/domain/pages-z12";

const data: Record<string, unknown> = {
  "/api/fleet": [{ id: 1, serial: "ENG-1", family: "FD1", cycle: 120, status: "active", rul: { mean: 42.4, std: 5, lo: 30, hi: 55, cycle: 120, day: 9 }, tags: [{ tag: "borescope", day: 8, actor: "pat" }] }],
  "/api/lead": { by_region: [{ region: "Chennai metro", n: 10, mean_days: 4.2, ratio: 1.1, delay_rate: 0.2 }], causes: [{ cause: "none", n: 8 }, { cause: "customs", n: 2 }], in_transit: [], day: 9 },
  "/api/suppliers": [{ id: 1, code: "SUP-1", region: "Hosur belt", tier: 1, base_lead_days: 5, reliability: { n: 12, mean: 0.8, lo: 0.7, hi: 0.9 } }],
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }) => schema.parse(data[path]), can: () => true }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("zone 1-2 pages", () => {
  it("fleet health shows RUL, band and tags", async () => { wrap(<FleetHealth />); await waitFor(() => screen.getByText("ENG-1")); expect(screen.getByText(/Likely between 30 and 55/)).toBeTruthy(); expect(screen.getByText("borescope")).toBeTruthy(); });
  it("lead-time shows causes and region table", async () => { wrap(<LeadTime />); await waitFor(() => screen.getByText("Chennai metro")); expect(screen.getByText("customs: 2")).toBeTruthy(); expect(screen.getByText("Nothing in transit")).toBeTruthy(); });
  it("supplier 360 shows interval not just point", async () => { wrap(<Supplier360 />); await waitFor(() => screen.getByText("SUP-1")); expect(screen.getByText("80% (70%–90%)")).toBeTruthy(); });
});
