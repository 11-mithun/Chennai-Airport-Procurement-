import { describe, expect, it } from "vitest";
import { PAGES, ZONES } from "@/theme/zones";
import { can, MeSchema } from "@/lib/api";

describe("zone themes", () => {
  it("has 17 pages across 5 zones (3 each, 4 in Suppliers & stock and Records & tools)", () => {
    expect(PAGES).toHaveLength(17);
    for (const z of ["z1", "z2", "z4"] as const) expect(PAGES.filter((p) => p.zone === z)).toHaveLength(3);
    for (const z of ["z3", "z5"] as const) expect(PAGES.filter((p) => p.zone === z)).toHaveLength(4);
  });
  it("uses one font pairing everywhere, gives each group a distinct accent, and explains every page in plain words", () => {
    expect(new Set(Object.values(ZONES).map((z) => z.display + z.body)).size).toBe(1);                       // one typeface for the whole product
    const accents = ["z1", "z2", "z3", "z4", "z5"].map((z) => ZONES[z as keyof typeof ZONES].swatches[2]); expect(new Set(accents).size).toBe(5);
    expect(new Set(Object.values(ZONES).map((z) => z.name)).size).toBe(6);
    for (const p of PAGES) { expect(p.blurb.length).toBeGreaterThan(30); expect(p.title.length).toBeLessThan(28); expect(p.blurb).not.toMatch(/AOG|RUL|SPOF|CVaR|conformal/i); }  // no unexplained jargon in titles or blurbs
  });
  it("has unique page slugs", () => {
    expect(new Set(PAGES.map((p) => p.slug)).size).toBe(17);
  });
});

describe("permissions helper", () => {
  const buyer = MeSchema.parse({ username: "b", role: "buyer", permissions: ["orders:decide"] });
  const admin = MeSchema.parse({ username: "a", role: "admin", permissions: ["*"] });
  it("honours wildcard and exact grants", () => {
    expect(can(admin, "anything")).toBe(true);
    expect(can(buyer, "orders:decide")).toBe(true);
    expect(can(buyer, "users:write")).toBe(false);
    expect(can(null, "orders:decide")).toBe(false);
  });
  it("rejects unknown roles", () => {
    expect(MeSchema.safeParse({ username: "x", role: "wizard", permissions: [] }).success).toBe(false);
  });
});
