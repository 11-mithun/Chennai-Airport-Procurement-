"use client";
import { motion, useReducedMotion } from "framer-motion";
import Link from "next/link";
import { Icon, Reveal } from "./reveal";

const FEATURES = [
  { icon: "pulse", title: "Engine health", text: "See which engines are drifting from normal, and how much life each part has left." },
  { icon: "clock", title: "Order timing", text: "The latest safe day to order, with what could change it and what happens if you wait." },
  { icon: "truck", title: "Real delivery times", text: "How long each supplier really takes, compared with what they promise." },
  { icon: "network", title: "Supplier map", text: "Who supplies whom, and which suppliers are weak points if something goes wrong." },
  { icon: "tag", title: "Price checks", text: "What a part should cost, price trends, and offers that look unusually high." },
  { icon: "file", title: "Paperwork checks", text: "Read certificates, flag suspicious parts, and trace where a part came from." },
] as const;

/** Six feature cards that lift and brighten on hover. */
export function Features() {
  const reduce = useReducedMotion();
  return (
    <section id="features" className="mx-auto max-w-7xl scroll-mt-16 px-5 py-24 md:px-8 md:py-32">
      <Reveal><div className="max-w-2xl"><p className="mb-3 text-sm font-semibold tracking-wide text-[var(--muted)] uppercase">What you get</p><h2 className="text-balance text-4xl leading-tight font-semibold md:text-5xl">Everything a spare-parts team needs, in one place.</h2></div></Reveal>
      <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map((f, i) => (
          <motion.article key={f.title} className="group rounded-2xl border border-[var(--line)] bg-[var(--panel)] backdrop-blur-md p-7 shadow-sm" initial={reduce ? false : { opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }} transition={{ delay: (i % 3) * 0.08, duration: 0.5 }} whileHover={reduce ? undefined : { y: -4 }}>
            <span aria-hidden className="grid size-11 place-items-center rounded-xl bg-[var(--a1)] text-[var(--ink)] transition-transform duration-200 group-hover:scale-110 group-hover:-rotate-3"><Icon name={f.icon} className="size-5" /></span>
            <h3 className="mt-5 text-xl font-semibold">{f.title}</h3><p className="mt-2 leading-relaxed text-[var(--muted)]">{f.text}</p>
          </motion.article>
        ))}
      </div>
    </section>
  );
}

const TRUST = [
  ["Every forecast shows a range", "A single number can look more certain than it is. The app shows how wide the uncertainty is, so you can judge for yourself."],
  ["It tells you when a model is not good enough", "If a prediction is no better than a simple guess, the app switches to the simple method and says so, instead of pretending."],
  ["People stay in charge", "The app recommends. A person approves, delays or declines, and every decision is recorded."],
] as const;

export function Trust() {
  return (
    <section className="mx-auto max-w-7xl px-5 pb-24 md:px-8 md:pb-32">
      <Reveal><div className="rounded-[2rem] border border-[var(--line)] bg-[var(--panel)] backdrop-blur-md p-8 shadow-sm md:p-12">
        <div className="grid gap-10 lg:grid-cols-[1fr_1.6fr]"><div><p className="mb-3 text-sm font-semibold tracking-wide text-[var(--muted)] uppercase">Honest by design</p><h2 className="text-balance text-3xl leading-tight font-semibold md:text-4xl">We show our work.</h2><p className="mt-4 text-[var(--muted)]">This version runs on simulated data, not on a real airline&apos;s records, and the app says so wherever it matters.</p></div>
          <ul className="grid gap-6 sm:grid-cols-3">{TRUST.map(([t, d]) => <li key={t}><span aria-hidden className="mb-3 grid size-9 place-items-center rounded-full bg-[var(--a1)]"><Icon name="check" className="size-4" /></span><h3 className="font-semibold">{t}</h3><p className="mt-2 text-sm leading-relaxed text-[var(--muted)]">{d}</p></li>)}</ul></div>
      </div></Reveal>
    </section>
  );
}

/** Closing call to action over the glass-tiles shader (amber light behind navy glass, matching the product colours). */
export function CtaBand() {
  return (
    <section className="mx-auto max-w-7xl px-5 pb-24 md:px-8 md:pb-32">
      <Reveal><div className="rounded-[2rem] border border-white/15 bg-[var(--panel)] shadow-2xl backdrop-blur-md">
        <div className="grid place-items-center px-6 py-12 text-center">
          <div className="max-w-2xl px-2 py-2 md:px-10"><h2 className="text-balance text-3xl leading-tight font-semibold text-white sm:text-4xl md:text-5xl">See the next order before it becomes a problem.</h2><p className="mt-4 text-lg text-white/85">Open the app and explore the engines, suppliers and orders yourself.</p>
            <div className="mt-8 flex flex-col justify-center gap-3 sm:flex-row"><Link href="/login" className="inline-flex h-13 justify-center items-center gap-2 rounded-xl bg-[var(--cta)] px-7 text-base font-medium text-[var(--cta-ink)] shadow-lg transition-[transform,box-shadow] duration-150 hover:-translate-y-0.5 hover:shadow-xl active:translate-y-0 active:scale-[0.97]">Open the app <Icon name="arrow" className="size-4" /></Link>
              <a href="#how" className="inline-flex h-13 items-center justify-center rounded-xl border border-white/30 px-7 text-base font-medium text-white transition-[transform,background-color] duration-150 hover:bg-white/10 active:scale-[0.97]">How it works</a></div></div>
        </div>
      </div></Reveal>
    </section>
  );
}
