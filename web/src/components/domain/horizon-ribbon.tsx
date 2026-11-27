"use client";
import { motion, useReducedMotion } from "framer-motion";
import { ribbonGeometry, type RibbonInput } from "@/lib/ribbon";

/**
 * The Gap, drawn: Failure Horizon (RUL band) vs Arrival Horizon (lead-time band after the learned wait).
 * @param value model outputs in days @param width pixel width (default 520)
 */
export function HorizonRibbon({ value, width = 520 }: { value: RibbonInput; width?: number }) {
  const g = ribbonGeometry(value, width); const reduce = useReducedMotion();
  const dur = reduce ? 0 : 0.6;
  const label = `Failure horizon about ${Math.round(value.rulMean)} days; arrival about ${Math.round(value.waitDays + value.leadP50)} days after ordering in ${value.waitDays} days; slack ${Math.round(g.slackDays)} days`;
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${width} 96`} className="w-full">
      <line x1={g.x(0)} x2={g.x(g.max)} y1={48} y2={48} stroke="currentColor" strokeOpacity={0.15} />
      <motion.rect initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: dur }} style={{ originX: 0 }} x={g.failure.x0} y={12} width={Math.max(2, g.failure.x1 - g.failure.x0)} height={24} rx={12} fill="var(--a3)" fillOpacity={0.55} />
      <line x1={g.failure.xm} x2={g.failure.xm} y1={8} y2={40} stroke="var(--a3)" strokeWidth={3} />
      <motion.rect initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: dur, delay: dur / 3 }} style={{ originX: 0 }} x={g.arrival.x0} y={58} width={Math.max(2, g.arrival.x1 - g.arrival.x0)} height={24} rx={12} fill="var(--a2)" fillOpacity={0.6} />
      <line x1={g.arrival.xm} x2={g.arrival.xm} y1={54} y2={86} stroke="var(--a2)" strokeWidth={3} />
      <line x1={g.orderX} x2={g.orderX} y1={4} y2={92} stroke="currentColor" strokeDasharray="4 4" />
      <text x={g.orderX + 4} y={92} fontSize={10} fill="currentColor">Order by</text>
      <text x={g.failure.x1 + 4} y={28} fontSize={10} fill="currentColor">Wears out</text>
      <text x={g.arrival.x1 + 4} y={74} fontSize={10} fill="currentColor">Arrives</text>
    </svg>
  );
}
