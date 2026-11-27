"use client";
import { AnimatePresence, motion } from "framer-motion";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { ApiError, api } from "@/lib/api";
import { OperatorSchema } from "@/lib/schemas";
import { LiveBridge, Providers, useMe } from "@/lib/providers";
import { AppNav } from "./app-nav";
import { CommandPalette } from "./command-palette";
import { GlossaryButton } from "./glossary";
import { LiveIndicator } from "./live-indicator";
import { PartPassport } from "./part-passport";
import { TimeScrubber } from "./time-scrubber";
import { Button } from "@/components/ui/button";
import { Toaster } from "@/components/ui/toast";

export const PassportContext = { open: (_id: number) => {} };
const ROLE: Record<string, string> = { admin: "Administrator", procurement_manager: "Procurement manager", buyer: "Buyer", planner: "Planner", quality_lead: "Quality lead", auditor: "Auditor" };

function Brand() {
  return (
    <div className="flex items-center gap-3 px-3">
      <span aria-hidden className="grid size-9 place-items-center rounded-xl bg-[var(--primary)] text-white shadow-sm"><svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M10.5 13.5 3 11l1.5-1.5 9 .5 4.5-4.5a1.8 1.8 0 0 1 2.5 2.5L16.5 12.5l.5 9-1.5 1.5-2.5-7.5-3.5 3.5-1-2 1-3z" /></svg></span>
      <div><p className="leading-none font-semibold tracking-tight">MAA-Procure</p><p className="mt-1 text-xs text-[var(--muted)]">Spare-part planning</p></div>
    </div>
  );
}

function Gate({ children }: { children: ReactNode }) {
  const me = useMe(); const op = useQuery({ queryKey: ["operator"], queryFn: () => api("/api/operator", OperatorSchema), enabled: !!me.data, staleTime: 60_000 }); const router = useRouter(); const path = usePathname(); const [part, setPart] = useState<number | null>(null); const [menu, setMenu] = useState(false);
  useEffect(() => { PassportContext.open = setPart; }, []);
  useEffect(() => { if (me.error instanceof ApiError && me.error.status === 401) router.replace("/login"); }, [me.error, router]);
  useEffect(() => { setMenu(false); }, [path]);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false); document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k); }, []);
  if (!me.data) return <div className="grid min-h-dvh place-items-center"><p className="animate-pulse text-[var(--muted)]">Loading…</p></div>;
  return (
    <div className="grid min-h-dvh md:grid-cols-[17.5rem_1fr]">
      <aside aria-label="Main navigation" className="hidden border-r border-[var(--line)] bg-white/70 px-4 py-6 backdrop-blur md:sticky md:top-0 md:block md:h-dvh md:overflow-y-auto"><div className="mb-8"><Brand /></div><AppNav /></aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-[20] flex flex-wrap items-center gap-x-4 gap-y-3 border-b border-[var(--line)] bg-[var(--bg)]/85 px-4 py-3 backdrop-blur md:px-8">
          <Button size="sm" variant="glass" className="md:hidden" aria-label="Open menu" aria-expanded={menu} onClick={() => setMenu(true)}>Menu</Button>
          <LiveIndicator /><div className="order-last w-full sm:order-none sm:w-auto sm:flex-1"><TimeScrubber /></div>
          <div className="ml-auto flex items-center gap-3">{op.data && <span className="hidden items-center gap-1.5 rounded-xl border border-amber-200 bg-amber-50 px-3 py-1.5 text-sm font-medium text-amber-950 md:flex" title="The airline this workspace is set up for. Change it under Airline & team.">✈ {op.data.operator.airline} · {op.data.operator.base}</span>}<div className="hidden lg:block"><GlossaryButton /></div>
            <div className="flex items-center gap-2.5 rounded-xl border border-[var(--line)] bg-white px-3 py-1.5 text-sm shadow-sm"><span aria-hidden className="grid size-7 place-items-center rounded-full bg-[var(--a1)] text-xs font-semibold uppercase">{me.data.username.slice(0, 1)}</span>
              <span className="leading-tight"><span className="block font-medium">{me.data.username}</span><span className="block text-xs text-[var(--muted)]">{ROLE[me.data.role] ?? me.data.role}</span></span></div>
            <kbd className="hidden rounded-lg border border-[var(--line)] bg-white px-2 py-1 text-xs text-[var(--muted)] xl:block" title="Search anything">Ctrl K · Search</kbd></div>
        </header>
        <main className="px-4 pb-16 md:px-8">{children}</main>
      </div>
      <AnimatePresence>
        {menu && (
          <motion.div className="fixed inset-0 z-[40] md:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <button aria-label="Close menu" className="absolute inset-0 bg-black/30" onClick={() => setMenu(false)} />
            <motion.aside role="dialog" aria-modal="true" aria-label="Menu" className="absolute inset-y-0 left-0 w-[19rem] max-w-[85vw] overflow-y-auto bg-white px-4 py-6 shadow-2xl" initial={{ x: "-100%" }} animate={{ x: 0 }} exit={{ x: "-100%" }} transition={{ type: "spring", stiffness: 380, damping: 38 }}>
              <div className="mb-6 flex items-center justify-between"><Brand /><Button size="sm" variant="ghost" onClick={() => setMenu(false)}>Close</Button></div><AppNav onNavigate={() => setMenu(false)} /><div className="mt-2 px-3"><GlossaryButton /></div>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
      <CommandPalette onPart={setPart} /><PartPassport partId={part} onClose={() => setPart(null)} /><Toaster />
    </div>
  );
}
/** Authenticated shell: query client, one SSE connection, navigation (with a mobile menu), time scrubber, search palette, Part Passport. */
export function AppShell({ children }: { children: ReactNode }) {
  return <Providers><LiveBridge /><Gate>{children}</Gate></Providers>;
}
