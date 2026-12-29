import { IngredientFormPage } from "@/modules/ingredients/components/IngredientFormPage";


function NewIngredientRoute() {
  return <IngredientFormPage mode="create" />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/ingredients/new")({
  errorComponent: RouteErrorFallback,
  component: NewIngredientRoute,
});
