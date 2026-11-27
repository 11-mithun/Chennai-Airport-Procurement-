"use client";
import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { api } from "@/lib/api";
import { PartOptionsSchema, SupplierOptionsSchema } from "@/lib/schemas";
import { Select } from "@/components/ui/input";

/** Dropdown of parts (shows part number and what it is). `rotableOnly` lists only repairable parts. Value is the part id as text. */
export function PartSelect({ label, value, onChange, rotableOnly = false }: { label: string; value: string; onChange: (v: string) => void; rotableOnly?: boolean }) {
  const q = useQuery({ queryKey: ["options", "parts"], queryFn: () => api("/api/options/parts", PartOptionsSchema), staleTime: 60_000 });
  const rows = (q.data ?? []).filter((p) => !rotableOnly || p.is_rotable);
  const opts = rows.length ? rows.map((p) => ({ value: String(p.id), label: `${p.part_no} · ${p.family}${p.is_rotable && !rotableOnly ? " (repairable)" : ""}` })) : [{ value: "", label: q.isLoading ? "Loading parts…" : rotableOnly ? "No repairable parts yet" : "No parts yet" }];
  const cur = rows.some((p) => String(p.id) === value) ? value : opts[0]?.value ?? "";
  if (cur !== value && rows.length) queueMicrotask(() => onChange(cur));
  return <Select label={label} value={cur} onChange={(e) => onChange(e.target.value)} options={opts} disabled={!rows.length} />;
}

/** Dropdown of suppliers (code and region). Value is the supplier id as text. */
export function SupplierSelect({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const q = useQuery({ queryKey: ["options", "suppliers"], queryFn: () => api("/api/options/suppliers", SupplierOptionsSchema), staleTime: 60_000 });
  const rows = q.data ?? [];
  const opts = rows.length ? rows.map((s) => ({ value: String(s.id), label: `${s.code} · ${s.region}` })) : [{ value: "", label: q.isLoading ? "Loading suppliers…" : "No suppliers yet" }];
  const cur = rows.some((s) => String(s.id) === value) ? value : opts[0]?.value ?? "";
  if (cur !== value && rows.length) queueMicrotask(() => onChange(cur));
  return <Select label={label} value={cur} onChange={(e) => onChange(e.target.value)} options={opts} disabled={!rows.length} />;
}

/** Dropdown of recent purchase orders (PO number, part and supplier). Value is the PO id as text. */
export function PoSelect({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const q = useQuery({ queryKey: ["options", "pos"], queryFn: () => api("/api/pos", z.array(z.object({ id: z.number(), part_no: z.string(), supplier: z.string(), status: z.string() }).passthrough())), staleTime: 30_000 });
  const rows = q.data ?? [];
  const opts = rows.length ? rows.map((p) => ({ value: String(p.id), label: `PO ${p.id} · ${p.part_no} · ${p.supplier} (${p.status})` })) : [{ value: "", label: q.isLoading ? "Loading orders…" : "No purchase orders yet" }];
  const cur = rows.some((p) => String(p.id) === value) ? value : opts[0]?.value ?? "";
  if (cur !== value && rows.length) queueMicrotask(() => onChange(cur));
  return <Select label={label} value={cur} onChange={(e) => onChange(e.target.value)} options={opts} disabled={!rows.length} />;
}
