"use client";
import { Command } from "cmdk";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { hitCommands, pageCommands, type Command as Cmd } from "@/lib/palette";
import { SearchSchema, type SearchHit } from "@/lib/schemas";

/** Cmd/Ctrl+K palette: jump to any page, or find a part / supplier / engine live from the API. @param onPart opens the Part Passport */
export function CommandPalette({ onPart }: { onPart: (id: number) => void }) {
  const [open, setOpen] = useState(false); const [q, setQ] = useState(""); const [dq, setDq] = useState(""); const router = useRouter();
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); } if (e.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k);
  }, []);
  useEffect(() => { const t = setTimeout(() => setDq(q), 180); return () => clearTimeout(t); }, [q]);
  const hits = useQuery({ queryKey: ["search", dq], queryFn: () => api(`/api/search?q=${encodeURIComponent(dq)}`, SearchSchema), enabled: open && dq.trim().length >= 2 });
  const items: Cmd[] = [...pageCommands(q), ...hitCommands(hits.data ?? [])];
  const run = (c: Cmd) => {
    setOpen(false); setQ("");
    if (c.href) router.push(c.href);
    else if (c.hit?.kind === "part") onPart(c.hit.id);
    else if (c.hit) router.push(c.hit.kind === "supplier" ? "/app/supplier-360" : "/app/fleet-health");
  };
  if (!open) return null;
  return (
    <div className="fixed inset-0 grid place-items-start justify-center bg-black/30 p-4 pt-[15vh]" style={{ zIndex: "var(--z-modal)" }} onMouseDown={(e) => { if (e.target === e.currentTarget) setOpen(false); }}>
      <Command shouldFilter={false} label="Command palette" className="glass glass-heavy scrim w-full max-w-xl overflow-hidden rounded-3xl">
        <Command.Input autoFocus value={q} onValueChange={setQ} placeholder="Jump to a page, part, supplier or engine…" className="w-full bg-transparent p-4 text-lg outline-none" />
        <Command.List className="max-h-80 overflow-y-auto p-2">
          <Command.Empty className="p-4 text-sm opacity-60">Nothing found</Command.Empty>
          {items.map((c) => <Command.Item key={c.id} value={c.id} onSelect={() => run(c)} className="flex cursor-pointer justify-between rounded-xl px-3 py-2 data-[selected=true]:bg-black/8"><span>{c.label}</span><span className="text-xs opacity-60">{c.hint}</span></Command.Item>)}
        </Command.List>
      </Command>
    </div>
  );
}
export type { SearchHit };
