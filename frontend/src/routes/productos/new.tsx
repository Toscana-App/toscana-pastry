import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { ProductFormPage } from "@/modules/products/components/ProductFormPage";


function NewProductRoute() {
  return (
    <ProtectedRoute requiredRole="admin">
      <ProductFormPage mode="create" />
    </ProtectedRoute>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/productos/new")({
  errorComponent: RouteErrorFallback,
  component: NewProductRoute,
});
