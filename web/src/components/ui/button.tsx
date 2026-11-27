"use client";
import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/utils";

/** Buttons lift slightly on hover and press in on click (150 ms), so every click gives physical feedback. Motion is removed for people who prefer reduced motion. */
const button = cva(
  "inline-flex select-none items-center justify-center gap-2 rounded-xl font-medium whitespace-nowrap transition-[transform,box-shadow,background-color,border-color,filter] duration-150 ease-out enabled:hover:-translate-y-px enabled:active:translate-y-0 enabled:active:scale-[0.96] enabled:active:duration-75 motion-reduce:transform-none focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50",
  {
    variants: {
      variant: {
        solid: "bg-[var(--primary)] text-white shadow-sm hover:bg-[oklch(0.33_0.05_255)] hover:shadow-md",
        accent: "bg-[var(--a2)] text-[var(--ink)] shadow-sm hover:brightness-105 hover:shadow-md",
        glass: "border border-[var(--line)] bg-white text-[var(--ink)] shadow-sm hover:border-[oklch(0.8_0.02_255)] hover:bg-[oklch(0.985_0.003_255)] hover:shadow-md",
        ghost: "text-[var(--ink)] hover:bg-black/5",
        danger: "bg-[var(--danger)] text-white shadow-sm hover:brightness-110 hover:shadow-md",
      },
      size: { sm: "h-9 px-3.5 text-sm", md: "h-11 px-5 text-[0.95rem]", lg: "h-13 px-7 text-base" },
    },
    defaultVariants: { variant: "solid", size: "md" },
  },
);
export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>;
/** Primary action control. @param variant solid|accent|glass|ghost|danger @param size sm|md|lg */
export function Button({ className, variant, size, type = "button", ...p }: ButtonProps) {
  return <button type={type} className={cn(button({ variant, size }), className)} {...p} />;
}
