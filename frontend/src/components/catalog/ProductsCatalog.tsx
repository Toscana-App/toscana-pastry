"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Flex,
  SegmentGroup,
  Table,
  Text,
  FormatNumber,
} from "@chakra-ui/react";
import { useRouter, useSearchParams } from "@/router/navigation";
import { Link as NextLink } from "@/router/navigation";
import { ProductImage } from "@/components/media/ProductImage";
import { CatalogSkeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/contexts/AuthContext";
import { gooeyToast } from "goey-toast";
import { isPortalRole } from "@/lib/portalRoutes";
import {
  canSwitchAudience,
  roleAllowedAudiences,
  roleDefaultDisplayAudience,
} from "@/lib/roleAudience";
import { trackEvent } from "@/lib/analytics";
import { catalogItems } from "@/lib/ga4-ecommerce";
import { addCartItem } from "@/services/cartService";
import { fetchStoreList } from "@/services/storeService";
import { downloadPricelistCSV, downloadPricelistPDF } from "@/services/pricingService";
import type { Audience, Product } from "@/types/pricing";
import { visibleTags } from "@/modules/shared/forbidden-tags";

function audienceLabel(audience: Audience): string {
  return audience === "revendedores" ? "Revendedores" : "Consumidor final";
}

/**
 * A product with flavors ("sabores"): its price is the cheapest flavor, shown
 * as "desde". Its row links to the detail, where the flavors are picked
 * (US-SAB-03), so the row never sends a cart line without one.
 */
function hasVariants(product: Product): boolean {
  return (product.variant_count ?? 0) > 0;
}

/** Listed but not for sale: every flavor is turned off (PS4). */
function isSoldOut(product: Product): boolean {
  return product.sellable === false;
}

export function ProductsCatalog() {
  const { user } = useAuth();
  const searchParams = useSearchParams();
  const router = useRouter();

  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [loadErrorDetail, setLoadErrorDetail] = useState("");
  const [retryTick, setRetryTick] = useState(0);
  const [audience, setAudience] = useState<Audience>("revendedores");
  const [addingId, setAddingId] = useState<string | null>(null);
  const [tags, setTags] = useState<string[]>([]);
  const [tagOptions, setTagOptions] = useState<string[]>([]);
  const tagsKey = tags.join(",");

  const q = (searchParams.get("q") ?? "").trim().slice(0, 120);

  const role = user?.role ?? "";
  // Memo: con una lista nueva por render, el efecto de carga volvería a
  // correr en cada render y re-pediría la lista en bucle.
  const allowedAudiences = useMemo(() => roleAllowedAudiences(role), [role]);
  const canSwitch = canSwitchAudience(role);
  const showCart = isPortalRole(user?.role);

  const addToCart = useCallback(
    async (productId: string, name: string) => {
      setAddingId(productId);
      try {
        await addCartItem(productId, 1);
        gooeyToast.success("¡Agregado al carrito!", { description: name });
      } catch (error) {
        gooeyToast.error("¡Ups! No se pudo agregar al carrito", {
          description:
            error instanceof Error ? error.message : "Intenta de nuevo",
        });
      } finally {
        setAddingId(null);
      }
    },
    []
  );

  const processedRoleRef = useRef<string | null>(null);

  useEffect(() => {
    if (processedRoleRef.current === role) return;
    processedRoleRef.current = role;
    const defaultAud = roleDefaultDisplayAudience(role);
    if (allowedAudiences.includes(defaultAud)) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setAudience(defaultAud);
    }
  }, [role, allowedAudiences]);

  useEffect(() => {
    let cancelled = false;

    if (!allowedAudiences.includes(audience)) return;

    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoadError(false);
    setLoadErrorDetail("");

    async function load() {
      try {
        const response = await fetchStoreList(audience, q || undefined, tags);
        if (!cancelled) {
          const visible = response.products ?? [];
          setProducts(visible);
          trackEvent("view_item_list", { items: catalogItems(visible) });
          setTagOptions((previous) => {
            const merged = new Set(previous);
            for (const product of visible) {
              for (const tag of visibleTags(product.tags)) merged.add(tag);
            }
            return Array.from(merged).sort((a, b) =>
              a.toLowerCase().localeCompare(b.toLowerCase()),
            );
          });
        }
      } catch (error) {
        if (cancelled) return;
        setLoadError(true);
        setLoadErrorDetail(
          error instanceof Error && error.message
            ? error.message
            : "Revisá tu conexión e intentá de nuevo.",
        );
        gooeyToast.error("¡Ups! No se pudieron cargar los productos", {
          description:
            error instanceof Error ? error.message : "Intenta de nuevo.",
        });
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [audience, allowedAudiences, q, tagsKey, retryTick]);

  if (allowedAudiences.length === 0) {
    return (
      <Box
        border="1px"
        borderColor="border.muted"
        rounded="md"
        py={10}
        px={4}
        textAlign="center"
      >
        <Text color="fg" fontWeight="medium" mb={1}>
          Iniciá sesión para ver la lista de precios
        </Text>
        <Text color="fg.muted" mb={5}>
          Cada cuenta ve la lista de precios de su rol.
        </Text>
        <Button asChild colorPalette="brand" size="md" minH="44px">
          <NextLink href="/login">Iniciar sesión</NextLink>
        </Button>
      </Box>
    );
  }

  if (loading) {
    return <CatalogSkeleton />;
  }

  if (loadError) {
    return (
      <Box
        border="1px"
        borderColor="border.muted"
        rounded="md"
        py={10}
        px={4}
        textAlign="center"
      >
        <Text color="fg.error" fontWeight="medium" mb={1}>
          No se pudieron cargar los productos
        </Text>
        <Text color="fg.muted" mb={5}>
          {loadErrorDetail || "Revisá tu conexión e intentá de nuevo."}
        </Text>
        <Button
          colorPalette="brand"
          size="md"
          minH="44px"
          onClick={() => setRetryTick((tick) => tick + 1)}
        >
          Reintentar
        </Button>
      </Box>
    );
  }

  return (
    <Flex direction="column" gap={4}>
      <Flex align="center" justify="space-between" gap={3} wrap="wrap">
        {canSwitch ? (
          <SegmentGroup.Root
            size="sm"
            value={audience}
            onValueChange={(details) => {
              setAudience(details.value as Audience);
              setTags([]);
              setTagOptions([]);
            }}
          >
            <SegmentGroup.Indicator />
            <SegmentGroup.Items
              items={allowedAudiences.map((aud) => ({
                value: aud,
                label: audienceLabel(aud),
              }))}
            />
          </SegmentGroup.Root>
        ) : (
          <Badge colorPalette="brand" size="lg">{audienceLabel(audience)}</Badge>
        )}

        <Flex gap={2} align="center" wrap="wrap">
          {q && (
            <Badge colorPalette="brand" variant="subtle" size="lg" px={3} py={1}>
              Búsqueda: {q}
            </Badge>
          )}
          {q && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => router.replace("/")}
              aria-label={`Quitar búsqueda ${q}`}
            >
              Quitar
            </Button>
          )}
          {role === "admin" && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  downloadPricelistCSV(audience).catch(
                    (error: unknown) =>
                      gooeyToast.error("No se pudo exportar el CSV", {
                        description:
                          error instanceof Error
                            ? error.message
                            : "Intenta de nuevo.",
                      }),
                  )
                }
              >
                Exportar CSV
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() =>
                  downloadPricelistPDF(audience).catch(
                    (error: unknown) =>
                      gooeyToast.error("No se pudo exportar el PDF", {
                        description:
                          error instanceof Error
                            ? error.message
                            : "Intenta de nuevo.",
                      }),
                  )
                }
              >
                Exportar PDF
              </Button>
            </>
          )}
        </Flex>
      </Flex>

      {tagOptions.length > 0 ? (
        <Flex gap={2} wrap="wrap" role="group" aria-label="Filtrar por tags">
          {tagOptions.map((tag) => {
            const active = tags.some(
              (item) => item.toLowerCase() === tag.toLowerCase(),
            );
            return (
              <Button
                key={tag}
                size="sm"
                rounded="full"
                variant={active ? "solid" : "subtle"}
                colorPalette={active ? "brand" : "gray"}
                aria-pressed={active}
                onClick={() =>
                  setTags((current) =>
                    current.some(
                      (item) => item.toLowerCase() === tag.toLowerCase(),
                    )
                      ? current.filter(
                          (item) => item.toLowerCase() !== tag.toLowerCase(),
                        )
                      : [...current, tag],
                  )
                }
              >
                {tag}
              </Button>
            );
          })}
        </Flex>
      ) : null}

      {products.length === 0 ? (
        <Box
          border="1px"
          borderColor="border.muted"
          rounded="md"
          py={10}
          textAlign="center"
        >
          <Text color="fg.muted">
            {q
              ? `No hay productos que coincidan con «${q}».`
              : "No hay productos para esta audiencia."}
          </Text>
        </Box>
      ) : (
        <Table.ScrollArea rounded="md">
          <Table.Root size="md" variant="outline" interactive>
            <Table.Header>
              <Table.Row bg="bg.muted">
                <Table.ColumnHeader>Producto</Table.ColumnHeader>
                <Table.ColumnHeader w="11rem" textAlign="end">Precio</Table.ColumnHeader>
                {showCart && <Table.ColumnHeader srOnly>Agregar</Table.ColumnHeader>}
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {products.map((product) => (
                <Table.Row key={product.id}>
                  <Table.Cell>
                    <Flex align="center" gap={3} minW={0}>
                      <Box
                        boxSize="2.5rem"
                        rounded="md"
                        overflow="hidden"
                        bg="bg.muted"
                        flexShrink={0}
                      >
                        <ProductImage
                          src={product.image_url}
                          placeholder={product.image_placeholder}
                          alt={`Imagen de ${product.name}`}
                          sizes="40px"
                          width={40}
                          height={40}
                          boxSize="100%"
                          objectFit="cover"
                          fallback={null}
                        />
                      </Box>
                      <Flex direction="column" gap={1} minW={0}>
                        <NextLink
                          href={`/tienda/${product.id}`}
                          style={{
                            color: "inherit",
                            fontWeight: 500,
                            textDecoration: "none",
                          }}
                        >
                          {product.name}
                        </NextLink>
                        <Flex gap={2} align="center" wrap="wrap">
                          <Text fontSize="sm" color="fg.muted">
                            {product.category}
                          </Text>
                          {visibleTags(product.tags).map((tag) => (
                            <Badge key={tag} size="xs" variant="outline" colorPalette="gray">
                              {tag}
                            </Badge>
                          ))}
                        </Flex>
                      </Flex>
                    </Flex>
                  </Table.Cell>
                  <Table.Cell textAlign="end" fontVariantNumeric="tabular-nums">
                    <Flex direction="column" gap={0.5} align="flex-end">
                      <Text fontWeight="medium">
                        {product.price === null ? (
                          "—"
                        ) : (
                          <>
                            {hasVariants(product) && "desde "}
                            <FormatNumber value={Number(product.price)} style="currency" currency="ARS" />
                          </>
                        )}
                      </Text>
                      {isSoldOut(product) && (
                        <Badge size="sm" colorPalette="gray" variant="subtle">
                          Sin stock
                        </Badge>
                      )}
                      {product.price_per_serving && (
                        <Text fontSize="xs" color="fg.muted">
                          <FormatNumber value={Number(product.price_per_serving)} style="currency" currency="ARS" /> por porción
                        </Text>
                      )}
                    </Flex>
                  </Table.Cell>
                  {showCart && (
                    <Table.Cell textAlign="end">
                      {isSoldOut(product) ? null : hasVariants(product) ? (
                        <Button
                          asChild
                          size="sm"
                          variant="outline"
                          colorPalette="brand"
                          minH="44px"
                        >
                          <NextLink
                            href={`/tienda/${product.id}`}
                            aria-label={`Elegir sabor de ${product.name}`}
                          >
                            Elegir sabor
                          </NextLink>
                        </Button>
                      ) : (
                        <Button
                          size="sm"
                          variant="outline"
                          colorPalette="brand"
                          minH="44px"
                          disabled={addingId !== null}
                          onClick={() => void addToCart(product.id, product.name)}
                          aria-label={`Agregar ${product.name} al carrito`}
                        >
                          Agregar
                        </Button>
                      )}
                    </Table.Cell>
                  )}
                </Table.Row>
              ))}
            </Table.Body>
          </Table.Root>
        </Table.ScrollArea>
      )}
    </Flex>
  );
}
