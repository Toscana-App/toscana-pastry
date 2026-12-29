import { Outlet, createFileRoute } from "@tanstack/react-router";
import { Container } from "@chakra-ui/react";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";

function ProductsLayout() {
  return (
    <ProtectedRoute>
      <Container py={10} maxW="4xl">
        <Outlet />
      </Container>
    </ProtectedRoute>
  );
}

export const Route = createFileRoute("/productos")({
  head: () => ({ meta: [{ title: "Productos" }] }),
  component: ProductsLayout });
