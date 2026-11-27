import type { ReactNode } from "react";
import { ZONE_FONTS } from "@/theme/fonts";
import type { ZoneId } from "@/theme/zones";

/**
 * Wraps a set of pages in one zone's palette, fonts and glass tokens.
 * @param zone which of the six themes to apply
 */
export function ZoneShell({ zone, children }: { zone: ZoneId; children: ReactNode }) {
  return (
    <div data-zone={zone} className={`${ZONE_FONTS[zone].join(" ")} mesh min-h-dvh`}>
      {children}
    </div>
  );
}
