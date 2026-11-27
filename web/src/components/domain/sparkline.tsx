/** ECG-style trend line for a numeric series. @param values points @param label accessible name */
export function Sparkline({ values, label, w = 120, h = 32 }: { values: number[]; label: string; w?: number; h?: number }) {
  if (values.length < 2) return <span className="text-xs opacity-60">no trend yet</span>;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * w},${h - 2 - ((v - lo) / span) * (h - 4)}`).join(" ");
  return <svg role="img" aria-label={label} width={w} height={h} viewBox={`0 0 ${w} ${h}`}><polyline points={pts} fill="none" stroke="var(--data)" strokeWidth={2} strokeLinejoin="round" /></svg>;
}
