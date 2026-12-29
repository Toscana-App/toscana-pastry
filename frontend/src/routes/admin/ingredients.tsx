import { IngredientsPage } from "@/modules/ingredients/components/IngredientsPage";


function AdminIngredientsRoute() {
  return <IngredientsPage />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/ingredients")({
  errorComponent: RouteErrorFallback,
  component: AdminIngredientsRoute,
});
