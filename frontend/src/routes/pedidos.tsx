import { Outlet, createFileRoute } from "@tanstack/react-router";
import { Container } from "@chakra-ui/react";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";

function OrdersLayout() {
  return (
    <ProtectedRoute>
      <Container py={10} maxW="4xl">
        <Outlet />
      </Container>
    </ProtectedRoute>
  );
}

export const Route = createFileRoute("/pedidos")({
  head: () => ({ meta: [{ title: "Pedidos" }] }),
  component: OrdersLayout });
