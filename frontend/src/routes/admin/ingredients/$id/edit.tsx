import { IngredientFormPage } from "@/modules/ingredients/components/IngredientFormPage";


function EditIngredientRoute() {
  const { id } = Route.useParams();
  return <IngredientFormPage mode="edit" ingredientId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/admin/ingredients/$id/edit")({
  head: () => ({ meta: [{ title: "Editar ingrediente · Administración" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/admin/ingredients" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: EditIngredientRoute,
});
