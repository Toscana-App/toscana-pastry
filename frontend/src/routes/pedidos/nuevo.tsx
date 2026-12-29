import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { OrderWizard } from "@/modules/orders/components/OrderWizard";


function NewOrderRoute() {
  return (
    <ProtectedRoute requiredRole="admin">
      <OrderWizard />
    </ProtectedRoute>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/pedidos/nuevo")({
  head: () => ({ meta: [{ title: "Nuevo pedido · Pedidos" }] }),
  errorComponent: RouteErrorFallback,
  component: NewOrderRoute,
});
