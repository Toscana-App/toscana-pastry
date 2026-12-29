
import { useEffect, useState } from "react";
import ProductEditor from "@/components/calc/ProductEditor";
import { calcProductsService } from "@/services/calcProductsService";
import { CalcFormSkeleton } from "@/components/ui/skeleton";

import type { Product } from "@/types/calc";

function ProductEditPage() {
  const { id } = Route.useParams();
  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchProduct = async () => {
      try {
        const productData = await calcProductsService.getProduct(id);
        setProduct(productData.product);
      } catch (error) {
        console.error("Error fetching product:", error);
      } finally {
        setLoading(false);
      }
    };

    fetchProduct();
  }, [id]);

  if (loading) {
    return <CalcFormSkeleton />;
  }

  return <ProductEditor initial={product || undefined} />;
}

import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/admin/calculator/products/$id")({
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/admin/calculator/products" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: ProductEditPage,
});
