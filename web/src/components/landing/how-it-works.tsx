"use client";
import { AnimatePresence, motion, useInView, useReducedMotion, useScroll, useSpring } from "framer-motion";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { Icon, Reveal } from "./reveal";

export const STEPS = [
  { id: "watch", title: "Watch every engine", text: "The app reads engine sensor data every day and flags the engines that are starting to behave differently from the rest.", img: "/images/airport-terminal.webp", pos: "30% 50%" },
  { id: "forecast", title: "Forecast how long each part will last", text: "For each part it estimates how many more flights are left, and shows a range, so you can see how sure it is.", img: "/images/cargo-hall.webp", pos: "20% 60%" },
  { id: "deliver", title: "Learn how long delivery really takes", text: "Suppliers promise a date. The app learns, from past deliveries, how long each supplier really takes, by road, sea or air.", img: "/images/metro-cargo.webp", pos: "30% 55%" },
  { id: "compare", title: "Compare suppliers and shipping", text: "It weighs price, delivery time and the chance of being late, so the cheapest option is not chosen by accident.", img: "/images/airport-terminal.webp", pos: "85% 60%" },
  { id: "order", title: "Get the day to order", text: "You see one clear recommendation: the latest safe day to order. You approve it, delay it, or say no. Everything is recorded.", img: "/images/cargo-hall.webp", pos: "80% 40%" },
] as const;

const Tag = () => <span className="rounded-full bg-white/5 px-2 py-0.5 text-[0.65rem] font-semibold tracking-wide text-[var(--muted)] uppercase">Example</span>;
const Card = ({ children, className = "" }: { children: React.ReactNode; className?: string }) => <div aria-hidden className={`absolute rounded-2xl border border-white/20 bg-[var(--panel)] p-4 text-sm shadow-2xl backdrop-blur ${className}`}>{children}</div>;
const Bar = ({ w, color, delay = 0 }: { w: string; color: string; delay?: number }) => <div className="h-2 w-full rounded-full bg-white/15"><motion.div className="h-2 rounded-full" style={{ background: color }} initial={{ width: 0 }} animate={{ width: w }} transition={{ delay, duration: 0.9, ease: "easeOut" }} /></div>;

function Overlay({ id }: { id: string }) {
  if (id === "watch") return (
    <Card className="right-5 bottom-5 left-5 grid gap-3 sm:left-auto sm:w-80"><div className="flex items-center justify-between"><b>Engine health</b><Tag /></div>
      {[["ESN-100027", "Healthy", "92%", "oklch(0.7 0.14 160)"], ["ESN-100031", "Keep an eye on it", "61%", "oklch(0.8 0.15 85)"], ["ESN-100019", "Check soon", "34%", "oklch(0.65 0.2 30)"]].map(([n, s, w, c], i) => <div key={n}><div className="mb-1 flex justify-between"><span>{n}</span><span className="text-[var(--muted)]">{s}</span></div><Bar w={w!} color={c!} delay={0.15 * i} /></div>)}</Card>);
  if (id === "forecast") return (
    <Card className="right-5 bottom-5 left-5 sm:left-auto sm:w-80"><div className="mb-2 flex items-center justify-between"><b>Life left on this part</b><Tag /></div>
      <svg viewBox="0 0 240 90" className="w-full" role="presentation"><motion.path d="M5 14 C60 20 110 40 160 58 S220 78 235 82 L235 62 C215 52 170 30 120 22 S40 8 5 8 Z" fill="oklch(0.82 0.14 78 / 0.35)" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.8 }} /><motion.path d="M5 11 C60 18 110 34 160 48 S220 70 235 72" fill="none" stroke="oklch(0.27 0.045 255)" strokeWidth="2.5" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.2 }} /></svg>
      <p className="mt-1">About <b>38 to 61 flights</b> left <span className="text-[var(--muted)]">(the shaded band is the range)</span></p></Card>);
  if (id === "deliver") return (
    <Card className="right-5 bottom-5 left-5 grid gap-3 sm:left-auto sm:w-80"><div className="flex items-center justify-between"><b>Delivery time</b><Tag /></div>
      <div><p className="mb-1 text-[var(--muted)]">Supplier promised</p><Bar w="55%" color="oklch(0.27 0.045 255)" /><p className="mt-1">12 days</p></div>
      <div><p className="mb-1 text-[var(--muted)]">What usually happens</p><div className="h-2 w-full rounded-full bg-white/15"><motion.div className="h-2 rounded-full bg-[var(--a2)]" initial={{ width: 0 }} animate={{ width: "36%" }} style={{ marginLeft: "38%" }} transition={{ duration: 0.9, delay: 0.2 }} /></div><p className="mt-1">9 to 15 days</p></div></Card>);
  if (id === "compare") return (
    <Card className="right-5 bottom-5 left-5 sm:left-auto sm:w-96"><div className="mb-2 flex items-center justify-between"><b>Options for this part</b><Tag /></div>
      <table className="w-full text-left"><thead className="text-xs text-[var(--muted)]"><tr><th className="pb-1 font-medium">Option</th><th className="font-medium">Cost</th><th className="font-medium">Late?</th></tr></thead>
        <tbody>{[["Supplier A · road", "₹ 41,000", "9%", true], ["Supplier B · air", "₹ 49,500", "4%", false], ["Supplier C · sea", "₹ 36,000", "31%", false]].map(([o, c, l, best]) => <tr key={String(o)} className="border-t border-white/10"><td className="py-1.5">{o}{best ? <span className="ml-2 rounded-full bg-[var(--a1)] px-2 py-0.5 text-[0.65rem] font-semibold">Best balance</span> : null}</td><td>{c}</td><td>{l}</td></tr>)}</tbody></table></Card>);
  return (
    <Card className="right-5 bottom-5 left-5 grid gap-3 sm:left-auto sm:w-80"><div className="flex items-center justify-between"><b>Recommendation</b><Tag /></div>
      <p className="text-2xl font-semibold">Order by Tue 14 Nov</p><p className="text-[var(--muted)]">12% chance of a grounded aircraft if you wait a week.</p>
      <div className="flex gap-2"><span className="rounded-lg bg-[var(--cta)] px-3 py-1.5 text-[var(--cta-ink)]">Approve order</span><span className="rounded-lg border border-white/10 px-3 py-1.5">Decide later</span></div></Card>);
}

