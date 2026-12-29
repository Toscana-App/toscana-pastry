
import { Suspense } from "react";
import { Container, Heading } from "@chakra-ui/react";
import { CatalogSkeleton } from "@/components/ui/skeleton";
import { ProductsCatalog } from "@/components/catalog/ProductsCatalog";
import { CATALOG_ANCHOR, HeroSection } from "@/components/portal/hero_section";
import { PortalFooter } from "@/components/portal/PortalFooter";
import { WhatsAppFloat } from "@/components/portal/WhatsAppFloat";

function HomePage() {
  return (
    <>
      <HeroSection />
      <Container id={CATALOG_ANCHOR} maxW="5xl" py={8} scrollMarginTop="72px">
        <Heading as="h2" fontSize="2xl" mb={6}>
          Catálogo
        </Heading>
        <Suspense fallback={<CatalogSkeleton />}>
          <ProductsCatalog />
        </Suspense>
      </Container>
      <PortalFooter />
      <WhatsAppFloat />
    </>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { catalogSearchSchema } from "@/router/searchSchemas";

export const Route = createFileRoute("/")({
  validateSearch: catalogSearchSchema,
  errorComponent: RouteErrorFallback,
  component: HomePage,
});
