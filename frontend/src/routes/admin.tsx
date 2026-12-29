import { Outlet, createFileRoute } from "@tanstack/react-router";
import { Container } from "@chakra-ui/react";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";

function AdminLayout() {
  return (
    <ProtectedRoute requiredRole="admin">
      <Container py={10} maxW="6xl">
        <Outlet />
      </Container>
    </ProtectedRoute>
  );
}

export const Route = createFileRoute("/admin")({
  head: () => ({ meta: [{ title: "Administración" }] }),
  component: AdminLayout });
