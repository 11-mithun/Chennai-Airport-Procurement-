import { cn } from "@/lib/utils";
/** Loading placeholder; pulse is disabled globally under prefers-reduced-motion. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-xl bg-black/10", className)} />;
}
