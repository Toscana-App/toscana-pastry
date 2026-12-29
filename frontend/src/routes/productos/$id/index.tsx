import { ProductDetailPage } from "@/modules/products/components/ProductDetailPage";


function ProductDetailRoute() {
  const { id } = Route.useParams();
  return <ProductDetailPage productId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/productos/$id/")({
  head: () => ({ meta: [{ title: "Detalle de producto · Productos" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/productos" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: ProductDetailRoute,
});
