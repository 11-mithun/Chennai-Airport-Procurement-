"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { api, ApiError } from "@/lib/api";
import { OrdersSchema } from "@/lib/schemas";
import { Skeleton } from "@/components/ui/skeleton";
import { useToasts } from "@/components/ui/toast";
import { OrderCard, type Decision } from "./order-card";
import { PassportContext } from "./app-shell";
import { TodayOverview } from "./dashboard";
import { CatalogPage, SettingsPage } from "./pages-workspace";
import { CompliancePage, CopilotPage, LogisticsPage, ModelOpsPage, PricePage, TenderPage } from "./pages-z45";
import { AciPanel, FederatedPanel, Governance, JointDecision, PoolingPanel, RiskControl } from "./pages-z8";
import { SimilarSuppliers, AnomalyRadar, DailyBriefing, InventoryExtras, LeadExtras, NegotiationBrief, OrderWindow, PriceExtras } from "./pages-z7";
import { InventoryPage, NetworkPage, QualityPage } from "./pages-z3";
import { FleetHealth, LeadTime, PrognosticsLab, Supplier360, TriggerEngine } from "./pages-z12";

/** Phase 4 body: Command Center is wired end-to-end (live KPIs + Order-Now queue with decisions); other pages are shells until Phases 5-6. */
export function PageBody({ slug }: { slug: string }) {
  if (slug === "fleet-health") return <div className="grid gap-6"><FleetHealth /><AnomalyRadar /></div>;
  if (slug === "prognostics-lab") return <PrognosticsLab />;
  if (slug === "trigger-engine") return <div className="grid gap-6"><TriggerEngine /><OrderWindow /><JointDecision /><RiskControl /></div>;
  if (slug === "lead-time") return <div className="grid gap-6"><LeadTime /><LeadExtras /><AciPanel /></div>;
  if (slug === "supplier-360") return <div className="grid gap-6"><Supplier360 /><SimilarSuppliers /><FederatedPanel /></div>;
  if (slug === "network-graph") return <NetworkPage />;
  if (slug === "quality") return <QualityPage />;
  if (slug === "inventory") return <div className="grid gap-6"><InventoryPage /><InventoryExtras /><PoolingPanel /></div>;
  if (slug === "price") return <div className="grid gap-6"><PricePage /><PriceExtras /></div>;
  if (slug === "tender-rfq") return <div className="grid gap-6"><TenderPage /><NegotiationBrief /></div>;
  if (slug === "logistics") return <LogisticsPage />;
  if (slug === "compliance") return <CompliancePage />;
  if (slug === "model-ops") return <div className="grid gap-6"><ModelOpsPage /><Governance /></div>;
  if (slug === "copilot") return <CopilotPage />;
  if (slug === "catalog") return <CatalogPage />;
  if (slug === "settings") return <SettingsPage />;
  if (slug !== "command-center") return <p className="glass scrim rounded-2xl p-4">Unknown page.</p>;
  return <div className="grid gap-6"><TodayOverview /><CommandCenter /><DailyBriefing /></div>;
}
function CommandCenter() {
  const qc = useQueryClient(); const push = useToasts((s) => s.push);
  const orders = useQuery({ queryKey: ["orders"], queryFn: () => api("/api/orders?status=pending", OrdersSchema) });
  const decide = useMutation({
    mutationFn: ({ id, a }: { id: number; a: Decision }) => api(`/api/orders/${id}/decide`, z.object({}).passthrough(), { method: "POST", body: JSON.stringify({ action: a }) }),
    onSuccess: () => { push("Decision recorded"); void qc.invalidateQueries({ queryKey: ["orders"] }); void qc.invalidateQueries({ queryKey: ["overview"] }); void qc.invalidateQueries({ queryKey: ["dashboard"] }); },
    onError: (e) => push(e instanceof ApiError ? e.message : "failed", "bad"),
  });
  return (
    <div className="grid gap-4">
      <h2 className="font-display text-2xl font-bold">Parts to order today</h2>
      {orders.isLoading ? <Skeleton className="h-40" /> : <div className="grid gap-3">{(orders.data ?? []).slice(0, 12).map((o) =>
        <OrderCard key={o.id} order={o} busy={decide.isPending} onDecide={(id, a) => decide.mutate({ id, a })} onOpenPart={(id) => PassportContext.open(id)} />)}
        {orders.data?.length === 0 && <p>No pending recommendations (start the generator and train models first).</p>}</div>}
    </div>
  );
}
