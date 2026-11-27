/** Time Scrubber: maps a 0..1 slider to a recorded event id (replay of history only). */
export function eventIdAt(frac: number, maxId: number): number {
  const f = Number.isFinite(frac) ? Math.min(1, Math.max(0, frac)) : 1;
  return Math.round(f * Math.max(0, maxId));
}
export const isLive = (upto: number | null, maxId: number) => upto === null || upto >= maxId;
