import { BudgetDetailPage } from "@/modules/budgets/components/BudgetDetailPage";


function BudgetDetailRoute() {
  const { id } = Route.useParams();
  return <BudgetDetailPage budgetId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/presupuestos/$id/")({
  head: () => ({ meta: [{ title: "Detalle de presupuesto · Presupuestos" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/presupuestos" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: BudgetDetailRoute,
});
