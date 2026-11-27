import axe from "axe-core";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TodayOverview } from "@/components/domain/dashboard";
import { CatalogPage, SettingsPage } from "@/components/domain/pages-workspace";
import { PartSelect, SupplierSelect } from "@/components/domain/selects";
import Login from "@/app/login/page";

const op = { airline: "Test Air", iata: "TA", icao: "TST", base: "MAA", reg_prefix: "VT-" };
const item = (id: number, over: Record<string, unknown> = {}) => ({ id, category: "Tyres & wheels", name: `Tyre ${id}`, part_no: `TW-${id}`, aircraft_types: "A320neo", supplier: "Coromandel", unit_price: 1450, lead_days: 21, stock_qty: 9, min_qty: 6, source: "demo", low_stock: false, ...over });
const calls: [string, string, unknown][] = [];
const data: Record<string, unknown> = {
  "/api/auth/me": { username: "mgr", role: "admin", permissions: ["*"] },
  "/api/auth/demo-info": { enabled: true, username: "demo", password: "Demo-Pass-2026" },
  "/api/dashboard/overview": { day: 12, operator: op, fleet: { aircraft: 11, types: { A320neo: 6, "ATR 72-600": 5 }, engines: 22, engines_flagged: 2 },
    done_today: [{ kind: "decision", text: "Approved PN-0035 for VT-DAA" }], tasks: [{ id: 1, title: "Call supplier", priority: "high", due_day: 13 }],
    focus: [{ id: 5, part_no: "PN-0035", family: "igniter", engine: "ESN-100018", tail: "VT-DAA", aircraft_type: "A320neo", supplier: "SUP-0003", wait_days: 0, p_aog_now: 0.9, why: "Order window is closing now." }],
    upcoming: [{ kind: "order", text: "Order PN-0040 within 3 day(s)", in_days: 3 }], attention: [{ label: "Parts to order today", count: 4, href: "/app/trigger-engine", why: "Their order window is closing." }], pending_orders: 9 },
  "/api/dashboard": { day: 12, risk_index: 11.4, expected_aog_orders: 5, order_now: 4, rec_status: { pending: 9 }, engines: 22, open_pos: 6, suppliers: 30, reliability_validation: { n_test: 100 } },
  "/api/tasks": { day: 12, tasks: [{ id: 1, title: "Call supplier", note: null, priority: "high", due_day: 13, done: 0, done_day: null, created_by: "mgr", created_day: 12 }, { id: 2, title: "Count tyres", note: null, priority: "low", due_day: null, done: 1, done_day: 12, created_by: "mgr", created_day: 11 }] },
  "/api/catalog": { items: [item(1), item(2, { category: "Brakes", name: "Brake stack", part_no: "BR-1", stock_qty: 1, min_qty: 3, low_stock: true }), item(3, { name: "My vest", source: "user" })],
    categories: [{ name: "Tyres & wheels", items: 2, low: 0 }, { name: "Brakes", items: 1, low: 1 }], suppliers: ["Coromandel"] },
  "/api/requests": { day: 12, requests: [{ id: 7, item_id: 1, part_no: "TW-1", name: "Tyre 1", category: "Tyres & wheels", supplier: "Coromandel", unit_price: 1450, lead_days: 21, qty: 2, needed_by_day: 20, priority: "high", status: "open", note: null, requested_by: "bob", created_day: 11, decided_by: null, decided_day: null }] },
  "/api/operator": { operator: op, fleet_types: { A320neo: 6 }, aircraft_types: [{ code: "A320neo", maker: "Airbus", engine: "LEAP-1A", role: "Narrow-body" }, { code: "ATR 72-600", maker: "ATR", engine: "PW127M", role: "Turboprop" }], airline_suggestions: ["IndiGo"], note: "All data is simulated." },
  "/api/airline/fleet": { aircraft: [{ id: 1, tail: "VT-DAA", type_code: "A320neo", status: "active", engines: [{ engine_id: 1, serial: "ESN-1", position: 1 }] }], types: { A320neo: 6 } },
  "/api/users": [{ id: 1, username: "mgr", role: "admin", active: 1, created_at: "x" }, { id: 2, username: "bob", role: "buyer", active: 1, created_at: "x" }],
  "/api/options/parts": [{ id: 1, part_no: "PN-0001", family: "igniter", criticality: 2, is_rotable: false }, { id: 2, part_no: "PN-0002", family: "actuator", criticality: 3, is_rotable: true }],
  "/api/options/suppliers": [{ id: 4, code: "SUP-0004", region: "Hosur belt", tier: 1 }],
};
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<object>()), api: async (path: string, schema: { parse: (x: unknown) => unknown }, init?: RequestInit) => { calls.push([path, init?.method ?? "GET", init?.body ? JSON.parse(String(init.body)) : null]); return schema.parse(data[path] ?? {}); }, can: () => true }));
vi.mock("@/components/zone-shell", () => ({ ZoneShell: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }), usePathname: () => "/app/command-center" }));
vi.mock("next/image", () => ({ default: ({ fill: _f, priority: _p, ...p }: Record<string, unknown>) => <img alt={String(p.alt ?? "")} src={String(p.src)} /> }));
class IO { observe() {} disconnect() {} unobserve() {} }
vi.stubGlobal("IntersectionObserver", IO); vi.stubGlobal("ResizeObserver", IO);
vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);
beforeEach(() => { calls.length = 0; cleanup(); });

