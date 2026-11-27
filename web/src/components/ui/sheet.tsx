"use client";
import { useEffect, type ReactNode } from "react";
/** Right-side sheet (used by Part Passport). @param open @param onClose @param title accessible name */
export function Sheet({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0" style={{ zIndex: "var(--z-modal)" }}>
      <button aria-label="Close" className="absolute inset-0 bg-black/25" onClick={onClose} />
      <aside role="dialog" aria-modal="true" aria-label={title} className="glass glass-heavy scrim absolute top-0 right-0 h-full w-full max-w-md overflow-y-auto p-6">
        <div className="mb-4 flex items-center justify-between"><h2 className="font-display text-2xl font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Close panel" className="rounded-full px-3 py-1 hover:bg-black/5">✕</button></div>{children}
      </aside>
    </div>
  );
}
