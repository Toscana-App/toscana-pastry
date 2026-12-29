"use client";


import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Container,
  Flex,
  FormatNumber,
  Heading,
  SimpleGrid,
  Skeleton,
  Stack,
  Status,
  Text,
} from "@chakra-ui/react";
import { OrderListSkeleton } from "@/components/ui/skeleton";
import { ReceiptUploadSection } from "@/components/orders/ReceiptUploadSection";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "@/router/navigation";
import { gooeyToast } from "goey-toast";
import {
  fetchMyOrderByCode,
  fetchMyOrders,
  initOrderPayment,
} from "@/services/ordersService";
import { OrderDetail, orderItemName } from "@/types/orders";

const PAGE_SIZE = 10;

function Money({ value, ...rest }: { value: string; fontWeight?: string }) {
  return (
    <Text as="span" fontVariantNumeric="tabular-nums" {...rest}>
      <FormatNumber value={Number(value)} style="currency" currency="ARS" />
    </Text>
  );
}

function canPayNow(order: OrderDetail): boolean {
  if (order.paid) return false;
  if (order.payment_method !== "mercadopago") return false;
  return [
    null,
    "",
    "rejected",
    "failed",
  ].includes(order.payment_status);
}

const STATUS_BADGES: Record<
  string,
  { label: string; palette: "gray" | "brand" | "green" | "red" | "orange" }
> = {
  new: { label: "Nuevo", palette: "gray" },
  confirmed: { label: "Confirmado", palette: "brand" },
  preparing: { label: "Pendiente preparación", palette: "orange" },
  pending_delivery: { label: "Pendiente entrega", palette: "brand" },
  delivered: { label: "Entregado", palette: "green" },
  cancelled: { label: "Cancelado", palette: "red" },
};

function PaymentBadge({ order }: { order: OrderDetail }) {
  if (order.paid) {
    return <Badge colorPalette="green" variant="subtle">Pagado</Badge>;
  }
  if (order.payment_method === "cash") {
    return (
      <Badge colorPalette="yellow" variant="subtle">
        Pagar en efectivo en la entrega
      </Badge>
    );
  }
  if (order.payment_method === "transfer") {
    return (
      <Badge colorPalette="blue" variant="subtle">
        Pagar por transferencia
      </Badge>
    );
  }
  switch (order.payment_status) {
    case "pending":
      return (
        <Badge colorPalette="gray" variant="subtle">
          Pagando…
        </Badge>
      );
    case "rejected":
      return (
        <Badge colorPalette="red" variant="subtle">
          Pago rechazado
        </Badge>
      );
    case "failed":
      return (
        <Badge colorPalette="red" variant="subtle">
          Pago fallido
        </Badge>
      );
    default:
      return (
        <Badge colorPalette="gray" variant="subtle">
          Pendiente de pago
        </Badge>
      );
  }
}

