"use client";


import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Container,
  EmptyState,
  Flex,
  FormatNumber,
  Heading,
  Input,
  Separator,
  Skeleton,
  Stack,
  Text,
} from "@chakra-ui/react";
import { ShimmerDot } from "@/components/ui/skeleton";

import { useCallback, useEffect, useState } from "react";
import { Link as NextLink, useRouter } from "@/router/navigation";
import {
  applyCoupon,
  fetchCart,
  removeCartLine,
  removeCoupon,
  setCartItemQty,
} from "@/services/cartService";
import { cartLineName, CartItemOut, CartResponse } from "@/types/orders";

function CartPage() {
  const router = useRouter();
  const [cart, setCart] = useState<CartResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [couponInput, setCouponInput] = useState("");
  const [couponError, setCouponError] = useState<string | null>(null);
  const [loadKey, setLoadKey] = useState(0);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const cartRes = await fetchCart();
        if (cancelled) return;
        setCart(cartRes);
      } catch (error) {
        if (cancelled) return;
        setLoadError(
          error instanceof Error
            ? error.message
            : "No pudimos cargar el carrito"
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [loadKey]);

  const retryLoad = useCallback(() => {
    setLoadError(null);
    setLoading(true);
    setLoadKey((k) => k + 1);
  }, []);

  const changeQty = useCallback(
    async (item: CartItemOut, nextQty: number) => {
      if (nextQty < 1 || busy) return;
      setBusy(true);
      try {
        // Sets this line only: another flavor of the product stays as it is.
        setCart(await setCartItemQty(item.product_id, item.variant_id ?? null, nextQty));
      } finally {
        setBusy(false);
      }
    },
    [busy]
  );

  const removeItem = useCallback(
    async (lineId: string) => {
      if (busy) return;
      setBusy(true);
      try {
        setCart(await removeCartLine(lineId));
      } finally {
        setBusy(false);
      }
    },
    [busy]
  );

  const submitCoupon = useCallback(async () => {
    const code = couponInput.trim();
    if (!code || busy) return;
    setBusy(true);
    setCouponError(null);
    try {
      const next = await applyCoupon(code);
      setCart(next);
      setCouponInput("");
    } catch (error) {
      setCouponError(
        error instanceof Error ? error.message : "Cupón no válido"
      );
    } finally {
      setBusy(false);
    }
  }, [couponInput, busy]);

  const onRemoveCoupon = useCallback(async () => {
    if (busy) return;
    setBusy(true);
    try {
      setCart(await removeCoupon());
      setCouponError(null);
    } finally {
      setBusy(false);
    }
  }, [busy]);

  if (loading) {
    return (
      <Card.Root as="main">
        <Card.Body>
          <Stack gap={3} py={4} role="status">
            <Text srOnly>Cargando tu carrito</Text>
            <Skeleton h="20px" />
            <Skeleton h="20px" />
            <Skeleton h="20px" />
          </Stack>
        </Card.Body>
      </Card.Root>
    );
  }

  if (loadError) {
    return (
      <main>
        <Container maxW="5xl">
        <Alert.Root status="error" role="alert" aria-live="polite">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>No pudimos cargar tu carrito</Alert.Title>
            <Alert.Description>{loadError}</Alert.Description>
          </Alert.Content>
          <Button variant="outline" size="sm" onClick={() => retryLoad()}>
            Reintentar
          </Button>
        </Alert.Root>
        </Container>
      </main>
    );
  }

  if (!cart || cart.items.length === 0) {
    return (
      <Card.Root as="main">
        <Card.Body>
          <EmptyState.Root>
            <EmptyState.Content>
              <EmptyState.Title>Tu carrito está vacío</EmptyState.Title>
              <EmptyState.Description>
                Agregá productos desde el catálogo para empezar.
              </EmptyState.Description>
              <Button colorPalette="brand" asChild>
                <NextLink href="/">Ver catálogo</NextLink>
              </Button>
            </EmptyState.Content>
          </EmptyState.Root>
        </Card.Body>
      </Card.Root>
    );
  }

  const unavailableCount = cart.items.filter(
    (item) => item.available === false
  ).length;
  const hasAvailable = cart.items.some((item) => item.available !== false);

  return (
      <Card.Root as="main">
        <Card.Body>
          <Container maxW="5xl">
          <Stack gap={4}>
            <Heading as="h1" size="lg" textWrap="balance">
              Tu carrito
            </Heading>
            <Text srOnly role="status">
              {cart.items.length} {cart.items.length === 1 ? "producto" : "productos"} en el carrito
            </Text>

            {cart.audience === "premium" && (
              <Badge colorPalette="brand" variant="solid">
                Cliente premium
              </Badge>
            )}

            {unavailableCount > 0 && (
              <Alert.Root status="warning" role="status" aria-live="polite">
                <Alert.Indicator />
                <Alert.Content>
                  <Alert.Title>
                    {unavailableCount === 1
                      ? "Un producto de tu carrito no está disponible"
                      : `${unavailableCount} productos de tu carrito no están disponibles`}
                  </Alert.Title>
                  <Alert.Description>
                    No se incluyen en el total.
                  </Alert.Description>
                </Alert.Content>
              </Alert.Root>
            )}

            <Stack gap={2}>
              {cart.items.map((item) => {
                const unavailable = item.available === false;
                const name = cartLineName(item);
                return (
                <Flex key={item.line_id} justify="space-between" align="center" gap={3} flexWrap="wrap">
                  <Box minW="0" flex="1">
                    <Text
                      fontWeight="medium"
                      overflowWrap="anywhere"
                      color={unavailable ? "fg.muted" : undefined}
                    >
                      {name}
                    </Text>
                    {unavailable ? (
                      <>
                        <Badge colorPalette="red" variant="subtle" mt={1}>
                          {item.issue === "out_of_stock"
                            ? "Sin stock"
                            : "No disponible"}
                        </Badge>
                        {item.issue === "variant_not_available" && (
                          <Text fontSize="sm" color="fg.muted" mt={1}>
                            Este sabor ya no está a la venta. Quitalo del carrito.
                          </Text>
                        )}
                      </>
                    ) : (
                      <Text fontSize="sm" color="fg.muted" fontVariantNumeric="tabular-nums">
                        <FormatNumber value={Number(item.unit_price)} style="currency" currency="ARS" /> c/u
                      </Text>
                    )}
                  </Box>
                  <Flex align="center" gap={2}>
                    <Button
                      size="xs"
                      variant="outline"
                      aria-label={`Quitar un ${name}`}
                      disabled={busy || unavailable || item.qty <= 1}
                      onClick={() => void changeQty(item, item.qty - 1)}
                    >
                      −
                    </Button>
                    <Text fontSize="sm" minW="2ch" textAlign="center" fontVariantNumeric="tabular-nums">
                      {item.qty}
                    </Text>
                    <Button
                      size="xs"
                      variant="outline"
                      aria-label={`Agregar un ${name}`}
                      disabled={busy || unavailable}
                      onClick={() => void changeQty(item, item.qty + 1)}
                    >
                      +
                    </Button>
                  </Flex>
                  <Text
                    fontWeight="medium"
                    minW="8ch"
                    textAlign="right"
                    fontVariantNumeric="tabular-nums"
                    color={unavailable ? "fg.muted" : undefined}
                  >
                    {unavailable ? (
                      "—"
                    ) : (
                      <FormatNumber value={Number(item.total)} style="currency" currency="ARS" />
                    )}
                  </Text>
                  <Button
                    size="xs"
                    variant="ghost"
                    colorPalette="red"
                    aria-label={`Quitar ${name} del carrito`}
                    disabled={busy}
                    onClick={() => void removeItem(item.line_id)}
                  >
                    Quitar
                  </Button>
                </Flex>
                );
              })}
            </Stack>

            <Separator />

            <Box>
              <Stack gap={2}>
                <Text fontSize="sm" fontWeight="medium">
                  ¿Tenés un cupón?
                </Text>
                {cart.coupon && (
                  <Flex align="center" gap={2} justify="space-between">
                    <Text fontSize="sm">
                      Cupón <strong>{cart.coupon.code}</strong> aplicado
                      {cart.discount_amount !== "0" && (
                        <>
                          {" (ahorrás "}
                          <FormatNumber value={Number(cart.discount_amount)} style="currency" currency="ARS" />
                          {")"}
                        </>
                      )}
                    </Text>
                    <Button
                      size="xs"
                      variant="ghost"
                      disabled={busy}
                      onClick={() => void onRemoveCoupon()}
                    >
                      Quitar
                    </Button>
                  </Flex>
                )}
                {!cart.coupon && (
                  <Flex
                    as="form"
                    aria-label="Cupón de descuento"
                    gap={2}
                    onSubmit={(e) => {
                      e.preventDefault();
                      void submitCoupon();
                    }}
                  >
                    <Input
                      aria-label="Código de cupón"
                      name="coupon"
                      autoComplete="off"
                      spellCheck={false}
                      placeholder="Código de cupón…"
                      value={couponInput}
                      onChange={(e) => setCouponInput(e.target.value)}
                      disabled={busy}
                    />
                    <Button
                      type="submit"
                      variant="outline"
                      disabled={busy || couponInput.trim() === ""}
                    >
                      Aplicar
                    </Button>
                  </Flex>
                )}
                {couponError && (
                  <Alert.Root status="error" py={2} aria-live="polite">
                    <Alert.Indicator />
                    <Alert.Content>
                      <Alert.Description>{couponError}</Alert.Description>
                    </Alert.Content>
                  </Alert.Root>
                )}
              </Stack>
            </Box>

            <Separator />

            <Flex direction="column" gap={3}>
              <Flex justify="space-between">
                <Text fontWeight="semibold">Total</Text>
                <Text fontWeight="bold" fontSize="lg" fontVariantNumeric="tabular-nums">
                  <FormatNumber value={Number(cart.total)} style="currency" currency="ARS" />
                </Text>
              </Flex>
              <Flex justify="space-between" align="center">
                {busy ? (
                  <ShimmerDot size="14px" />
                ) : (
                  <Text fontSize="sm" color="fg.muted">
                    Los precios pueden variar según tu audiencia.
                  </Text>
                )}
                <Button
                  colorPalette="brand"
                  disabled={busy || !hasAvailable}
                  onClick={() => router.push("/checkout")}
                >
                  Ir a pagar
                </Button>
              </Flex>
            </Flex>
          </Stack>
          </Container>
        </Card.Body>
      </Card.Root>
  );
}

export default CartPage;
