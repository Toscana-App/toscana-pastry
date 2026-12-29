import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { OrderWizard } from "@/modules/orders/components/OrderWizard";


function NewOrderRoute() {
  return (
    <ProtectedRoute requiredRole="admin">
      <OrderWizard />
    </ProtectedRoute>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/pedidos/nuevo")({
  errorComponent: RouteErrorFallback,
  component: NewOrderRoute,
});
