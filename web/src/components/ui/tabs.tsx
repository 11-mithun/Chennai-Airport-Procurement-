"use client";
import { motion, useReducedMotion } from "framer-motion";
import { useId, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";
export interface TabDef { id: string; label: string; content: ReactNode }
/** Accessible tab list (roving arrow keys). The selected pill glides between tabs. @param tabs ids, labels and panels */
export function Tabs({ tabs, initial }: { tabs: TabDef[]; initial?: string }) {
  const [cur, setCur] = useState(initial ?? tabs[0]?.id); const uid = useId(); const reduce = useReducedMotion();
  const move = (d: number) => { const i = tabs.findIndex((t) => t.id === cur); const n = tabs[(i + d + tabs.length) % tabs.length]; if (n) setCur(n.id); };
  return (
    <div>
      <div role="tablist" className="inline-flex max-w-full flex-wrap gap-1 rounded-2xl border border-[var(--line)] bg-black/[0.035] p-1" onKeyDown={(e) => { if (e.key === "ArrowRight") move(1); if (e.key === "ArrowLeft") move(-1); }}>
        {tabs.map((t) => (
          <button key={t.id} role="tab" id={`tab-${t.id}`} aria-selected={cur === t.id} aria-controls={`panel-${t.id}`} tabIndex={cur === t.id ? 0 : -1} onClick={() => setCur(t.id)}
            className={cn("relative rounded-xl px-4 py-2 text-sm font-medium transition-colors duration-150 active:scale-[0.97]", cur === t.id ? "text-[var(--ink)]" : "text-[var(--muted)] hover:text-[var(--ink)]")}>
            {cur === t.id && <motion.span layoutId={`tab-pill-${uid}`} className="absolute inset-0 rounded-xl border border-[var(--line)] bg-white shadow-sm" transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 500, damping: 38 }} />}
            <span className="relative">{t.label}</span>
          </button>
        ))}
      </div>
      {tabs.map((t) => <div key={t.id} role="tabpanel" id={`panel-${t.id}`} aria-labelledby={`tab-${t.id}`} hidden={cur !== t.id} className="pt-6">{cur === t.id && t.content}</div>)}
    </div>
  );
}
