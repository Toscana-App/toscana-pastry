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
  Link,
  Separator,
  SimpleGrid,
  Skeleton,
  Stack,
  Status,
  Text,
} from "@chakra-ui/react";
import { OrderListSkeleton } from "@/components/ui/skeleton";
import { ReceiptUploadSection } from "@/components/orders/ReceiptUploadSection";
import { PORTAL_CONTACT } from "@/components/portal/PortalFooter";
import { CancelOrderDialog } from "@/modules/orders/components/CancelOrderDialog";

import { useCallback, useEffect, useRef, useState } from "react";
import { Link as NextLink } from "@/router/navigation";
import { gooeyToast } from "goey-toast";
import {
  fetchMyOrderByCode,
  fetchMyOrders,
  initOrderPayment,
} from "@/services/ordersService";
import {
  cancelNeedsReview,
  DELIVERY_MODE_LABELS,
  OrderDetail,
  orderItemName,
} from "@/types/orders";
import { orderConflictMessage } from "@/modules/orders/conflicts";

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
  // A cancelled order (or one with a pending request) is never paid online.
  if (order.status !== "new" || order.cancel_requested) return false;
  if (order.payment_method !== "mercadopago") return false;
  return [
    null,
    "",
    "rejected",
    "failed",
  ].includes(order.payment_status);
}

type StatusPalette = "gray" | "brand" | "green" | "red" | "orange";

const STATUS_BADGES: Record<string, { label: string; palette: StatusPalette }> = {
  new: { label: "Nuevo", palette: "gray" },
  confirmed: { label: "Confirmado", palette: "brand" },
  preparing: { label: "En preparación", palette: "orange" },
  pending_delivery: { label: "Listo para enviar", palette: "brand" },
  delivered: { label: "Entregado", palette: "green" },
  cancelled: { label: "Cancelado", palette: "red" },
};

/** Status shown on the card: the pending request and the pickup wording win. */
export function statusBadge(
  order: Pick<OrderDetail, "status" | "delivery_mode" | "cancel_requested">,
): { label: string; palette: StatusPalette } {
  if (order.status === "new" && order.cancel_requested) {
    return { label: "Cancelación pedida", palette: "orange" };
  }
  if (order.status === "pending_delivery" && order.delivery_mode === "pickup") {
    return { label: "Listo para retirar", palette: "brand" };
  }
  return STATUS_BADGES[order.status] ?? STATUS_BADGES.new;
}

/** Statuses where changes go through WhatsApp: Toscana already confirmed. */
const CHANGES_BY_WHATSAPP = new Set(["confirmed", "preparing", "pending_delivery"]);

