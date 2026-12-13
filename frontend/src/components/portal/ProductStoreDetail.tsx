"use client";

import { useEffect, useId, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Flex,
  Heading,
  Image,
  List,
  Text,
  FormatNumber,
} from "@chakra-ui/react";
import { gooeyToast } from "goey-toast";
import { useAuth } from "@/contexts/AuthContext";
import { isPortalRole } from "@/lib/portalRoutes";
import { roleDefaultDisplayAudience } from "@/lib/roleAudience";
import { trackEvent } from "@/lib/analytics";
import type { Ga4Item } from "@/lib/ga4-ecommerce";
import { addCartItem } from "@/services/cartService";
import { fetchStoreDetail } from "@/services/storeService";
import type { StoreProductDetail, StoreVariant } from "@/types/pricing";

/**
 * Flavors ("sabores") with the price the backend gives for this audience.
 * An unavailable one stays listed, marked "Sin stock" in text, not only by
 * color (PS6). Picking quantities comes with US-SAB-03.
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

  // With flavors, adding waits for a flavor picker (US-SAB-03): never send a
  // cart line without a flavor.
  const variants = detail.variants ?? [];
  const hasVariants = variants.length > 0;

  return (
    <Flex
      direction={{ base: "column", md: "row" }}
      gap={8}
      align={{ base: "flex-start", md: "center" }}
    >
      <Box boxSize={{ base: "100%", md: "22rem" }} flexShrink={0}>
        {detail.image_url ? (
          <Image
            src={detail.image_url}
            alt={`Imagen de ${detail.name}`}
            htmlWidth={352}
            htmlHeight={352}
            w="100%"
            aspectRatio="1"
            objectFit="cover"
            rounded="lg"
            borderWidth="1px"
            borderColor="border.muted"
          />
        ) : (
          <Box
            w="100%"
            aspectRatio="1"
            bg="bg.muted"
            rounded="lg"
            borderWidth="1px"
            borderColor="border.muted"
          />
        )}
      </Box>

      <Flex direction="column" gap={4} flex="1">
        <Flex direction="column" gap={2}>
          <Flex gap={2} wrap="wrap" alignSelf="flex-start">
            <Badge colorPalette="brand" variant="subtle">
              {detail.category}
            </Badge>
            {(detail.tags ?? []).map((tag) => (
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

        {hasVariants && <VariantList variants={variants} />}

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
          </Box>
          {canBuy && (
            <Button
              colorPalette="brand"
              disabled={adding || hasVariants}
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