describe("dashboard overview", () => {
  it("says who it is for and shows the day's work", async () => {
    wrap(<TodayOverview />);
    expect(await screen.findByText(/Welcome back, mgr/)).toBeTruthy();
    expect(screen.getByText(/Test Air \(TA\/TST\)/)).toBeTruthy(); expect(screen.getByText(/11 aircraft · 22 engines/)).toBeTruthy(); expect(screen.getByText(/2 engine\(s\) with unusual readings/)).toBeTruthy();
    expect(screen.getByText("Needs the most focus")).toBeTruthy(); expect(screen.getByText(/VT-DAA \(A320neo\)/)).toBeTruthy(); expect(screen.getByText("order now")).toBeTruthy();
    expect(screen.getByText("Approved PN-0035 for VT-DAA")).toBeTruthy(); expect(screen.getByText(/Order PN-0040 within 3 day/)).toBeTruthy(); expect(screen.getByText("in 3 days")).toBeTruthy();
    expect(screen.getByRole("link", { name: /Parts to order today/ }).getAttribute("href")).toBe("/app/trigger-engine"); expect(screen.getByText("11.4%")).toBeTruthy();
  });
  it("lets the person add and tick off a task", async () => {
    wrap(<TodayOverview />);
    fireEvent.change(await screen.findByLabelText("New task"), { target: { value: "Check brake stock" } }); fireEvent.change(screen.getByLabelText("Due in (days)"), { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(calls).toContainEqual(["/api/tasks", "POST", { title: "Check brake stock", priority: "normal", due_in_days: 2 }]));
    fireEvent.click(await screen.findByRole("button", { name: 'Mark "Call supplier" as done' }));
    await waitFor(() => expect(calls).toContainEqual(["/api/tasks/1", "PATCH", { done: true }]));
  });
  it("has no automated accessibility violations", async () => {
    const { container } = wrap(<TodayOverview />); await screen.findByText(/Welcome back/);
    const r = await axe.run(container, { rules: { "color-contrast": { enabled: false } } }); expect(r.violations.map((v) => v.id)).toEqual([]);
  });
});

describe("parts catalog", () => {
  it("filters by category and search, flags low stock, and sends a request", async () => {
    wrap(<CatalogPage />);
    expect(await screen.findByText("Tyre 1")).toBeTruthy(); expect(screen.getByText("Brake stack")).toBeTruthy(); expect(screen.getByText("added by your team", { exact: false })).toBeTruthy();
    expect(screen.getAllByText("low").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /^Brakes/ })); expect(screen.queryByText("Tyre 1")).toBeNull(); expect(screen.getByText("Brake stack")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^All/ })); fireEvent.change(screen.getByLabelText(/Search by name/), { target: { value: "vest" } }); expect(screen.queryByText("Tyre 1")).toBeNull(); expect(screen.getByText("My vest")).toBeTruthy();
    fireEvent.click(screen.getAllByRole("button", { name: "Request" })[0]!);
    fireEvent.change(screen.getByLabelText("Quantity"), { target: { value: "3" } }); fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(calls.find((c) => c[0] === "/api/requests" && c[1] === "POST")?.[2]).toMatchObject({ qty: 3, priority: "normal" }));
  });
  it("saves a changed stock level and offers approve on an open request", async () => {
    wrap(<CatalogPage />);
    const box = await screen.findByLabelText("Stock of Tyre 1"); fireEvent.change(box, { target: { value: "12" } }); fireEvent.blur(box);
    await waitFor(() => expect(calls).toContainEqual(["/api/catalog/1", "PATCH", { id: 1, stock_qty: 12 }]));
    fireEvent.click(screen.getByRole("tab", { name: "Purchase requests" })); fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => expect(calls).toContainEqual(["/api/requests/7", "PATCH", { action: "approve" }]));
  });
  it("adds your own part with every field", async () => {
    wrap(<CatalogPage />); fireEvent.click(await screen.findByRole("tab", { name: "Add your own part" }));
    fireEvent.change(screen.getByLabelText("Part name"), { target: { value: "Wheel nut" } }); fireEvent.change(screen.getByLabelText("Part number"), { target: { value: "WN-1" } });
    fireEvent.change(screen.getByLabelText("Supplier"), { target: { value: "Local Co" } }); fireEvent.change(screen.getByLabelText("Price (USD)"), { target: { value: "4.5" } });
    fireEvent.click(screen.getByRole("button", { name: "Add part" }));
    await waitFor(() => expect(calls.find((c) => c[0] === "/api/catalog" && c[1] === "POST")?.[2]).toMatchObject({ name: "Wheel nut", part_no: "WN-1", supplier: "Local Co", unit_price: 4.5, lead_days: 14 }));
  });
});

