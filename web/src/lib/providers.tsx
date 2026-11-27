"use client";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { api, ApiError, MeSchema } from "./api";
import { connectLive, queryKeysFor } from "./live";

/** One QueryClient + one EventSource for the whole app; each server event invalidates the queries it affects. */
function LiveBridge() {
  const qc = useQueryClient();
  useEffect(() => connectLive((e) => { for (const key of queryKeysFor(e.type)) void qc.invalidateQueries({ queryKey: key }); }), [qc]);
  return null;
}
export function Providers({ children }: { children: ReactNode }) {
  const [qc] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 5_000, retry: (n, err) => !(err instanceof ApiError && err.status < 500) && n < 2 } } }));
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}
export { LiveBridge };
/** Current session from /api/auth/me (permissions mirrored from the server). */
export function useMe() {
  return useQuery({ queryKey: ["me"], queryFn: () => api("/api/auth/me", MeSchema), staleTime: 60_000 });
}
