import type { ReactNode } from "react";
import { GlassCard } from "./glass-card";
const TONES = { sky: ["border-l-sky-400", "text-sky-800"], emerald: ["border-l-emerald-400", "text-emerald-800"], amber: ["border-l-amber-400", "text-amber-800"], rose: ["border-l-rose-400", "text-rose-800"], violet: ["border-l-violet-400", "text-violet-800"] } as const;
/** Headline metric. @param label caption @param value main figure (null renders an em dash) @param note small footnote @param tone optional colour accent (left bar and figure colour) */
export function StatTile({ label, value, note, tone }: { label: string; value: ReactNode | null; note?: ReactNode; tone?: keyof typeof TONES }) {
  const [bar, ink] = tone ? TONES[tone] : ["border-l-transparent", ""];
  return (
    <GlassCard className={`scrim grid gap-1 border-l-4 ${bar}`}><p className="text-xs font-semibold tracking-wider uppercase opacity-70">{label}</p>
      <p className={`font-display text-4xl font-bold tabular-nums ${ink}`}>{value ?? "—"}</p>{note && <p className="text-xs opacity-70">{note}</p>}</GlassCard>
  );
}
