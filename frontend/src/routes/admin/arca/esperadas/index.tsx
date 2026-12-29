
import { ExpectedInvoices } from "@/components/arca/ExpectedInvoices";

function ArcaExpectedInvoicesPage() {
  return <ExpectedInvoices />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/esperadas")({
  errorComponent: RouteErrorFallback,
  component: ArcaExpectedInvoicesPage,
});
