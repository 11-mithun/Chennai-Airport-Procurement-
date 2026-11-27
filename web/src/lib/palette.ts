import { PAGES } from "@/theme/zones";
import type { SearchHit } from "./schemas";

export interface Command { id: string; label: string; hint: string; href?: string; hit?: SearchHit }

/** Static page commands, filtered by a case-insensitive subsequence-friendly match on title or slug. */
export function pageCommands(q: string): Command[] {
  const n = q.trim().toLowerCase();
  return PAGES.filter((p) => !n || p.title.toLowerCase().includes(n) || p.slug.includes(n.replace(/\s+/g, "-")))
    .map((p) => ({ id: `page:${p.slug}`, label: p.title, hint: "page", href: `/app/${p.slug}` }));
}
export function hitCommands(hits: SearchHit[]): Command[] {
  return hits.map((h) => ({ id: `${h.kind}:${h.id}`, label: h.label, hint: `${h.kind} · ${h.sub}`, hit: h }));
}
