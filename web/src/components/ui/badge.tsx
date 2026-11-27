import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";
const badge = cva("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold", {
  variants: { tone: { neutral: "bg-black/8", ok: "bg-emerald-200 text-emerald-950", warn: "bg-amber-200 text-amber-950", bad: "bg-rose-200 text-rose-950", info: "bg-sky-200 text-sky-950" } },
  defaultVariants: { tone: "neutral" },
});
/** Status chip. @param tone neutral|ok|warn|bad|info */
export function Badge({ className, tone, ...p }: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badge>) {
  return <span className={cn(badge({ tone }), className)} {...p} />;
}
