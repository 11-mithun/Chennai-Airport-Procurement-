"use client";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useId, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

const GLOSS = {
  anomaly: { term: "Unusual behaviour", def: "Readings that look unlike what this engine normally does. It is a prompt to take a look, not a diagnosis." },
  auc: { term: "Accuracy score (AUC)", def: "A score from 0.50 (no better than a coin flip) to 1.00 (perfect) for how well a prediction tells two outcomes apart." },
  basestock: { term: "Target stock level", def: "The number of spares to hold so that a part is usually on the shelf when it is needed." },
  cmapss: { term: "NASA engine data", def: "A public NASA dataset of engines run until they failed. We use it to check the life forecasts against real data." },
  conformal: { term: "Re-checked range", def: "A range that is re-tested against recent results, so it really holds about as often as it claims (the technical name is conformal)." },
  cvar: { term: "Cost in the worst cases", def: "The average cost in the 5 worst cases out of 100. It shows how bad things can get, not just the average (CVaR)." },
  deviance: { term: "Fit score (deviance)", def: "How well a model matches what actually happened. Lower is better." },
  embed: { term: "Similarity summary", def: "A short list of numbers that describes a supplier or part, so that similar ones can be found." },
  epsilon: { term: "Privacy leakage (epsilon)", def: "How much a shared result could reveal about any one airline. Lower means more private." },
  gated: { term: "Model held back", def: "The prediction was not clearly better than a simple guess, so the app uses the simple method and tells you." },
  hhi: { term: "Concentration (HHI)", def: "How much spending sits with one or two suppliers. Higher means more dependence on a few." },
  psi: { term: "Shift score (PSI)", def: "How far today's data has moved from the data the model learned from. Above about 0.2 is a notable shift and the model may be out of date." },
  rl: { term: "Learned ordering rule", def: "A rule found by trying many simulated situations and keeping what worked best (reinforcement learning)." },
  rotable: { term: "Repairable part (rotable)", def: "An expensive part that is repaired and reused instead of thrown away." },
  rul: { term: "Flights left (RUL)", def: "Remaining useful life: how many more flights a part is expected to last before it should be replaced." },
  silhouette: { term: "Group clarity score", def: "A score from -1 to 1 for how clearly separated the groups are. Higher is clearer." },
} as const;
export type GlossKey = keyof typeof GLOSS;

const BASE_TERMS: [string, string][] = [
  ["AOG (aircraft on ground)", "An aircraft that cannot fly because a part is missing. It is the costly outcome this app tries to prevent."],
  ["Lead time", "How many days pass between placing an order and the part arriving. The supplier promises one number; we learn the real one."],
  ["The Gap", "The time between when a part is expected to wear out and when a new one would arrive. If the Gap is closing, it is time to order."],
  ["Order window", "The range of days in which placing an order still gets the part there in time."],
  ["Purchase order (PO)", "A confirmed order sent to a supplier."],
  ["Uncertainty range", "Where we expect the real value to fall about 8 times out of 10. A wide range means we are less sure."],
  ["Single point of failure", "A supplier many others depend on, with no easy alternative. If it fails, the problem spreads."],
  ["Quality report", "A defect or malfunction report filed about a part (an SDR in aviation)."],
  ["RFQ / tender", "A request asking suppliers to quote a price and delivery time."],
  ["Chance of grounding", "The estimated probability that an aircraft is grounded because a part is missing (P(AOG) in technical reports)."],
  ["Ranking-quality score (NDCG)", "How well a ranked list puts the best choices first. Higher is better."],
  ["Better-than-average score (Brier skill)", "How much more accurate a prediction is than always using the overall average rate. Above zero means it adds value."],
];
export const TERMS: [string, string][] = [...BASE_TERMS, ...Object.values(GLOSS).map((g): [string, string] => [g.term, g.def])];

/** Inline hint: a dotted-underline word that explains itself on hover, keyboard focus or tap. Esc dismisses it. */
export function Term({ k, children }: { k: GlossKey; children: ReactNode }) {
  const id = useId(); const g = GLOSS[k];
  return (
    <span className="term-wrap" onKeyDown={(e) => { if (e.key === "Escape") (e.currentTarget.firstElementChild as HTMLElement | null)?.blur(); }}>
      <span tabIndex={0} className="term" aria-describedby={id}>{children}</span>
      <span role="tooltip" id={id} className="term-tip"><b>{g.term}.</b> {g.def}</span>
    </span>
  );
}

/** Header button that opens a plain-language explanation of every technical term used in the app. */
export function GlossaryButton() {
  const [open, setOpen] = useState(false);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false); document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k); }, []);
  return (
    <>
      <Button size="sm" variant="glass" onClick={() => setOpen(true)} aria-haspopup="dialog">What do these words mean?</Button>
      <AnimatePresence>
        {open && (
          <motion.div className="fixed inset-0 z-[50] grid place-items-center p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <button aria-label="Close" className="absolute inset-0 cursor-default bg-black/30 backdrop-blur-[2px]" onClick={() => setOpen(false)} />
            <motion.div role="dialog" aria-modal="true" aria-labelledby="gloss-h" className="scrim glass relative max-h-[85dvh] w-full max-w-2xl overflow-y-auto p-6 sm:p-8" initial={{ opacity: 0, y: 16, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8 }} transition={{ type: "spring", stiffness: 380, damping: 32 }}>
              <div className="mb-5 flex items-start justify-between gap-4"><h2 id="gloss-h" className="text-2xl font-semibold">Plain-language guide</h2><Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Close</Button></div>
              <dl className="grid gap-4">{TERMS.map(([t, d]) => <div key={t}><dt className="font-semibold">{t}</dt><dd className="text-[var(--muted)]">{d}</dd></div>)}</dl>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
