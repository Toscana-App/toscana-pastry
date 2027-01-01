"use client";

import { useEffect, useId, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Flex,
  Heading,
  List,
  Text,
  FormatNumber,
} from "@chakra-ui/react";
import { gooeyToast } from "goey-toast";
import { ProductImage } from "@/components/media/ProductImage";
import { useAuth } from "@/contexts/AuthContext";
import { isPortalRole } from "@/lib/portalRoutes";
import { roleDefaultDisplayAudience } from "@/lib/roleAudience";
import { trackEvent } from "@/lib/analytics";
import { variantCartItems } from "@/lib/ga4-ecommerce";
import type { Ga4Item, VariantQty } from "@/lib/ga4-ecommerce";
import { addCartItem, addCartItems } from "@/services/cartService";
import { fetchStoreDetail } from "@/services/storeService";
import type { StoreProductDetail, StoreVariant } from "@/types/pricing";
import { visibleTags } from "@/modules/allergens/allergens";
import { useAllergenNotice } from "@/modules/allergens/hooks/useAllergenNotice";
import { AllergenSection } from "./AllergenSection";
import { VariantQtyPicker } from "./VariantQtyPicker";

/**
 * Flavors ("sabores") with the price the backend gives for this audience.
 * An unavailable one stays listed, marked "Sin stock" in text, not only by
 * color (PS6). Read-only: who can buy gets the VariantQtyPicker instead.
 */
function VariantList({ variants }: { variants: StoreVariant[] }) {
  const headingId = useId();
  return (
    <Flex direction="column" gap={2} maxW="24rem" w="full">
      <Text fontSize="sm" fontWeight="medium" id={headingId}>
        Sabores
      </Text>
      <List.Root
        aria-labelledby={headingId}
        listStyle="none"
        gap={2}
      >
        {variants.map((variant) => (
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
            <Flex align="center" gap={2} minW={0}>
              <Text overflowWrap="anywhere">{variant.name}</Text>
              {!variant.available && (
                <Badge colorPalette="gray" variant="subtle">
                  Sin stock
                </Badge>
              )}
            </Flex>
            <Text fontVariantNumeric="tabular-nums" flexShrink={0}>
              <FormatNumber value={Number(variant.price)} style="currency" currency="ARS" />
            </Text>
          </List.Item>
        ))}
      </List.Root>
    </Flex>
  );
}

