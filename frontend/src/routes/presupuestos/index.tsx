import { BudgetsPage } from "@/modules/budgets/components/BudgetsPage";


function BudgetsRoute() {
  return <BudgetsPage />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/presupuestos/")({
  errorComponent: RouteErrorFallback,
  component: BudgetsRoute,
});
