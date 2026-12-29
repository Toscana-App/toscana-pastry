
import { ExpectedInvoices } from "@/components/arca/ExpectedInvoices";

function ArcaExpectedInvoicesPage() {
  return <ExpectedInvoices />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/esperadas/")({
  errorComponent: RouteErrorFallback,
  component: ArcaExpectedInvoicesPage,
});
