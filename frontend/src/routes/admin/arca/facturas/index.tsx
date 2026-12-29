
import { Invoices } from "@/components/arca/Invoices";

function ArcaInvoicesPage() {
  return <Invoices />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/facturas/")({
  errorComponent: RouteErrorFallback,
  component: ArcaInvoicesPage,
});
