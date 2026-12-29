import { StoreDetailShell } from "./-StoreDetailShell";

function ProductStoreRoute() {
  const { id } = Route.useParams();
  return <StoreDetailShell id={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/_portal/tienda/$id")({
  head: () => ({ meta: [{ title: "Producto" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: ProductStoreRoute,
});
