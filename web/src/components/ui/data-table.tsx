"use client";
import { motion, useReducedMotion } from "framer-motion";
import { useMemo, useState, type ReactNode } from "react";
export interface Col<T> { key: string; header: string; cell: (r: T) => ReactNode; sort?: (r: T) => number | string }
/** Sortable table (click header; aria-sort). @param rows data @param cols column defs @param rowKey stable key */
export function DataTable<T>({ rows, cols, rowKey, empty = "No rows" }: { rows: T[]; cols: Col<T>[]; rowKey: (r: T) => string | number; empty?: string }) {
  const calm = useReducedMotion();
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const data = useMemo(() => {
    const c = cols.find((x) => x.key === sort?.key);
    if (!sort || !c?.sort) return rows;
    const f = c.sort; return [...rows].sort((a, b) => (f(a) > f(b) ? 1 : f(a) < f(b) ? -1 : 0) * sort.dir);
  }, [rows, cols, sort]);
  return (
    <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr>
      {cols.map((c) => (
        <th key={c.key} scope="col" aria-sort={sort?.key === c.key ? (sort.dir === 1 ? "ascending" : "descending") : "none"} className="p-2 text-left font-semibold">
          {c.sort ? <button onClick={() => setSort({ key: c.key, dir: sort?.key === c.key && sort.dir === 1 ? -1 : 1 })}>{c.header}</button> : c.header}</th>))}
    </tr></thead><tbody>
      {data.length === 0 && <tr><td colSpan={cols.length} className="p-4 opacity-60">{empty}</td></tr>}
      {data.map((r) => <motion.tr key={rowKey(r)} className="border-t border-black/10" whileHover={calm ? undefined : { backgroundColor: "rgba(30,50,90,0.045)" }} whileTap={calm ? undefined : { backgroundColor: "rgba(30,50,90,0.09)" }} transition={{ duration: 0.12 }}>{cols.map((c) => { const v = c.cell(r); const short = (typeof v === "string" || typeof v === "number") && String(v).length <= 14; return <td key={c.key} className={short ? "p-2 whitespace-nowrap" : "p-2"}>{v}</td>; })}</motion.tr>)}
    </tbody></table></div>
  );
}
