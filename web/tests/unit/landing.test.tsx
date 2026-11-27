import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CtaBand, Features, Trust } from "@/components/landing/features";
import { FAQ, Faq, Footer } from "@/components/landing/faq";
import { HowItWorks, STEPS } from "@/components/landing/how-it-works";
import { Journey, STOPS } from "@/components/landing/journey";
import { Hero } from "@/components/landing/hero";

class Obs { observe() {} disconnect() {} unobserve() {} }
vi.stubGlobal("IntersectionObserver", Obs); vi.stubGlobal("ResizeObserver", Obs);
vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
vi.mock("next/image", () => ({ default: ({ fill: _f, priority: _p, ...p }: Record<string, unknown>) => <img alt={String(p.alt ?? "")} src={String(p.src)} /> }));
afterEach(cleanup);

describe("landing page", () => {
  it("hero states the product in plain words and links to the app", () => {
    render(<Hero />); expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(/Order the right part at the right time/);
    expect(screen.getByRole("link", { name: /Open the app/ }).getAttribute("href")).toBe("/login"); expect(screen.getAllByText(/Example/).length).toBeGreaterThan(0);
  });
  it("timeline lists all five steps in order", () => {
    render(<HowItWorks />); expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(STEPS.map((s) => s.title));
  });
  it("journey: choosing a stop shows its explanation", async () => {
    render(<Journey />); fireEvent.click(screen.getAllByRole("button", { name: /Packing and handover/ })[0]!);
    await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/paperwork is checked/)); expect(STOPS.length).toBe(6);
    fireEvent.click(screen.getAllByRole("button", { name: /Metro cargo car/ })[0]!); await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/metro cargo car/i));
  });
  it("is honest that the data is simulated, and explains the safeguards", () => {
    render(<><Trust /><Faq /><Footer /></>); expect(screen.getByText(/runs on simulated data/)).toBeTruthy(); expect(FAQ[0].a).toMatch(/simulated/i);
    expect(screen.getByText(/switches to the simple method/)).toBeTruthy(); expect(screen.getByText(/all fleet, supplier and shipment data are simulated/)).toBeTruthy();
  });
  it("feature cards and the call to action render without WebGL (jsdom has none)", () => {
    render(<><Features /><CtaBand /></>); expect(screen.getAllByRole("article").length).toBe(6); expect(screen.getAllByRole("link", { name: /Open the app/ }).length).toBeGreaterThan(0);
  });
});
