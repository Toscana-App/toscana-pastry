import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { BudgetWizard } from "@/modules/budgets/components/BudgetWizard";


function NewBudgetRoute() {
  return (
    <ProtectedRoute requiredRole="admin">
      <BudgetWizard />
    </ProtectedRoute>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/presupuestos/nuevo")({
  head: () => ({ meta: [{ title: "Nuevo presupuesto · Presupuestos" }] }),
  errorComponent: RouteErrorFallback,
  component: NewBudgetRoute,
});
