
import { Container, Heading, Flex } from "@chakra-ui/react";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import MaterialsAbm from "@/components/calc/MaterialsAbm";

function MaterialesPage() {
  return (
    <ProtectedRoute requiredRole="admin">
      <Container py={10} maxW="6xl">
        <Flex direction="column" gap={6}>
          <Heading fontSize="3xl" textWrap="balance">Materiales</Heading>
          <MaterialsAbm />
        </Flex>
      </Container>
    </ProtectedRoute>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/calculator/materials")({
  errorComponent: RouteErrorFallback,
  component: MaterialesPage,
});
