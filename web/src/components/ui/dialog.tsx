"use client";
import { useEffect, useRef, type ReactNode } from "react";
/** Modal dialog: Esc closes, focus moves in and returns. @param open @param onClose @param title accessible name */
export function Dialog({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", k);
    return () => { document.removeEventListener("keydown", k); prev?.focus(); };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 grid place-items-center bg-black/30 p-4" style={{ zIndex: "var(--z-modal)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} className="glass glass-heavy scrim w-full max-w-lg rounded-3xl p-6 outline-none">
        <h2 className="font-display mb-3 text-2xl font-bold">{title}</h2>{children}
      </div>
    </div>
  );
}
