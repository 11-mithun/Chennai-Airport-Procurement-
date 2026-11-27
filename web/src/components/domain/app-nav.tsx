"use client";
import { motion, useReducedMotion } from "framer-motion";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { PAGES, ZONES } from "@/theme/zones";
import { cn } from "@/lib/utils";

/** Sidebar: 17 pages in 5 plain-language groups. Roomy hit areas, hover feedback, and a pill that slides to the current page. */
export function AppNav({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname(); const reduce = useReducedMotion();
  return (
    <nav aria-label="Pages" className="grid content-start gap-7 pb-6 text-[0.95rem]">
      {(["z1", "z2", "z3", "z4", "z5"] as const).map((z) => (
        <div key={z} data-zone={z}>
          <p className="mb-2 flex items-center gap-2 px-3 text-[0.7rem] font-semibold tracking-[0.12em] text-[var(--muted)] uppercase"><span aria-hidden className="size-1.5 rounded-full" style={{ background: "var(--zone)" }} />{ZONES[z].name}</p>
          <ul className="grid gap-1">
            {PAGES.filter((p) => p.zone === z).map((p) => {
              const active = path === `/app/${p.slug}`;
              return (
                <li key={p.slug}>
                  <Link href={`/app/${p.slug}`} onClick={onNavigate} aria-current={active ? "page" : undefined}
                    className={cn("group relative flex items-center rounded-xl px-3 py-2.5 transition-[color,transform] duration-150 active:scale-[0.98]", active ? "font-semibold text-[var(--ink)]" : "text-[var(--muted)] hover:text-[var(--ink)]")}>
                    {active && <motion.span layoutId="nav-pill" aria-hidden className="absolute inset-0 rounded-xl border border-[var(--line)] bg-white shadow-sm" transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 520, damping: 40 }} />}
                    {!active && <span aria-hidden className="absolute inset-0 rounded-xl bg-black/[0.045] opacity-0 transition-opacity duration-150 group-hover:opacity-100" />}
                    <span className="relative">{p.title}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}
