import { IngredientFormPage } from "@/modules/ingredients/components/IngredientFormPage";


function NewIngredientRoute() {
  return <IngredientFormPage mode="create" />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/ingredients/new")({
  head: () => ({ meta: [{ title: "Nuevo ingrediente · Administración" }] }),
  errorComponent: RouteErrorFallback,
  component: NewIngredientRoute,
});
