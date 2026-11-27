"use client";
import { motion, useReducedMotion, useScroll, useTransform } from "framer-motion";
import Image from "next/image";
import Link from "next/link";
import { useRef } from "react";
import { Icon } from "./reveal";

const FACTS = ["Explains every result in plain words", "Shows how sure it is, not just a number", "You decide; the app recommends and keeps a record"];

/** Hero: headline on the left; on the right a photo container that drops in, with parallax on scroll and floating example cards. */
export function Hero() {
  const reduce = useReducedMotion(); const ref = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end start"] });
  const y = useTransform(scrollYProgress, [0, 1], ["0%", "14%"]); const scale = useTransform(scrollYProgress, [0, 1], [1.06, 1.18]);
  const float = (d: number) => (reduce ? {} : { animate: { y: [0, -7, 0] }, transition: { duration: 5 + d, repeat: Infinity, ease: "easeInOut" as const } });
  return (
    <section id="top" ref={ref} className="relative mx-auto grid min-h-dvh max-w-7xl items-center gap-12 px-5 pt-28 pb-16 md:px-8 lg:grid-cols-[1.05fr_1fr] lg:gap-16">
      <div className="grid gap-7">
        <motion.p className="w-fit rounded-full border border-[var(--line)] bg-[var(--panel)] backdrop-blur-md px-3.5 py-1.5 text-sm text-[var(--muted)] shadow-sm" initial={reduce ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>For airport spare-part teams · Chennai (MAA)</motion.p>
        <motion.h1 className="text-balance text-(length:--fs-hero) leading-[1.02] font-semibold" initial={reduce ? false : { opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.18, duration: 0.7, ease: [0.22, 1, 0.36, 1] }}>Order the right part at the right time.</motion.h1>
        <motion.p className="max-w-xl text-lg leading-relaxed text-[var(--muted)] md:text-xl" initial={reduce ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3, duration: 0.7 }}>MAA-Procure watches engine health, learns how long deliveries really take, and suggests when to place each order, so fewer aircraft are left waiting for a part.</motion.p>
        <motion.div className="flex flex-col gap-3 sm:flex-row" initial={reduce ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.42 }}>
          <Link href="/login" className="inline-flex h-13 w-full items-center justify-center gap-2 rounded-xl bg-[var(--cta)] px-7 text-base font-medium text-[var(--cta-ink)] shadow-md sm:w-auto transition-[transform,box-shadow,background-color] duration-150 hover:-translate-y-0.5 hover:bg-[oklch(0.9_0.12_85)] hover:shadow-lg active:translate-y-0 active:scale-[0.97]">Open the app <Icon name="arrow" className="size-4" /></Link>
          <a href="#how" className="inline-flex h-13 w-full items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] backdrop-blur-md px-7 text-base font-medium shadow-sm sm:w-auto transition-[transform,box-shadow] duration-150 hover:-translate-y-0.5 hover:shadow-md active:scale-[0.97]">See how it works</a>
        </motion.div>
        <motion.ul className="grid gap-2.5 text-[0.95rem] text-[var(--muted)]" initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.6 }}>
          {FACTS.map((f) => <li key={f} className="flex items-center gap-2.5"><span aria-hidden className="grid size-5 place-items-center rounded-full bg-[var(--a1)] text-[var(--ink)]"><Icon name="check" className="size-3" /></span>{f}</li>)}
        </motion.ul>
      </div>
      <motion.div className="relative" initial={reduce ? false : { opacity: 0, y: -110, rotate: -2.5 }} animate={{ opacity: 1, y: 0, rotate: 0 }} transition={{ type: "spring", stiffness: 70, damping: 14, delay: 0.25 }}>
        <div className="relative aspect-[5/4] overflow-hidden rounded-[2rem] border border-white/20 bg-slate-800 shadow-[0_30px_80px_-30px_oklch(0.25_0.04_255/0.55)]">
          <motion.div className="absolute inset-0" style={reduce ? undefined : { y, scale }}><Image src="/images/airport-terminal.webp" alt="A cargo aircraft being unloaded at the Chennai airport cargo terminal" fill loading="eager" fetchPriority="high" sizes="(min-width: 1024px) 48vw, 100vw" className="object-cover" /></motion.div>
          <div aria-hidden className="absolute inset-0 bg-gradient-to-t from-black/45 via-transparent to-transparent" />
        </div>
        <motion.div aria-hidden className="absolute -top-5 left-3 rounded-2xl border border-white/20 bg-[var(--panel)] p-4 shadow-xl backdrop-blur sm:-left-8" {...float(0)}>
          <p className="text-xs font-medium tracking-wide text-[var(--muted)] uppercase">Example · when to order</p><p className="mt-1 text-xl font-semibold">Order by Tue 14 Nov</p><p className="text-sm text-[var(--muted)]">after that, the part may arrive late</p></motion.div>
        <motion.div aria-hidden className="absolute -right-3 bottom-24 hidden rounded-2xl border border-white/20 bg-[var(--panel)] p-4 shadow-xl backdrop-blur sm:block sm:-right-8" {...float(1)}>
          <p className="text-xs font-medium tracking-wide text-[var(--muted)] uppercase">Example · delivery</p><p className="mt-1 text-xl font-semibold">9 to 15 days</p>
          <div className="mt-2 h-2 w-44 rounded-full bg-white/15"><motion.div className="h-2 rounded-full bg-[var(--a2)]" initial={reduce ? false : { width: 0 }} animate={{ width: "62%" }} transition={{ delay: 1, duration: 1.1 }} style={{ marginLeft: "20%" }} /></div><p className="mt-1.5 text-sm text-[var(--muted)]">supplier promised 12</p></motion.div>
        <motion.div aria-hidden className="absolute bottom-5 left-5 rounded-2xl border border-white/20 bg-[rgb(5_9_19/0.84)] px-4 py-3 text-white backdrop-blur-md" {...float(2)}>
          <p className="text-xs tracking-wide uppercase opacity-80">Example · risk of a grounded aircraft</p><p className="text-lg font-semibold">12% <span className="font-normal opacity-80">→</span> 3% if ordered today</p></motion.div>
      </motion.div>
    </section>
  );
}
