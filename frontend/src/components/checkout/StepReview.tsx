"use client";


import {
  Alert,
  Box,
  Button,
  Code,
  DataList,
  Flex,
  Heading,
  Skeleton,
  Stack,
  Text,
  FormatNumber,
} from "@chakra-ui/react";
import { useState } from "react";
import { PaymentCard } from "@/components/checkout/PaymentCard";
import { ReceiptUploadSection } from "@/components/orders/ReceiptUploadSection";
import { trackEvent } from "@/lib/analytics";
import { cartItems } from "@/lib/ga4-ecommerce";
import { toaster } from "@/lib/toaster";
import { cartLineErrorOf } from "@/services/cartService";
import { createPortalOrder } from "@/services/ordersService";
import { pickupSentence } from "@/modules/storefront/service";
import type { StorefrontState } from "@/modules/storefront/hooks/useStorefront";
import type { StorefrontInfo } from "@/modules/storefront/types";
import {
  cartLineName,
  CartResponse,
  DELIVERY_MODE_LABELS,
  DeliveryMode,
  OrderDetail,
  PortalOrderPayload,
} from "@/types/orders";
import {
  AddressSelection,
  ContactData,
  PaymentData,
} from "./checkoutTypes";

function formatDate(value: string): string {
  if (!value) return "—";
  const d = new Date(`${value}T00:00:00`);
  return d.toLocaleDateString("es-AR", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

export function StepReview({
  contact,
  address,
  delivery,
  storefront,
  payment,
  cart,
  onBack,
  onConfirmed,
}: {
  contact: ContactData;
  address: AddressSelection | null;
  /** Reached only once a mode is picked, so it is never `null` here. */
  delivery: { date: string; delivery_mode: DeliveryMode };
  /** Pickup data of the shop; `info: null` while the admin has not loaded it. */
  storefront: StorefrontState;
  payment: PaymentData;
  cart: CartResponse;
  onBack: () => void;
  onConfirmed: (order: OrderDetail) => void;
}) {
  const [submitting, setSubmitting] = useState(false);
  const [windowClosed, setWindowClosed] = useState(false);
  // A pickup order is confirmed only once the customer saw where to go.
  const pickupPending = delivery.delivery_mode === "pickup" && storefront.kind !== "ready";

  const availableItems = cart.items.filter((item) => item.available !== false);

  const confirm = async () => {
    if (windowClosed || pickupPending || submitting) return;
    setSubmitting(true);
    try {
      const payload: PortalOrderPayload = {
        items: availableItems.map((item) => ({
          product_id: item.product_id,
          ...(item.variant_id ? { variant_id: item.variant_id } : {}),
          quantity: item.qty,
          portion_note: "",
        })),
        date: delivery.date,
        phone: contact.phone,
        delivery_mode: delivery.delivery_mode,
        delivery_address:
          delivery.delivery_mode === "delivery" ? (address?.line ?? "") : null,
        payment_method: payment.payment_method,
        coupon_code: cart.coupon?.code ?? null,
      };
      const order = await createPortalOrder(payload);
      trackEvent("order_confirmed", {
        order_code: order.code,
        payment_method: order.payment_method,
        delivery_mode: order.delivery_mode,
        total: order.total,
      });
      trackEvent("purchase", {
        transaction_id: order.code,
        value: Number(order.total),
        currency: "ARS",
        items: cartItems(cart),
        payment_method: order.payment_method,
      });
      onConfirmed(order);
    } catch (error) {
      const message = error instanceof Error ? error.message : "";
      const lineError = cartLineErrorOf(error);
      if (lineError) {
        const line = availableItems.find(
          (item) => (item.variant_id ?? null) === lineError.variant_id,
        );
        toaster.create({
          title: line
            ? `${cartLineName(line)} ya no está disponible`
            : "Un producto de tu carrito ya no está disponible",
          description: "Volvé al carrito, quitalo e intentá de nuevo.",
          type: "error",
        });
      } else if (message === "order_window_closed") {
        setWindowClosed(true);
      } else {
        toaster.create({
          title:
            message === "out_of_stock"
              ? "Algunos productos quedaron sin stock"
              : "No se pudo crear el pedido",
          description:
            message === "out_of_stock"
              ? "Revisá tu carrito: quitá los productos sin stock e intentá de nuevo."
              : message || "Intentá de nuevo",
          type: "error",
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (windowClosed) {
    return (
      <Stack gap={4} maxW="md">
        <Alert.Root status="error" aria-live="polite">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>La ventana de pedidos está cerrada</Alert.Title>
            <Alert.Description>
              Por ahora no podemos aceptar pedidos. Volvé más tarde; el
              enlace &quot;Nuevo pedido&quot; se habilitará solo.
            </Alert.Description>
          </Alert.Content>
        </Alert.Root>
        <Flex justify="flex-end">
          <Button variant="outline" onClick={onBack}>
            Volver
          </Button>
        </Flex>
      </Stack>
    );
  }

  return (
    <Stack gap={4} maxW="md">
      <Box
        borderWidth="1px"
        borderColor="border.muted"
        rounded="md"
        p={4}
      >
        <DataList.Root columns={{ base: 1, md: 2 }} gap={2}>
          <DataList.Item>
            <DataList.ItemLabel>Contacto</DataList.ItemLabel>
            <DataList.ItemValue>
              {contact.name}
              <Text fontSize="sm" color="fg.muted">
                {contact.phone} · {contact.email}
              </Text>
            </DataList.ItemValue>
          </DataList.Item>

          <DataList.Item>
            <DataList.ItemLabel>Dirección</DataList.ItemLabel>
            <DataList.ItemValue>
              {delivery.delivery_mode === "delivery" ? (
                address?.line || "—"
              ) : (
                <PickupPlace storefront={storefront} />
              )}
            </DataList.ItemValue>
          </DataList.Item>

          <DataList.Item>
            <DataList.ItemLabel>Entrega</DataList.ItemLabel>
            <DataList.ItemValue>
              {formatDate(delivery.date)}
              <Text fontSize="sm" color="fg.muted">
                {DELIVERY_MODE_LABELS[delivery.delivery_mode]}
              </Text>
            </DataList.ItemValue>
          </DataList.Item>

          <DataList.Item>
            <DataList.ItemLabel>Pago</DataList.ItemLabel>
            <DataList.ItemValue>
              {payment.payment_method === "mercadopago"
                ? "Mercado Pago (online)"
                : payment.payment_method === "transfer"
                  ? "Transferencia bancaria"
                  : "Efectivo en la entrega"}
            </DataList.ItemValue>
          </DataList.Item>
        </DataList.Root>
      </Box>

      <Box
        borderWidth="1px"
        borderColor="border.muted"
        rounded="md"
        p={4}
      >
        <Stack gap={2}>
          {availableItems.map((item) => (
            <Flex key={item.line_id} justify="space-between" gap={2}>
              <Text fontSize="sm" minW={0} overflowWrap="anywhere">
                {cartLineName(item)} × {item.qty}
              </Text>
              <Text fontSize="sm" fontVariantNumeric="tabular-nums"><FormatNumber value={Number(item.total)} style="currency" currency="ARS" /></Text>
            </Flex>
          ))}
          {cart.coupon && (
            <Flex justify="space-between" gap={2}>
              <Text fontSize="sm" color="green.fg">
                Cupón {cart.coupon.code}
              </Text>
              <Text fontSize="sm" color="green.fg">
                −<FormatNumber value={Number(cart.discount_amount)} style="currency" currency="ARS" />
              </Text>
            </Flex>
          )}
          <Flex justify="space-between" borderTopWidth="1px" pt={2}>
            <Text fontWeight="semibold">Total</Text>
            <Text fontWeight="bold" fontVariantNumeric="tabular-nums"><FormatNumber value={Number(cart.total)} style="currency" currency="ARS" /></Text>
          </Flex>
        </Stack>
      </Box>

      <Flex justify="space-between" gap={3}>
        <Button variant="outline" onClick={onBack} disabled={submitting}>
          Volver
        </Button>
        <Button
          colorPalette="brand"
          onClick={confirm}
          loading={submitting}
          disabled={windowClosed || pickupPending}
        >
          Confirmar pedido
        </Button>
      </Flex>
    </Stack>
  );
}

/**
 * Where to pick the order up. While the shop's data loads or fails, it says
 * so: "we send it by WhatsApp" is only for a shop with no data loaded.
 */
function PickupPlace({ storefront }: { storefront: StorefrontState }) {
  if (storefront.kind === "loading") {
    return <Skeleton as="span" display="block" h="1.25em" w="80%" />;
  }
  if (storefront.kind === "error") {
    return (
      <Stack gap={2} align="start" role="status">
        <Text>No pudimos cargar la dirección de retiro.</Text>
        <Button variant="outline" size="sm" minH="44px" onClick={storefront.retry}>
          Reintentar
        </Button>
      </Stack>
    );
  }
  return <>{pickupSentence(storefront.info)}</>;
}

export function CheckoutSuccess({
  order,
  storefront = null,
}: {
  order: OrderDetail;
  /** Pickup data of the shop, for a pickup order. */
  storefront?: StorefrontInfo | null;
}) {
  const [uploaded, setUploaded] = useState<OrderDetail | null>(null);
  const current = uploaded?.id === order.id ? uploaded : order;
  return (
    <Stack gap={4} maxW="md" align="center" textAlign="center" py={8}>
      <Heading as="h1" srOnly textWrap="balance">
        Pedido recibido
      </Heading>
      <Text fontSize="2xl" fontWeight="bold" color="green.fg" textWrap="balance">
        ¡Pedido recibido!
      </Text>
      <Text color="fg.muted">
        Tu código de pedido es
      </Text>
      <Code fontSize="lg" px={3} py={1} translate="no" overflowWrap="anywhere">
        {order.code}
      </Code>
      <Stack gap={0}>
        <Text fontWeight="semibold">{DELIVERY_MODE_LABELS[order.delivery_mode]}</Text>
        <Text fontSize="sm" color="fg.muted">
          {order.delivery_mode === "pickup"
            ? pickupSentence(storefront)
            : order.delivery_address}
        </Text>
      </Stack>
      {current.payment_method !== "transfer" && (
        <Text fontSize="sm" color="fg.muted">
          {current.payment_method === "cash"
            ? "Recordá: pagás en efectivo en la entrega o el retiro."
            : "El pago se procesa online; podés dar seguimiento en Mis pedidos."}
        </Text>
      )}
      {current.payment_method === "transfer" ? (
        // One message for transfer: the account data and the receipt upload.
        <Box w="100%">
          <ReceiptUploadSection order={current} onUpdated={setUploaded} />
        </Box>
      ) : (
        <Box w="100%">
          <PaymentCard order={order} />
        </Box>
      )}
    </Stack>
  );
}
