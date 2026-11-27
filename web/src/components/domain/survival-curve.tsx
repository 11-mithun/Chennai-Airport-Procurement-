"use client";
/** Step plot of a learned survival curve S(t): P(engine still running t cycles from now). Accessible: role=img + text summary. */
export function SurvivalCurve({ S, binCycles, w = 260, h = 70 }: { S: number[]; binCycles: number; w?: number; h?: number }) {
  if (S.length < 2) return null;
  const px = (i: number) => 4 + (i / (S.length - 1)) * (w - 8), py = (v: number) => 4 + (1 - v) * (h - 8);
  const d = S.map((v, i) => `${i === 0 ? "M" : "L"}${px(i).toFixed(1)},${py(i === 0 ? v : (S[i - 1] ?? v)).toFixed(1)} L${px(i).toFixed(1)},${py(v).toFixed(1)}`).join(" ");
  const med = S.findIndex((v) => v <= 0.5);
  const horizon = (S.length - 1) * binCycles;
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" style={{ maxWidth: w }} role="img"
      aria-label={med > 0 ? `Survival curve: 50% chance of surviving about ${med * binCycles} more cycles` : `Survival curve: above 50% through ${horizon} cycles`}>
      <line x1="4" x2={w - 4} y1={py(0.5)} y2={py(0.5)} stroke="currentColor" strokeOpacity="0.25" strokeDasharray="3 3" />
      <path d={d} fill="none" stroke="currentColor" strokeWidth="2" />
      {med > 0 && <circle cx={px(med)} cy={py(0.5)} r="3.5" fill="currentColor" />}
    </svg>
  );
}