function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString("es-AR", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function OrderCard({
  order,
  onPaidChange,
}: {
  order: OrderDetail;
  onPaidChange: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [paying, setPaying] = useState(false);

  const handlePay = useCallback(async () => {
    setPaying(true);
    try {
      const { checkout_url } = await initOrderPayment(
        order.id,
        crypto.randomUUID()
      );
      const isInternal =
        checkout_url.startsWith("/") && !checkout_url.startsWith("//");
      let safeTarget: string;
      if (isInternal) {
        safeTarget = checkout_url;
      } else {
        let url: URL | null = null;
        try {
          url = new URL(checkout_url);
        } catch {
          url = null;
        }
        if (!url || url.protocol !== "https:") {
          gooeyToast.error("¡Ups! No se pudo iniciar el pago", {
            description: "La URL de pago no es segura. Intenta de nuevo.",
          });
          return;
        }
        safeTarget = url.toString();
      }
      window.open(safeTarget, isInternal ? "_self" : "_blank", "noopener");
      gooeyToast.success("¡Pago iniciado!", {
        description: "Completa el pago en la ventana que se abrió.",
      });
      onPaidChange();
    } catch (error) {
      gooeyToast.error("¡Ups! No se pudo iniciar el pago", {
        description:
          error instanceof Error ? error.message : "Intenta de nuevo.",
      });
    } finally {
      setPaying(false);
    }
  }, [order.id, onPaidChange]);

  const toggleDetail = useCallback(async () => {
    if (expanded) {
      setExpanded(false);
      return;
    }
    if (detail) {
      setExpanded(true);
      return;
    }
    setLoadingDetail(true);
    try {
      setDetail(await fetchMyOrderByCode(order.code));
      setExpanded(true);
    } catch (error) {
      gooeyToast.error("¡Ups! No se pudo cargar el detalle", {
        description:
          error instanceof Error ? error.message : "Intentá de nuevo.",
      });
    } finally {
      setLoadingDetail(false);
    }
  }, [expanded, detail, order.code]);

  const statusBadge = STATUS_BADGES[order.status] ?? STATUS_BADGES.new;

  return (
    <Card.Root h="full">
      <Card.Header>
        <Box minW={0}>
          <Text fontWeight="semibold" translate="no" overflowWrap="anywhere">{order.code}</Text>
          <Text fontSize="sm" color="fg.muted">
            {formatDate(order.date)} ·{" "}
            {order.delivery_mode === "delivery" ? "A domicilio" : "Retiro"}
          </Text>
        </Box>
      </Card.Header>
      <Card.Body>
        <Stack gap={3}>
          <Status.Root colorPalette={statusBadge.palette}>
            <Status.Indicator />
            {statusBadge.label}
          </Status.Root>
          <Flex gap={2} align="center" flexWrap="wrap">
            <PaymentBadge order={order} />
          </Flex>
          <ReceiptUploadSection order={order} onUpdated={() => onPaidChange()} />
          <Money value={order.total} fontWeight="bold" />

          {expanded && !detail && loadingDetail && (
            <Stack gap={2}>
              <Skeleton h="16px" />
              <Skeleton h="16px" />
            </Stack>
          )}

          {expanded && detail && (
            <Stack gap={2} fontSize="sm" aria-live="polite">
              {detail.delivery_address && (
                <Text overflowWrap="anywhere">
                  Dirección: {detail.delivery_address}
                </Text>
              )}
              {detail.coupon_code && (
                <Text>
                  Cupón: {detail.coupon_code}
                  {detail.discount_amount !== null &&
                    detail.discount_amount !== "0" && (
                      <>
                        {" (ahorras "}
                        <Money value={detail.discount_amount} />
                        {")"}
                      </>
                    )}
                </Text>
              )}
              <Box>
                {detail.items.map((item) => (
                  <Flex
                    key={`${item.product_id}:${item.variant_id ?? ""}`}
                    justify="space-between"
                    gap={2}
                  >
                    <Text minW={0} overflowWrap="anywhere">
                      {orderItemName(item)} × {item.quantity}
                    </Text>
                    <Money value={item.total} />
                  </Flex>
                ))}
              </Box>
            </Stack>
          )}
        </Stack>
      </Card.Body>
      <Card.Footer justifyContent="space-between" flexWrap="wrap" gap={2}>
        <Button
          size="sm"
          variant="outline"
          onClick={() => void toggleDetail()}
          aria-expanded={expanded}
          loading={loadingDetail}
        >
          {expanded ? "Ocultar detalle" : "Ver detalle"}
        </Button>
        {canPayNow(order) && (
          <Button
            size="sm"
            colorPalette="brand"
            loading={paying}
            onClick={() => void handlePay()}
          >
            Pagar con Mercado Pago
          </Button>
        )}
      </Card.Footer>
    </Card.Root>
  );
}

function MyOrdersPage() {
  const router = useRouter();
  const [orders, setOrders] = useState<OrderDetail[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const refresh = useCallback(() => setRefreshKey((k) => k + 1), []);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const res = await fetchMyOrders(page, PAGE_SIZE);
        if (cancelled) return;
        setOrders(res.orders);
        setTotal(res.total);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof Error ? err.message : "No pudimos cargar tus pedidos"
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [page, refreshKey]);

  if (loading) {
    return <OrderListSkeleton />;
  }

  if (error) {
    return (
      <main>
      <Container maxW="4xl">
      <Alert.Root status="error" aria-live="polite">
        <Alert.Indicator />
        <Alert.Content>
          <Alert.Title>¡Ups! No pudimos cargar tus pedidos</Alert.Title>
          <Alert.Description>{error}</Alert.Description>
          <Flex justify="flex-end" mt={2}>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                setError(null);
                setLoading(true);
                refresh();
              }}
            >
              Reintentar
            </Button>
          </Flex>
        </Alert.Content>
      </Alert.Root>
      </Container>
      </main>
    );
  }

  if (!orders || orders.length === 0) {
    return (
      <Card.Root as="main">
        <Card.Body>
          <Container maxW="4xl">
            <Stack align="center" gap={3} py={8} textAlign="center">
              <Heading as="h1" size="md">
                Todavía no tenés pedidos
              </Heading>
              <Text fontSize="sm" color="fg.muted">
                Cuando hagas tu primer pedido podrás seguirlo acá.
              </Text>
              <Button
                colorPalette="brand"
                onClick={() => router.push("/")}
              >
                Ver catálogo
              </Button>
            </Stack>
          </Container>
        </Card.Body>
      </Card.Root>
    );
  }

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <main>
    <Stack gap={4} maxW="4xl" mx="auto" px={3} pt={2} pb={6}>
      <Heading as="h1" size="lg" textWrap="balance">
        Mis pedidos
      </Heading>
      <SimpleGrid columns={{ base: 1, md: 2, lg: 3 }} gap={3} alignItems="start">
        {orders.map((order) => (
          <OrderCard key={order.id} order={order} onPaidChange={refresh} />
        ))}
      </SimpleGrid>
      {pageCount > 1 && (
        <Flex justify="center" align="center" gap={3} mt={2}>
          <Button
            size="sm"
            variant="outline"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Anterior
          </Button>
          <Text fontSize="sm" fontVariantNumeric="tabular-nums" aria-live="polite">
            {page} / {pageCount}
          </Text>
          <Button
            size="sm"
            variant="outline"
            disabled={page >= pageCount}
            onClick={() => setPage((p) => Math.min(pageCount, p + 1))}
          >
            Siguiente
          </Button>
        </Flex>
      )}
    </Stack>
    </main>
  );
}

export default MyOrdersPage;
