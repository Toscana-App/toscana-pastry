import { IngredientsPage } from "@/modules/ingredients/components/IngredientsPage";


function AdminIngredientsRoute() {
  return <IngredientsPage />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/ingredients/")({
  head: () => ({ meta: [{ title: "Ingredientes · Administración" }] }),
  errorComponent: RouteErrorFallback,
  component: AdminIngredientsRoute,
});
