import { OrdersPage } from "@/modules/orders/components/OrdersPage";


function OrdersRoute() {
  return <OrdersPage />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/pedidos/")({
  errorComponent: RouteErrorFallback,
  component: OrdersRoute,
});
