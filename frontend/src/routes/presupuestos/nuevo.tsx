import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { BudgetWizard } from "@/modules/budgets/components/BudgetWizard";


function NewBudgetRoute() {
  return (
    <ProtectedRoute requiredRole="admin">
      <BudgetWizard />
    </ProtectedRoute>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/presupuestos/nuevo")({
  errorComponent: RouteErrorFallback,
  component: NewBudgetRoute,
});