export function ProductStoreDetail({ id }: { id: string }) {
  const allergenNotice = useAllergenNotice();
  const { user } = useAuth();
  const audience = roleDefaultDisplayAudience(user?.role ?? "");
  const canBuy = isPortalRole(user?.role);

  const [detail, setDetail] = useState<StoreProductDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await fetchStoreDetail(id, audience);
        if (!cancelled) {
          setDetail(data);
          const item: Ga4Item = {
            item_id: data.id,
            item_name: data.name,
            price: Number(data.price),
            quantity: 1,
            currency: "ARS",
          };
          trackEvent("view_item", { item });
        }
      } catch {
        if (!cancelled) setNotFound(true);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [id, audience]);

  const addToCart = async () => {
    if (!detail || adding) return;
    setAdding(true);
    try {
      await addCartItem(detail.id, 1);
      const item: Ga4Item = {
        item_id: detail.id,
        item_name: detail.name,
        price: Number(detail.price),
        quantity: 1,
        currency: "ARS",
      };
      trackEvent("select_item", { item });
      trackEvent("add_to_cart", { item });
      gooeyToast.success("¡Agregado al carrito!", { description: detail.name });
    } catch (error) {
      gooeyToast.error("¡Ups! No se pudo agregar al carrito", {
        description:
          error instanceof Error ? error.message : "Intenta de nuevo",
      });
    } finally {
      setAdding(false);
    }
  };

  // Throws on failure: the picker shows the error next to the flavors.
  const addVariants = async (lines: VariantQty[]) => {
    if (!detail) return;
    await addCartItems(
      detail.id,
      lines.map(({ variant, qty }) => ({ variant_id: variant.id, qty })),
    );
    const items = variantCartItems(detail, lines);
    trackEvent("select_item", { items });
    trackEvent("add_to_cart", { items });
    gooeyToast.success("¡Agregado al carrito!", { description: detail.name });
  };

  if (loading) {
    return (
      <Box py={12} textAlign="center" role="status" aria-live="polite">
        <Text color="fg.muted">Cargando producto…</Text>
      </Box>
    );
  }

  if (notFound || !detail) {
    return (
      <Box py={12} textAlign="center" flex="1">
        <Heading size="md" mb={2} textWrap="balance">
          Producto no disponible
        </Heading>
        <Text color="fg.muted">
          El producto que buscás no está disponible en este momento.
        </Text>
      </Box>
    );
  }

  // With flavors, the cart line always carries one: adding goes through the
  // VariantQtyPicker, never the product-level button.
  const variants = detail.variants ?? [];
  const hasVariants = variants.length > 0;
  // No flavor can be bought now: all turned off (PS4) or without stock (PS6).
  const soldOut = hasVariants && variants.every((variant) => !variant.available);

  return (
    <Flex
      direction={{ base: "column", md: "row" }}
      gap={8}
      align={{ base: "flex-start", md: "center" }}
    >
      <Box boxSize={{ base: "100%", md: "22rem" }} flexShrink={0}>
        <ProductImage
          src={detail.image_url}
          placeholder={detail.image_placeholder}
          alt={`Imagen de ${detail.name}`}
          sizes="(min-width: 48em) 352px, 100vw"
          eager
          width={352}
          height={352}
          w="100%"
          h="auto"
          aspectRatio="1"
          objectFit="cover"
          rounded="lg"
          borderWidth="1px"
          borderColor="border.muted"
          fallback={
            <Box
              w="100%"
              aspectRatio="1"
              bg="bg.muted"
              rounded="lg"
              borderWidth="1px"
              borderColor="border.muted"
            />
          }
        />
      </Box>

      <Flex direction="column" gap={4} flex="1">
        <Flex direction="column" gap={2}>
          <Flex gap={2} wrap="wrap" alignSelf="flex-start">
            <Badge colorPalette="brand" variant="subtle">
              {detail.category}
            </Badge>
            {visibleTags(detail.tags).map((tag) => (
              <Badge key={tag} colorPalette="gray" variant="outline">
                {tag}
              </Badge>
            ))}
          </Flex>
          <Heading as="h1" size="2xl" textWrap="balance" overflowWrap="anywhere">
            {detail.name}
          </Heading>
          {detail.description ? (
            <Text color="fg.muted" overflowWrap="anywhere">{detail.description}</Text>
          ) : null}
        </Flex>

        <Flex gap={4} wrap="wrap">
          <Box>
            <Text fontSize="xs" color="fg.muted">
              Rinde
            </Text>
            <Text fontWeight="medium" fontVariantNumeric="tabular-nums">{detail.servings} porciones</Text>
          </Box>
          <Box>
            <Text fontSize="xs" color="fg.muted">
              Preparación
            </Text>
            <Text fontWeight="medium" fontVariantNumeric="tabular-nums">{detail.prep_time_min} min</Text>
          </Box>
        </Flex>

        <AllergenSection
          allergens={detail.allergens ?? []}
          reviewed={detail.allergens_reviewed ?? false}
          notice={allergenNotice}
        />

        {hasVariants &&
          (canBuy ? (
            <VariantQtyPicker variants={variants} onAdd={addVariants} />
          ) : (
            <VariantList variants={variants} />
          ))}

        <Flex
          align="center"
          gap={4}
          borderWidth="1px"
          borderColor="border.muted"
          rounded="md"
          p={4}
          maxW="24rem"
          w="full"
        >
          <Box flex="1">
            <Text fontSize="xs" color="fg.muted">
              {hasVariants ? "Precio desde" : "Precio"}
            </Text>
            <Text fontSize="xl" fontWeight="bold" fontVariantNumeric="tabular-nums">
              <FormatNumber value={Number(detail.price)} style="currency" currency="ARS" />
            </Text>
            {soldOut && (
              <Flex align="center" gap={2} mt={1} wrap="wrap">
                <Badge colorPalette="gray" variant="subtle">
                  Sin stock
                </Badge>
                <Text fontSize="sm" color="fg.muted">
                  Por ahora no hay sabores para comprar.
                </Text>
              </Flex>
            )}
          </Box>
          {canBuy && !hasVariants && (
            <Button
              colorPalette="brand"
              disabled={adding}
              onClick={() => void addToCart()}
              aria-label={`Agregar ${detail.name} al carrito`}
            >
              Agregar al carrito
            </Button>
          )}
        </Flex>
      </Flex>
    </Flex>
  );
}
