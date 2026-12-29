
import { Reconciliation } from "@/components/arca/Reconciliation";

function ArcaReconciliationPage() {
  return <Reconciliation />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/reconciliacion")({
  errorComponent: RouteErrorFallback,
  component: ArcaReconciliationPage,
});
