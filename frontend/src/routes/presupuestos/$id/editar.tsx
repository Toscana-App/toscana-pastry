import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { BudgetEditPage } from "@/modules/budgets/components/BudgetEditPage";


function EditBudgetRoute() {
  const { id } = Route.useParams();
  return (
    <ProtectedRoute requiredRole="admin">
      <BudgetEditPage budgetId={id} />
    </ProtectedRoute>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/presupuestos/$id/editar")({
  head: () => ({ meta: [{ title: "Editar presupuesto · Presupuestos" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/presupuestos" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: EditBudgetRoute,
});
