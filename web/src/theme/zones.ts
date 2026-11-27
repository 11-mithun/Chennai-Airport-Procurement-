/**
 * The design system's single source of truth: one landing theme + FIVE zone themes,
 * each covering THREE pages, each with its own palette, fonts and presentation concept.
 */
export type ZoneId = "landing" | "z1" | "z2" | "z3" | "z4" | "z5";

export interface Zone {
  id: ZoneId;
  name: string;
  tagline: string;
  concept: string; // how its pages are presented (the creative idea)
  display: string; // font families (loaded via next/font in theme/fonts.ts)
  body: string;
  swatches: [string, string, string]; // oklch, mirrors globals.css
}

export const ZONES: Record<ZoneId, Zone> = {
  landing: { id: "landing", name: "MAA-Procure", tagline: "Know when a part will be needed, and order it on time.", concept: "A calm landing page that explains the product with photos, a scrolling timeline and plain language.",
    display: "Geist", body: "Geist", swatches: ["oklch(0.955 0.045 85)", "oklch(0.8 0.15 75)", "oklch(0.27 0.045 255)"] },
  z1: { id: "z1", name: "Overview", tagline: "What needs attention today.", concept: "Daily status, engine health and life forecasts.",
    display: "Geist", body: "Geist", swatches: ["oklch(0.955 0.045 85)", "oklch(0.8 0.15 75)", "oklch(0.75 0.14 75)"] },
  z2: { id: "z2", name: "Plan & order", tagline: "When to order, and what could change it.", concept: "Order timing, delivery times and supplier profiles.",
    display: "Geist", body: "Geist", swatches: ["oklch(0.955 0.045 85)", "oklch(0.8 0.15 75)", "oklch(0.6 0.15 250)"] },
  z3: { id: "z3", name: "Suppliers & stock", tagline: "Who we depend on, and what we hold.", concept: "Supplier network, quality alerts and spare-part stock.",
    display: "Geist", body: "Geist", swatches: ["oklch(0.955 0.045 85)", "oklch(0.8 0.15 75)", "oklch(0.62 0.12 185)"] },
  z4: { id: "z4", name: "Money & shipping", tagline: "What things cost and how they travel.", concept: "Prices, quotes and tenders, and shipping.",
    display: "Geist", body: "Geist", swatches: ["oklch(0.955 0.045 85)", "oklch(0.8 0.15 75)", "oklch(0.62 0.15 150)"] },
  z5: { id: "z5", name: "Records & tools", tagline: "Paperwork, model health and answers.", concept: "Certificate checks, model health and the assistant.",
    display: "Geist", body: "Geist", swatches: ["oklch(0.955 0.045 85)", "oklch(0.8 0.15 75)", "oklch(0.55 0.15 295)"] },
};

export interface AppPage { slug: string; title: string; zone: Exclude<ZoneId, "landing">; blurb: string; }

/** 17 pages in 5 groups (Suppliers & stock and Records & tools have 4). Titles and one-line blurbs are written in plain language on purpose. */
export const PAGES: AppPage[] = [
  { slug: "command-center", title: "Today at a glance", zone: "z1", blurb: "What needs your attention right now, and which parts to order today." },
  { slug: "fleet-health", title: "Engine health", zone: "z1", blurb: "How each engine is doing, and which ones look unusual." },
  { slug: "prognostics-lab", title: "Life forecast", zone: "z1", blurb: "How much life each engine part has left, with the uncertainty shown." },
  { slug: "trigger-engine", title: "When to order", zone: "z2", blurb: "A suggested day to place each order, and what could change it." },
  { slug: "lead-time", title: "Delivery times", zone: "z2", blurb: "How long parts really take to arrive, compared with what suppliers promise." },
  { slug: "supplier-360", title: "Supplier profiles", zone: "z2", blurb: "Each supplier's delivery record, and which suppliers behave alike." },
  { slug: "network-graph", title: "Supplier network", zone: "z3", blurb: "Who supplies whom, and where one failure could spread." },
  { slug: "quality", title: "Quality alerts", zone: "z3", blurb: "Defect reports, supplier quality, and which parts a safety notice affects." },
  { slug: "inventory", title: "Stock & spares", zone: "z3", blurb: "What is in stock, repairable spares, demand forecasts and swaps." },
  { slug: "catalog", title: "Parts catalog", zone: "z3", blurb: "Browse tyres, brakes, blades, sensors and more, add your own parts and request what you need." },
  { slug: "price", title: "Prices", zone: "z4", blurb: "Price trends, what a part should cost, and unusual prices." },
  { slug: "tender-rfq", title: "Quotes & tenders", zone: "z4", blurb: "Read supplier requests, compare quotes and prepare a negotiation." },
  { slug: "logistics", title: "Shipping", zone: "z4", blurb: "Port queues, customs delays and the best way to ship a part." },
  { slug: "compliance", title: "Paperwork checks", zone: "z5", blurb: "Check certificates, spot suspicious parts and trace where a part came from." },
  { slug: "model-ops", title: "Model health", zone: "z5", blurb: "How trustworthy each prediction is, and when it is not." },
  { slug: "copilot", title: "Ask & reports", zone: "z5", blurb: "Ask questions in plain words and read the daily briefing." },
  { slug: "settings", title: "Airline & team", zone: "z5", blurb: "Set your airline and fleet, and manage who can sign in." },
];