function PaymentBadge({ order }: { order: OrderDetail }) {
  if (order.paid) {
    return <Badge colorPalette="green" variant="subtle">Pagado</Badge>;
  }
  if (order.payment_method === "cash") {
    return (
      <Badge colorPalette="gray" variant="subtle">
        Pagar en efectivo en la entrega
      </Badge>
    );
  }
  if (order.payment_method === "transfer") {
    return (
      <Badge colorPalette="gray" variant="subtle">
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
  order: listed,
  onPaidChange,
}: {
  order: OrderDetail;
  onPaidChange: () => void;
}) {
  // The cancel response replaces the listed order until the list reloads:
  // a reloaded list brings a new object, and from then on it wins.
  const [cancelled, setCancelled] = useState<{ order: OrderDetail; over: OrderDetail } | null>(
    null,
  );
  const order = cancelled?.over === listed ? cancelled.order : listed;
  const [cancelOpen, setCancelOpen] = useState(false);
  const cancelButtonRef = useRef<HTMLButtonElement>(null);
  const codeRef = useRef<HTMLParagraphElement>(null);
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
            description: "La URL de pago no es segura. Intentá de nuevo.",
          });
          return;
        }
        safeTarget = url.toString();
      }
      window.open(safeTarget, isInternal ? "_self" : "_blank", "noopener");
      gooeyToast.success("¡Pago iniciado!", {
        description: "Completá el pago en la ventana que se abrió.",
      });
      onPaidChange();
    } catch (error) {
      const conflict = orderConflictMessage(error);
      // The order changed in another tab: reload so the card shows it.
      if (conflict) onPaidChange();
      gooeyToast.error("¡Ups! No se pudo iniciar el pago", {
        description:
          conflict ?? (error instanceof Error ? error.message : "Intentá de nuevo."),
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

  const badge = statusBadge(order);
  const needsReview = cancelNeedsReview(order);
  const canCancel = order.status === "new" && !order.cancel_requested;
  const outcome =
    cancelled?.over === listed
      ? order.status === "cancelled"
        ? "Cancelaste el pedido."
        : "Recibimos tu solicitud de cancelación. Como ya pagaste, te escribimos por WhatsApp para coordinar la devolución."
      : null;

  return (
    <Card.Root h="full">
      <Card.Header>
        <Box minW={0}>
          <Text
            ref={codeRef}
            tabIndex={-1}
            outline="none"
            fontWeight="semibold"
            translate="no"
            overflowWrap="anywhere"
          >
            {order.code}
          </Text>
          <Text fontSize="sm" color="fg.muted">
            {formatDate(order.date)} ·{" "}
            {DELIVERY_MODE_LABELS[order.delivery_mode]}
          </Text>
        </Box>
      </Card.Header>
      <Card.Body>
        <Stack gap={3}>
          <Status.Root colorPalette={badge.palette}>
            <Status.Indicator />
            {badge.label}
          </Status.Root>
          <Box aria-live="polite">
            {outcome ? (
              <Alert.Root status="neutral" size="sm">
                <Alert.Content>
                  <Alert.Description>{outcome}</Alert.Description>
                </Alert.Content>
              </Alert.Root>
            ) : null}
          </Box>
          <Flex gap={2} align="center" flexWrap="wrap">
            <PaymentBadge order={order} />
          </Flex>
          <ReceiptUploadSection
            order={order}
            onUpdated={() => onPaidChange()}
            onOrderChanged={onPaidChange}
          />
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
      <Card.Footer flexDirection="column" alignItems="stretch" gap={3}>
        <Flex
          direction={{ base: "column", md: "row-reverse" }}
          justify="space-between"
          align={{ base: "stretch", md: "center" }}
          gap={3}
        >
          <Flex gap={2} flexWrap="wrap" justify={{ base: "flex-start", md: "flex-end" }}>
            <Button
              size="md"
              minH="44px"
              variant="outline"
              onClick={() => void toggleDetail()}
              aria-expanded={expanded}
              loading={loadingDetail}
            >
              {expanded ? "Ocultar detalle" : "Ver detalle"}
            </Button>
            {canPayNow(order) && (
              <Button
                size="md"
                minH="44px"
                colorPalette="brand"
                loading={paying}
                onClick={() => void handlePay()}
              >
                Pagar con Mercado Pago
              </Button>
            )}
          </Flex>
          {canCancel && (
            <>
              <Separator hideFrom="md" />
              <Button
                ref={cancelButtonRef}
                size="md"
                minH="44px"
                variant="ghost"
                colorPalette="red"
                alignSelf="flex-start"
                onClick={() => setCancelOpen(true)}
              >
                Cancelar pedido
              </Button>
            </>
          )}
        </Flex>
        {CHANGES_BY_WHATSAPP.has(order.status) && (
          <Flex align="center" gap={2} flexWrap="wrap">
            <Text fontSize="sm" color="fg.muted">
              Para cambios, escribinos por WhatsApp.
            </Text>
            <Button asChild size="md" minH="44px" variant="outline">
              <Link href={PORTAL_CONTACT.whatsappUrl} target="_blank" rel="noopener noreferrer">
                Escribir por WhatsApp
              </Link>
            </Button>
          </Flex>
        )}
      </Card.Footer>
      {canCancel && (
        <CancelOrderDialog
          order={order}
          needsReview={needsReview}
          open={cancelOpen}
          onOpenChange={setCancelOpen}
          finalFocusEl={() => cancelButtonRef.current}
          onCancelled={(updated) => {
            setCancelled({ order: updated, over: listed });
            // The cancel button is gone: the code is where the card's news starts.
            requestAnimationFrame(() => codeRef.current?.focus());
          }}
          onConfirmedMeanwhile={onPaidChange}
        />
      )}
    </Card.Root>
  );
}

function MyOrdersPage() {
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
      <main>
      <Card.Root>
        <Card.Body>
          <Container maxW="4xl">
            <Stack align="center" gap={3} py={8} textAlign="center">
              <Heading as="h1" size="md">
                Todavía no tenés pedidos
              </Heading>
              <Text fontSize="sm" color="fg.muted">
                Cuando hagas tu primer pedido podrás seguirlo acá.
              </Text>
              <Button colorPalette="brand" asChild>
                <NextLink href="/">Ver catálogo</NextLink>
              </Button>
            </Stack>
          </Container>
        </Card.Body>
      </Card.Root>
      </main>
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
