"use client";
import { motion, useReducedMotion } from "framer-motion";
import type { ReactNode } from "react";

/** Page header (group, title, one-line explanation) with a short entrance animation. */
export function PageFrame({ group, title, blurb, children }: { group: string; title: string; blurb: string; children: ReactNode }) {
  const reduce = useReducedMotion();
  return (
    <motion.div className="mx-auto max-w-7xl py-8 md:py-12" initial={reduce ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: "easeOut" }}>
      <header className="mb-8 max-w-3xl md:mb-10"><p className="mb-2 text-sm font-medium text-[var(--muted)]">{group}</p><h1 className="text-(length:--fs-title) leading-tight font-semibold">{title}</h1><p className="mt-3 text-lg text-[var(--muted)]">{blurb}</p></header>
      {children}
    </motion.div>
  );
}