function Visual({ i }: { i: number }) {
  const s = STEPS[i]!; const reduce = useReducedMotion();
  return (
    <div className="relative aspect-[4/3] overflow-hidden rounded-3xl border border-white/20 bg-slate-800 shadow-[0_30px_70px_-30px_oklch(0.25_0.04_255/0.5)]">
      <AnimatePresence mode="wait">
        <motion.div key={s.id} className="absolute inset-0" initial={reduce ? false : { opacity: 0, scale: 1.05 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.45 }}>
          <motion.div className="absolute inset-0" animate={reduce ? undefined : { scale: [1.04, 1.12] }} transition={{ duration: 14, repeat: Infinity, repeatType: "reverse", ease: "easeInOut" }}><Image src={s.img} alt="" fill sizes="(min-width: 1024px) 48vw, 100vw" className="object-cover" style={{ objectPosition: s.pos }} /></motion.div>
          <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/50 via-black/5 to-transparent" /><Overlay id={s.id} />
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

function StepItem({ i, active, onActive }: { i: number; active: number; onActive: (i: number) => void }) {
  const ref = useRef<HTMLLIElement>(null); const inView = useInView(ref, { margin: "-45% 0px -45% 0px" }); const s = STEPS[i]!;
  useEffect(() => { if (inView) onActive(i); }, [inView, i, onActive]);
  return (
    <li ref={ref} aria-current={active === i ? "step" : undefined} className="relative grid gap-5 py-10 pl-12 lg:min-h-[62vh] lg:content-center">
      <span aria-hidden className={`absolute top-10 left-0 grid size-8 place-items-center rounded-full border text-sm font-semibold transition-colors duration-300 lg:top-1/2 lg:-translate-y-1/2 ${active === i ? "border-[var(--cta)] bg-[var(--primary)] text-white" : "border-[var(--line)] bg-[var(--panel)] backdrop-blur-md text-[var(--muted)]"}`}>{i + 1}</span>
      <div className={`transition-opacity duration-300 ${active === i ? "opacity-100" : "lg:opacity-45"}`}><h3 className="text-2xl font-semibold md:text-3xl">{s.title}</h3><p className="mt-3 max-w-md text-lg leading-relaxed text-[var(--muted)]">{s.text}</p></div>
      <div className="lg:hidden"><Visual i={i} /></div>
    </li>
  );
}

/** Scrolling timeline: the text scrolls, the photo with a mini screen stays pinned and changes with each step. */
export function HowItWorks() {
  const [active, setActive] = useState(0); const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 65%", "end 55%"] }); const grow = useSpring(scrollYProgress, { stiffness: 120, damping: 30 });
  return (
    <section id="how" className="mx-auto max-w-7xl scroll-mt-16 px-5 py-24 md:px-8 md:py-32">
      <Reveal><div className="max-w-2xl"><p className="mb-3 flex items-center gap-2 text-sm font-semibold tracking-wide text-[var(--muted)] uppercase"><Icon name="clock" className="size-4" />How it works</p><h2 className="text-balance text-4xl leading-tight font-semibold md:text-5xl">From engine data to a clear “order by” date, in five steps.</h2></div></Reveal>
      <div ref={ref} className="relative mt-12 grid gap-10 lg:grid-cols-[1fr_1.05fr] lg:gap-16">
        <div className="relative"><div aria-hidden className="absolute top-8 bottom-8 left-4 w-px bg-[var(--line)]"><motion.div className="w-px origin-top bg-[var(--cta)]" style={{ scaleY: grow, height: "100%" }} /></div>
          <ol>{STEPS.map((_, i) => <StepItem key={i} i={i} active={active} onActive={setActive} />)}</ol></div>
        <div className="hidden lg:block"><div className="sticky top-28"><Visual i={active} /><p className="mt-3 text-sm text-[var(--muted)]">The cards on the photo are examples of what you see in the app, not live data.</p></div></div>
      </div>
    </section>
  );
}
