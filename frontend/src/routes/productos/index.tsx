import { ProductsPage } from "@/modules/products/components/ProductsPage";


function ProductsRoute() {
  return <ProductsPage />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/productos/")({
  errorComponent: RouteErrorFallback,
  component: ProductsRoute,
});
