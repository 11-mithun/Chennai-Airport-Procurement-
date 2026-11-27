"use client";
import type { ReactNode } from "react";
import { can } from "@/lib/api";
import { useMe } from "@/lib/providers";
/** Renders children only if the server-sent permission list includes `perm` (UI mirror; the server still enforces). */
export function RoleGate({ perm, children, fallback = null }: { perm: string; children: ReactNode; fallback?: ReactNode }) {
  const { data } = useMe();
  return <>{can(data ?? null, perm) ? children : fallback}</>;
}
