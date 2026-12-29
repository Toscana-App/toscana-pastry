import MyOrdersPage from "@/components/orders/MyOrdersPage";

function MisPedidosRoute() {
  return <MyOrdersPage />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/_portal/my-orders")({
  errorComponent: RouteErrorFallback,
  component: MisPedidosRoute,
});
