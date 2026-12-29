
import { Suspense } from "react";
import { Container, Flex, Heading } from "@chakra-ui/react";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { ProductsCatalog } from "@/components/catalog/ProductsCatalog";
import { CatalogSkeleton } from "@/components/ui/skeleton";

function ProductsPage() {
  return (
    <ProtectedRoute>
    <Container py={10} maxW="5xl">
      <Flex direction="column" gap={6}>
        <Heading as="h1" size="3xl">
          Lista de precios
        </Heading>
        <Suspense fallback={<CatalogSkeleton />}>
          <ProductsCatalog />
        </Suspense>
      </Flex>
    </Container>
    </ProtectedRoute>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";
import { catalogSearchSchema } from "@/router/searchSchemas";

export const Route = createFileRoute("/products")({
  validateSearch: catalogSearchSchema,
  errorComponent: RouteErrorFallback,
  component: ProductsPage,
});
