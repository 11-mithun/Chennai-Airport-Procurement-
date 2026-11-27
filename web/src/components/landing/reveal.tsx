"use client";
import { motion, useReducedMotion } from "framer-motion";
import type { ReactNode } from "react";

/** Fades and lifts its content in once, when it scrolls into view. No motion for people who prefer reduced motion. */
export function Reveal({ children, delay = 0, className = "", y = 24 }: { children: ReactNode; delay?: number; className?: string; y?: number }) {
  const reduce = useReducedMotion();
  return <motion.div className={className} initial={reduce ? false : { opacity: 0, y }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-80px" }} transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }}>{children}</motion.div>;
}

const ICONS: Record<string, string> = {
  pulse: "M3 12h4l2-6 4 12 2-6h6", clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  truck: "M3 7h11v9H3zM14 10h4l3 3v3h-7zM7 19.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM17 19.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z",
  network: "M12 6a2.2 2.2 0 1 0 0-4.4A2.2 2.2 0 0 0 12 6zM5 22a2.2 2.2 0 1 0 0-4.4A2.2 2.2 0 0 0 5 22zM19 22a2.2 2.2 0 1 0 0-4.4A2.2 2.2 0 0 0 19 22zM12 6v5M12 11l-7 6M12 11l7 6",
  tag: "M3 12V4h8l10 10-8 8L3 12zM7.5 8h.01", file: "M6 2h8l5 5v15H6zM14 2v5h5M9 14l2 2 4-4", chat: "M4 5h16v11H9l-5 4V5z", check: "M5 12.5l4.5 4.5L19 7.5", arrow: "M5 12h14M13 6l6 6-6 6",
};
export function Icon({ name, className = "size-5" }: { name: keyof typeof ICONS | string; className?: string }) {
  return <svg aria-hidden viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={ICONS[name] ?? ""} /></svg>;
}
