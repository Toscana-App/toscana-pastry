"use client";

import { useEffect, useMemo, useState } from "react";
import { productsService } from "@/modules/products/service";
import type { VariantDetail } from "@/modules/products/types";
import { OptionSelect } from "./OptionSelect";

interface VariantSelectProps {
  /** Product whose flavors are listed. */
  productId: string;
  value: string;
  /** Receives the flavor id and its name ("" and "" when cleared). */
  onChange: (variantId: string, variantName: string) => void;
  "aria-label": string;
  invalid?: boolean;
}

type LoadState =
  | { productId: string; status: "done"; variants: VariantDetail[] }
  | { productId: string; status: "error" };

/**
 * Flavor picker for one order or budget line (US-SAB-05, reused by US-SAB-07).
 * Lists the product's available flavors. A flavor that is already on the line
 * but no longer available stays listed, marked, so editing an old order does
 * not silently drop it.
 */
export function VariantSelect({
  productId,
  value,
  onChange,
  "aria-label": label,
  invalid,
}: VariantSelectProps) {
  const [state, setState] = useState<LoadState | null>(null);

  useEffect(() => {
    let cancelled = false;
    productsService
      .getDetail(productId)
      .then((detail) => {
        if (!cancelled) {
          setState({ productId, status: "done", variants: detail.variants ?? [] });
        }
      })
      .catch(() => {
        if (!cancelled) setState({ productId, status: "error" });
      });
    return () => {
      cancelled = true;
    };
  }, [productId]);

  const current = state?.productId === productId ? state : null;

  const options = useMemo(() => {
    if (current?.status !== "done") return [];
    return [...current.variants]
      .sort((a, b) => a.position - b.position)
      .filter((v) => v.available || v.id === value)
      .map((v) => ({
        value: v.id,
        label: v.available ? v.name : `${v.name} (sin stock)`,
      }));
  }, [current, value]);

  const handleChange = (id: string) => {
    const chosen = current?.status === "done" ? current.variants.find((v) => v.id === id) : undefined;
    onChange(id, chosen?.name ?? "");
  };

  const placeholder =
    current == null
      ? "Cargando sabores…"
      : current.status === "error"
        ? "No se pudieron cargar los sabores"
        : options.length === 0
          ? "Sin sabores disponibles"
          : "Elegir sabor…";

  return (
    <OptionSelect
      value={value}
      onChange={handleChange}
      placeholder={placeholder}
      aria-label={label}
      options={options}
      disabled={current?.status !== "done" || options.length === 0}
      invalid={invalid}
    />
  );
}
