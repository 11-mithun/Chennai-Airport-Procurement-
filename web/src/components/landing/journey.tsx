"use client";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import Image from "next/image";
import { useState } from "react";
import { Reveal } from "./reveal";

export const STOPS = [
  { id: "A", title: "Storage racks", text: "Spare parts wait on shelves until they are needed. MAA-Procure checks what is in stock so a part is not ordered twice, or missed.", at: [[12.7, 11.8]] },
  { id: "B", title: "Conveyors and sorting", text: "Parts are sorted and moved through the hall. Queues here are one reason deliveries can take longer than promised.", at: [[14.9, 32.7]] },
  { id: "C", title: "Packing and handover", text: "Boxes are prepared for the next leg. This is where paperwork is checked, so a certificate that does not match the part is caught early.", at: [[38, 48.1]] },
  { id: "D", title: "Metro cargo car", text: "The last leg into the city can run on a metro cargo car. The app compares it with road and air when you choose how to ship.", at: [[21.7, 57.8]] },
  { id: "E", title: "Freight trains and containers", text: "Containers arrive by rail from the port. The app tracks port queues and customs delays, which are the usual reasons for late arrivals.", at: [[56.3, 38.6], [71.7, 30.6]] },
  { id: "G", title: "City unloading zone", text: "The shipment reaches the city boundary before the final delivery. The app also learns how long this last stretch really takes.", at: [[82.8, 31.5]] },
] as const;

/** One illustrated journey with clickable stops. Works with mouse, touch and keyboard, and the same stops are listed beside it. */
export function Journey() {
  const [sel, setSel] = useState<string>("A"); const reduce = useReducedMotion(); const cur = STOPS.find((s) => s.id === sel)!;
  return (
    <section id="journey" className="scroll-mt-16 bg-[var(--panel)] py-24 md:py-32">
      <div className="mx-auto max-w-7xl px-5 md:px-8">
        <Reveal><div className="max-w-2xl"><p className="mb-3 text-sm font-semibold tracking-wide text-[var(--muted)] uppercase">Where parts travel</p><h2 className="text-balance text-4xl leading-tight font-semibold md:text-5xl">Follow a part from the supplier to the hangar.</h2><p className="mt-4 text-lg text-[var(--muted)]">A part passes through many hands before it is fitted. Delays can happen at every stop. Select a point to see what MAA-Procure does there.</p></div></Reveal>
        <div className="mt-12 grid gap-8 lg:grid-cols-[1.7fr_1fr]">
          <Reveal><div className="relative overflow-hidden rounded-3xl border border-[var(--line)] shadow-xl">
            <Image src="/images/metro-cargo.webp" alt="Illustration of a cargo hall with conveyors, a metro cargo car, freight trains and a port in the background" width={1024} height={559} sizes="(min-width: 1024px) 60vw, 100vw" className="block h-auto w-full" />
            {STOPS.flatMap((s) => s.at.map(([x, y], k) => (
              <button key={`${s.id}${k}`} type="button" aria-label={`${s.title}`} aria-pressed={sel === s.id} onClick={() => setSel(s.id)} onMouseEnter={() => setSel(s.id)} style={{ left: `${x}%`, top: `${y}%` }}
                className={`absolute grid size-9 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full text-sm font-bold shadow-lg transition-[transform,background-color,color] duration-150 hover:scale-110 active:scale-95 ${sel === s.id ? "bg-[var(--primary)] text-white" : "bg-[var(--panel)] backdrop-blur-md text-[var(--ink)]"}`}>
                {!reduce && sel === s.id && <motion.span aria-hidden className="absolute inset-0 rounded-full bg-[var(--a2)]" initial={{ scale: 1, opacity: 0.6 }} animate={{ scale: 2.1, opacity: 0 }} transition={{ duration: 1.5, repeat: Infinity }} />}<span className="relative">{s.id}</span></button>)))}
          </div></Reveal>
          <div className="grid content-start gap-3">
            <AnimatePresence mode="wait"><motion.div key={cur.id} className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] backdrop-blur-md p-6 shadow-sm" initial={reduce ? false : { opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }} role="status">
              <p className="text-sm font-semibold text-[var(--muted)]">Stop {cur.id}</p><h3 className="mt-1 text-2xl font-semibold">{cur.title}</h3><p className="mt-3 text-lg leading-relaxed text-[var(--muted)]">{cur.text}</p></motion.div></AnimatePresence>
            <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-2">{STOPS.map((s) => <li key={s.id}><button type="button" onClick={() => setSel(s.id)} aria-pressed={sel === s.id} className={`w-full rounded-xl border px-3.5 py-2.5 text-left text-sm transition-[transform,background-color,border-color] duration-150 active:scale-[0.97] ${sel === s.id ? "border-[var(--cta)] bg-[var(--panel)] backdrop-blur-md font-semibold shadow-sm" : "border-[var(--line)] bg-[var(--panel)] hover:bg-[var(--panel)] backdrop-blur-md"}`}><span className="mr-2 font-bold">{s.id}</span>{s.title}</button></li>)}</ul>
            <p className="text-xs text-[var(--muted)]">Illustration for explanation only.</p>
          </div>
        </div>
      </div>
    </section>
  );
}
