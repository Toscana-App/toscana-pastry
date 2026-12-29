
import { CheckoutFlow } from "@/components/checkout/CheckoutFlow";

function CheckoutPage() {
  return <CheckoutFlow />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/_portal/checkout")({
  errorComponent: RouteErrorFallback,
  component: CheckoutPage,
});
