"use client";
import { motion, useReducedMotion, type HTMLMotionProps } from "framer-motion";
import { cn } from "@/lib/utils";

type Props = Omit<HTMLMotionProps<"div">, "ref"> & { heavy?: boolean; interactive?: boolean };

/**
 * Glass surface; text sits on the scrim layer for contrast.
 * Every card rises 2 px and gains a soft shadow on hover; `interactive` cards (clickable) also press in.
 * Motion is skipped when the person prefers reduced motion.
 * @param heavy stronger blur for overlays  @param interactive adds the press-in effect for clickable cards
 */
export function GlassCard({ className, heavy, interactive, ...p }: Props) {
  const calm = useReducedMotion();
  return (
    <motion.div
      className={cn("glass rounded-3xl p-5", heavy && "glass-heavy", className)}
      whileHover={calm || heavy ? undefined : { y: -2, boxShadow: "0 14px 32px -18px rgba(20,30,60,0.35)" }}
      whileTap={calm || !interactive ? undefined : { scale: 0.985 }}
      transition={{ type: "spring", stiffness: 420, damping: 32 }}
      {...p}
    />
  );
}