describe("airline and team", () => {
  it("shows the airline, fleet counts and engines fitted, and saves the fleet", async () => {
    wrap(<SettingsPage />);
    expect(await screen.findByDisplayValue("Test Air")).toBeTruthy(); expect(screen.getByText("All data is simulated.")).toBeTruthy(); expect(screen.getByText("VT-DAA")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Number of ATR 72-600"), { target: { value: "3" } }); fireEvent.click(screen.getByRole("button", { name: "Save fleet" }));
    await waitFor(() => expect(calls.find((c) => c[0] === "/api/airline/fleet-types")?.[2]).toEqual({ fleet_types: { A320neo: 6, "ATR 72-600": 3 } }));
  });
  it("lets an admin create an account and turn one off", async () => {
    wrap(<SettingsPage />); fireEvent.click(await screen.findByRole("tab", { name: "Team accounts" }));
    fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "newbie" } }); fireEvent.change(screen.getByLabelText("Password (12+ characters)"), { target: { value: "long-enough-pass" } });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(calls).toContainEqual(["/api/users", "POST", { username: "newbie", role: "buyer", password: "long-enough-pass" }]));
    const row = screen.getByText("bob").closest("tr")!; fireEvent.click(within(row).getByRole("button", { name: /turn off/ }));
    await waitFor(() => expect(calls).toContainEqual(["/api/users/2", "PATCH", { active: false }]));
  });
});

describe("dropdowns replace id boxes", () => {
  it("lists only repairable parts when asked, and picks the first one", async () => {
    let v = ""; const { rerender } = wrap(<PartSelect label="Repairable part" rotableOnly value={v} onChange={(x) => { v = x; }} />);
    await waitFor(() => expect(v).toBe("2")); void rerender;
    const sel = screen.getByLabelText("Repairable part") as HTMLSelectElement; await waitFor(() => expect([...sel.options].map((o) => o.text)).toEqual(["PN-0002 · actuator"]));
  });
  it("lists every part with a repairable marker and suppliers with their region", async () => {
    wrap(<><PartSelect label="Part" value="1" onChange={() => undefined} /><SupplierSelect label="Supplier" value="4" onChange={() => undefined} /></>);
    const texts = (l: string) => () => [...(screen.getByLabelText(l) as HTMLSelectElement).options].map((o) => o.text);
    await waitFor(() => expect(texts("Part")()).toEqual(["PN-0001 · igniter", "PN-0002 · actuator (repairable)"])); await waitFor(() => expect(texts("Supplier")()).toEqual(["SUP-0004 · Hosur belt"]));
  });
});

describe("login demo hint", () => {
  it("shows the local demo account and signs in with one click", async () => {
    render(<Login />);
    expect(await screen.findByText("Local demo account")).toBeTruthy(); expect(screen.getByText("Demo-Pass-2026")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Sign in as demo" }));
    await waitFor(() => expect(calls).toContainEqual(["/api/auth/login", "POST", { username: "demo", password: "Demo-Pass-2026" }]));
  });
});
