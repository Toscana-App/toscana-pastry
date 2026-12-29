import CartPage from "@/components/cart/CartPage";

function CarritoRoute() {
  return <CartPage />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/_portal/carrito")({
  errorComponent: RouteErrorFallback,
  component: CarritoRoute,
});
