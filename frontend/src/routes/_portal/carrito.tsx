import CartPage from "@/components/cart/CartPage";

function CarritoRoute() {
  return <CartPage />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/_portal/carrito")({
  errorComponent: RouteErrorFallback,
  component: CarritoRoute,
});
