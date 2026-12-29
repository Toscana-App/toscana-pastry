"use client";

import { useId, useState } from "react";
import { Badge, Button, Flex, FormatNumber, IconButton, List, Text } from "@chakra-ui/react";
import { ApiError } from "@/lib/api";
import type { VariantQty } from "@/lib/ga4-ecommerce";
import { cartLineErrorOf } from "@/services/cartService";
import { MAX_CART_LINES, MAX_LINE_QTY } from "@/types/orders";
import type { StoreVariant } from "@/types/pricing";

const GENERIC_ERROR = "No se pudo agregar al carrito. Intentá de nuevo.";

/** Message for a failed batch, naming the flavor that failed when there is one. */
export function addVariantsErrorMessage(error: unknown, variants: StoreVariant[]): string {
  const lineError = cartLineErrorOf(error);
  if (lineError) {
    const name =
      variants.find((variant) => variant.id === lineError.variant_id)?.name ?? "ese sabor";
    switch (lineError.code) {
      case "variant_not_available":
        return `${name} ya no está disponible.`;
      case "variant_not_found":
        return `${name} ya no está en la tienda. Recargá la página.`;
      case "qty_limit_exceeded":
        return `Tu carrito ya tiene el máximo de ${MAX_LINE_QTY} unidades de ${name}.`;
      case "variant_required":
        return "Elegí al menos un sabor.";
      case "variant_not_allowed":
        return "Este producto no tiene sabores. Recargá la página.";
    }
  }
  // The line limit comes as a plain string detail ("Maximo 50 lineas en el carrito").
  if (error instanceof ApiError && error.status === 422 && error.message.startsWith("Maximo")) {
    return `Tu carrito llegó al máximo de ${MAX_CART_LINES} líneas.`;
  }
  return GENERIC_ERROR;
}

type Props = {
  variants: StoreVariant[];
  /** Adds the chosen quantities; throws when the cart refuses them. */
  onAdd: (lines: VariantQty[]) => Promise<void>;
};

/**
 * Quantity per flavor and one "Agregar N al carrito" button (US-SAB-03).
 * Prices come from the backend; the picker only counts units. An unavailable
 * flavor stays listed with "Sin stock" and cannot be counted.
 */
export function VariantQtyPicker({ variants, onAdd }: Props) {
  const headingId = useId();
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const lines: VariantQty[] = variants
    .filter((variant) => variant.available && (quantities[variant.id] ?? 0) > 0)
    .map((variant) => ({ variant, qty: quantities[variant.id] }));
  const totalUnits = lines.reduce((sum, line) => sum + line.qty, 0);

  const change = (variantId: string, delta: number) => {
    setError(null);
    setQuantities((current) => {
      const next = Math.min(MAX_LINE_QTY, Math.max(0, (current[variantId] ?? 0) + delta));
      return { ...current, [variantId]: next };
    });
  };

  const submit = async () => {
    if (submitting || lines.length === 0) return;
    setSubmitting(true);
    setError(null);
    try {
      await onAdd(lines);
      setQuantities({});
    } catch (caught) {
      setError(addVariantsErrorMessage(caught, variants));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Flex direction="column" gap={3} maxW="24rem" w="full">
      <Text fontSize="sm" fontWeight="medium" id={headingId}>
        Sabores
      </Text>
      <List.Root aria-labelledby={headingId} listStyle="none" gap={2}>
        {variants.map((variant) => {
          const qty = quantities[variant.id] ?? 0;
          const blocked = !variant.available || submitting;
          return (
            <List.Item
              key={variant.id}
              aria-disabled={variant.available ? undefined : true}
              display="flex"
              alignItems="center"
              justifyContent="space-between"
              gap={3}
              borderWidth="1px"
              borderColor="border.muted"
              rounded="md"
              px={3}
              py={2}
              color={variant.available ? undefined : "fg.muted"}
              bg={variant.available ? undefined : "bg.muted"}
            >
              <Flex direction="column" gap={0.5} minW={0}>
                <Flex align="center" gap={2} wrap="wrap">
                  <Text overflowWrap="anywhere">{variant.name}</Text>
                  {!variant.available && (
                    <Badge colorPalette="gray" variant="subtle">
                      Sin stock
                    </Badge>
                  )}
                </Flex>
                <Text fontSize="sm" fontVariantNumeric="tabular-nums">
                  <FormatNumber value={Number(variant.price)} style="currency" currency="ARS" />
                </Text>
              </Flex>
              <Flex
                role="group"
                aria-label={`Cantidad de ${variant.name}`}
                align="center"
                gap={1}
                flexShrink={0}
              >
                <IconButton
                  size="sm"
                  variant="outline"
                  minW="44px"
                  minH="44px"
                  aria-label={`Quitar uno de ${variant.name}`}
                  disabled={blocked || qty === 0}
                  onClick={() => change(variant.id, -1)}
                >
                  −
                </IconButton>
                <Text
                  minW="2ch"
                  textAlign="center"
                  fontVariantNumeric="tabular-nums"
                  aria-live="polite"
                  data-testid={`qty-${variant.id}`}
                >
                  {qty}
                </Text>
                <IconButton
                  size="sm"
                  variant="outline"
                  minW="44px"
                  minH="44px"
                  aria-label={`Sumar uno de ${variant.name}`}
                  disabled={blocked || qty >= MAX_LINE_QTY}
                  onClick={() => change(variant.id, 1)}
                >
                  +
                </IconButton>
              </Flex>
            </List.Item>
          );
        })}
      </List.Root>
      {error && (
        <Text role="alert" color="fg.error" fontSize="sm">
          {error}
        </Text>
      )}
      <Button
        colorPalette="brand"
        minH="44px"
        disabled={totalUnits === 0 || submitting}
        onClick={() => void submit()}
      >
        {totalUnits === 0 ? "Agregar al carrito" : `Agregar ${totalUnits} al carrito`}
      </Button>
    </Flex>
  );
}
