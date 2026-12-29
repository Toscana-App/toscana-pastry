
import { Invoices } from "@/components/arca/Invoices";

function ArcaInvoicesPage() {
  return <Invoices />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/facturas")({
  errorComponent: RouteErrorFallback,
  component: ArcaInvoicesPage,
});
