import { useId, type InputHTMLAttributes, type SelectHTMLAttributes } from "react";
import { cn } from "@/lib/utils";
const field = "h-10 w-full rounded-xl border border-black/15 bg-white/70 px-3 outline-none focus-visible:ring-2 focus-visible:ring-[var(--a2)]";
/** Labelled text input. @param label visible label (also the accessible name) @param error message shown under the field */
export function Input({ label, error, className, ...p }: InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  const id = useId();
  return (
    <div className="grid gap-1"><label htmlFor={id} className="text-sm font-medium">{label}</label>
      <input id={id} aria-invalid={!!error} aria-describedby={error ? `${id}-e` : undefined} className={cn(field, className)} {...p} />
      {error && <p id={`${id}-e`} role="alert" className="text-sm text-rose-700">{error}</p>}</div>
  );
}
/** Labelled native select. @param options value/label pairs */
export function Select({ label, options, className, ...p }: SelectHTMLAttributes<HTMLSelectElement> & { label: string; options: { value: string; label: string }[] }) {
  const id = useId();
  return (
    <div className="grid gap-1"><label htmlFor={id} className="text-sm font-medium">{label}</label>
      <select id={id} className={cn(field, className)} {...p}>{options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select></div>
  );
}
