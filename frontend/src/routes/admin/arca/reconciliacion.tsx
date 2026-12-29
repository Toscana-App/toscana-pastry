
import { Reconciliation } from "@/components/arca/Reconciliation";

function ArcaReconciliationPage() {
  return <Reconciliation />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/reconciliacion")({
  errorComponent: RouteErrorFallback,
  component: ArcaReconciliationPage,
});
