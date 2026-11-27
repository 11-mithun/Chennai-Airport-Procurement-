import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "MAA-Procure Intelligence",
  description: "Order the part the day it stops being late.",
  robots: { index: false, follow: false },
};
export const viewport: Viewport = { themeColor: "#FFC21A" };

export default async function RootLayout({ children }: { children: ReactNode }) {
  await connection(); // dynamic rendering: every response needs its own CSP nonce (src/proxy.ts)
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
