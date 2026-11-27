import { Geist, JetBrains_Mono } from "next/font/google";

// One typeface family for the whole product (Geist for text, JetBrains Mono for numbers/code), self-hosted at build time by next/font.
export const geist = Geist({ subsets: ["latin"], variable: "--font-geist", display: "swap" });
export const mono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });

/** Every zone shares the same fonts so the product reads as one consistent tool. */
const SHARED = [geist.variable, mono.variable];
export const ZONE_FONTS = { landing: SHARED, z1: SHARED, z2: SHARED, z3: SHARED, z4: SHARED, z5: SHARED } as const;
