import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { ProductFormPage } from "@/modules/products/components/ProductFormPage";


function NewProductRoute() {
  return (
    <ProtectedRoute requiredRole="admin">
      <ProductFormPage mode="create" />
    </ProtectedRoute>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/productos/new")({
  head: () => ({ meta: [{ title: "Nuevo producto · Productos" }] }),
  errorComponent: RouteErrorFallback,
  component: NewProductRoute,
});
