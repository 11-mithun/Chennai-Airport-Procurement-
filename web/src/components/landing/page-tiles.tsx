"use client";
import { useEffect, useState } from "react";
import { GlassTiles, type GlassTilesPalette } from "@/components/ui/glass-tiles";

const PALETTE: GlassTilesPalette = { glow: "#f4b24a", deep: "#1d3b73", ground: "#050913" };
/** The glass-tiles shader as a fixed backdrop for the whole landing page. A dark veil on top keeps text readable; fewer, larger tiles on phones. */
export function PageTiles() {
  const [cols, setCols] = useState(12);
  useEffect(() => { const f = () => setCols(window.innerWidth < 640 ? 5 : window.innerWidth < 1100 ? 8 : 12); f(); window.addEventListener("resize", f); return () => window.removeEventListener("resize", f); }, []);
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10">
      <GlassTiles palette={PALETTE} columns={cols} speed={0.6} className="h-full w-full" />
      <div className="absolute inset-0 bg-[rgb(5_9_19/0.66)]" />
    </div>
  );
}
