"use client";
import { create } from "zustand";
interface T { id: number; text: string; tone: "ok" | "bad" }
export const useToasts = create<{ items: T[]; push: (text: string, tone?: T["tone"]) => void; dismiss: (id: number) => void }>((set) => ({
  items: [], push: (text, tone = "ok") => { const id = Date.now() + Math.random(); set((s) => ({ items: [...s.items, { id, text, tone }].slice(-4) })); setTimeout(() => set((s) => ({ items: s.items.filter((i) => i.id !== id) })), 4500); },
  dismiss: (id) => set((s) => ({ items: s.items.filter((i) => i.id !== id) })),
}));
/** Polite live-region toast stack. Mount once in the app shell. */
export function Toaster() {
  const { items, dismiss } = useToasts();
  return (
    <div aria-live="polite" className="fixed right-4 bottom-4 grid gap-2" style={{ zIndex: "var(--z-toast)" }}>
      {items.map((t) => <button key={t.id} onClick={() => dismiss(t.id)} className={`glass rounded-2xl px-4 py-2 text-left text-sm ${t.tone === "bad" ? "text-rose-900" : ""}`}>{t.text}</button>)}
    </div>
  );
}
