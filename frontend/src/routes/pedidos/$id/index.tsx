import { OrderDetailPage } from "@/modules/orders/components/OrderDetailPage";


function OrderDetailRoute() {
  const { id } = Route.useParams();
  return <OrderDetailPage orderId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/pedidos/$id/")({
  head: () => ({ meta: [{ title: "Detalle de pedido · Pedidos" }] }),
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/pedidos" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: OrderDetailRoute,
});
