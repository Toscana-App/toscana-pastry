import { IngredientDetailPage } from "@/modules/ingredients/components/IngredientDetailPage";


function IngredientDetailRoute() {
  const { id } = Route.useParams();
  return <IngredientDetailPage id={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/admin/ingredients/$id/")({
  head: () => ({ meta: [{ title: "Detalle del ingrediente · Administración" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/admin/ingredients" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: IngredientDetailRoute,
});
