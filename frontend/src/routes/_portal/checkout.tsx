
import { CheckoutFlow } from "@/components/checkout/CheckoutFlow";

function CheckoutPage() {
  return <CheckoutFlow />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/_portal/checkout")({
  errorComponent: RouteErrorFallback,
  component: CheckoutPage,
});
