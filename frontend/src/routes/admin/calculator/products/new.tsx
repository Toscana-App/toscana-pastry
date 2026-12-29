
import ProductEditor from "@/components/calc/ProductEditor";

function ProductCreatePage() {
  return <ProductEditor />;
}

import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/calculator/products/new")({
  errorComponent: RouteErrorFallback,
  component: ProductCreatePage,
});
