import { OrdersPage } from "@/modules/orders/components/OrdersPage";


function OrdersRoute() {
  return <OrdersPage />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/pedidos/")({
  errorComponent: RouteErrorFallback,
  component: OrdersRoute,
});
