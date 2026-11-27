"use client";
import { motion, useMotionValueEvent, useScroll } from "framer-motion";
import Link from "next/link";
import { useState } from "react";
import { Icon } from "./reveal";

const LINKS = [["How it works", "#how"], ["Where parts travel", "#journey"], ["What you get", "#features"], ["Questions", "#faq"]] as const;

/** Sticky top bar. Turns solid after the first scroll. */
export function LandingNav() {
  const { scrollY } = useScroll(); const [solid, setSolid] = useState(false);
  useMotionValueEvent(scrollY, "change", (v) => setSolid(v > 16));
  return (
    <motion.header className={`fixed inset-x-0 top-0 z-[40] transition-[background-color,border-color,box-shadow] duration-300 ${solid ? "border-b border-[var(--line)] bg-[var(--panel)] shadow-sm backdrop-blur" : "border-b border-transparent"}`} initial={{ y: -40, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ duration: 0.5 }}>
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 md:px-8">
        <a href="#top" className="flex items-center gap-2.5 font-semibold tracking-tight"><span aria-hidden className="grid size-8 place-items-center rounded-lg bg-[var(--cta)] text-[var(--cta-ink)]"><Icon name="arrow" className="size-4 -rotate-45" /></span>MAA-Procure</a>
        <nav aria-label="Sections" className="hidden gap-1 md:flex">{LINKS.map(([l, h]) => <a key={h} href={h} className="rounded-lg px-3.5 py-2 text-sm text-[var(--muted)] transition-colors hover:bg-white/10 hover:text-[var(--ink)] active:scale-[0.97]">{l}</a>)}</nav>
        <Link href="/login" className="inline-flex h-10 items-center gap-2 rounded-xl bg-[var(--cta)] px-5 text-sm font-medium text-[var(--cta-ink)] shadow-sm transition-[transform,box-shadow,background-color] duration-150 hover:-translate-y-px hover:bg-[oklch(0.9_0.12_85)] hover:shadow-md active:translate-y-0 active:scale-[0.96]">Open the app</Link>
      </div>
    </motion.header>
  );
}
