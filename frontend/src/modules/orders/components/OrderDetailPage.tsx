"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Badge,
  Box,
  Button,
  Dialog,
  Flex,
  FormatNumber,
  Heading,
  HStack,
  Skeleton,
  Stack,
  Text,
  VStack,
} from "@chakra-ui/react";
import { Link as NextLink } from "@/router/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { formatPct, centsToPesos } from "@/lib/format";
import { ApiError, apiErrorCode } from "@/lib/api";
import { invoicesService } from "@/modules/invoicing/service";
import { InvoiceDialog } from "@/modules/invoicing/components/InvoiceDialog";
import { DeliveryQrSection } from "./delivery_qr_section";
import { InvoiceResult } from "@/modules/invoicing/components/InvoiceResult";
import {
  isFacturable,
  type Invoice,
  type InvoiceComprobante,
  type InvoiceCreatePayload,
  type InvoiceItemPayload,
} from "@/modules/invoicing/types";
import { ordersService, receiptUrl } from "../service";
import {
  ALLOWED_TRANSITIONS,
  ORDER_STATUS_LABELS,
  type OrderDetail,
  type OrderStatus,
  type WhatsAppLink,
  adminStatusLabel,
  hasPendingCancelRequest,
  paidAfterCancel,
} from "../types";

const STATUS_COLORS: Record<OrderStatus, "blue" | "green" | "gray" | "red" | "orange"> = {
  new: "blue",
  confirmed: "green",
  preparing: "orange",
  pending_delivery: "blue",
  delivered: "gray",
  cancelled: "red",
};

/** Mensajes amigables para los errores de emisión de factura (sin stack traces). */
function invoiceErrorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 409) return "El pedido ya tiene comprobante.";
    if (e.status === 503)
      return "Facturación no configurada. Revisá la configuración del emisor.";
  }
  return e instanceof Error ? e.message : "No se pudo emitir la factura";
}

interface OrderDetailPageProps {
  orderId: string;
}


/** Message for a failed admin action: the backend's Spanish `detail`. */
export function orderActionErrorMessage(e: unknown, fallback: string): string {
  return e instanceof Error && e.message ? e.message : fallback;
}

/** A cancellation request arrived after the page loaded (409 with this code). */
const CANCEL_REQUEST_PENDING = "cancel_request_pending";

/** The codes that `PATCH /orders/{id}/paid` sends in `detail` with a 409. */
const MARK_PAID_CONFLICTS: Record<string, string> = {
  order_already_paid: "El pedido ya está marcado como pagado.",
  receipt_required: "Falta el comprobante de la transferencia.",
  payment_in_progress: "Hay un pago de Mercado Pago en curso para este pedido.",
};

function markPaidErrorMessage(e: unknown): string {
  if (e instanceof ApiError && e.status === 409) {
    const detail = (e.payload as { detail?: unknown } | null)?.detail;
    if (typeof detail === "string" && detail in MARK_PAID_CONFLICTS) {
      return MARK_PAID_CONFLICTS[detail];
    }
  }
  return orderActionErrorMessage(e, "No se pudo marcar como pagado");
}

export function OrderDetailPage({ orderId }: OrderDetailPageProps) {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [whatsapp, setWhatsApp] = useState<WhatsAppLink | null>(null);
  const [whatsappLoading, setWhatsappLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [pendingTransition, setPendingTransition] = useState<OrderStatus | null>(null);
  const [invoiceOpen, setInvoiceOpen] = useState(false);
  const [issued, setIssued] = useState<Invoice | null>(null);
  const [issuing, setIssuing] = useState(false);
  const [invoiceError, setInvoiceError] = useState<string | null>(null);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [receiptBusy, setReceiptBusy] = useState(false);
  const [pendingReceipt, setPendingReceipt] = useState<"reject" | "delete" | null>(null);

  useEffect(() => {
    if (!orderId) return;
    let cancelled = false;
    ordersService
      .getDetail(orderId)
      .then((d) => {
        if (!cancelled) setOrder(d);
      })
      .catch((e) => {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : "No se pudo cargar el pedido");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [orderId]);

  // A request that arrived after the page loaded: load the order again so
  // the notice and its Aceptar / Descartar buttons show up.
  const reloadOnPendingRequest = useCallback(
    (e: unknown) => {
      if (!order || apiErrorCode(e) !== CANCEL_REQUEST_PENDING) return;
      ordersService.getDetail(order.id).then(setOrder, () => {});
    },
    [order],
  );

  const runTransition = useCallback(
    async (status: OrderStatus) => {
      if (!order) return;
      setActionLoading(true);
      setActionError(null);
      try {
        const updated = await ordersService.changeStatus(order.id, status);
        setOrder(updated);
      } catch (e) {
        setActionError(orderActionErrorMessage(e, "La transición falló"));
        reloadOnPendingRequest(e);
      } finally {
        setActionLoading(false);
        setPendingTransition(null);
      }
    },
    [order, reloadOnPendingRequest],
  );

  const sendWhatsApp = useCallback(async () => {
    if (!order) return;
    setWhatsappLoading(true);
    try {
      setWhatsApp(await ordersService.whatsapp(order.id));
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "No se pudo generar el enlace");
    } finally {
      setWhatsappLoading(false);
    }
  }, [order]);

  const markPaid = useCallback(async () => {
    if (!order) return;
    setActionLoading(true);
    setActionError(null);
    try {
      const result = await ordersService.markPaid(order.id);
      setOrder({ ...order, paid: result.paid });
    } catch (e) {
      setActionError(markPaidErrorMessage(e));
      reloadOnPendingRequest(e);
    } finally {
      setActionLoading(false);
    }
  }, [order, reloadOnPendingRequest]);

  const confirmReceipt = useCallback(async () => {
    if (!order) return;
    setActionLoading(true);
    setActionError(null);
    try {
      setOrder(await ordersService.confirmReceipt(order.id));
    } catch (e) {
      setActionError(orderActionErrorMessage(e, "No se pudo confirmar el comprobante"));
      reloadOnPendingRequest(e);
    } finally {
      setActionLoading(false);
    }
  }, [order, reloadOnPendingRequest]);

  const dismissCancelRequest = useCallback(async () => {
    if (!order) return;
    setActionLoading(true);
    setActionError(null);
    try {
      setOrder(await ordersService.dismissCancelRequest(order.id));
    } catch (e) {
      setActionError(orderActionErrorMessage(e, "No se pudo descartar la solicitud"));
    } finally {
      setActionLoading(false);
    }
  }, [order]);

  const runReceiptAction = useCallback(
    async (action: "reject" | "delete") => {
      if (!order) return;
      setReceiptBusy(true);
      setActionError(null);
      try {
        if (action === "reject") {
          setOrder(await ordersService.rejectReceipt(order.id));
        } else {
          await ordersService.deleteReceipt(order.id);
          setOrder(await ordersService.getDetail(order.id));
        }
        setPendingReceipt(null);
      } catch (e) {
        setActionError(e instanceof Error ? e.message : "La operación falló");
      } finally {
        setReceiptBusy(false);
      }
    },
    [order],
  );

  const comprobante = useMemo<InvoiceComprobante | null>(() => {
    if (issued != null) {
      return {
        punto_venta: issued.punto_venta,
        numero: issued.numero,
        cae: issued.cae,
        cae_vto: issued.cae_vto,
        pdf_url: issued.pdf_url,
        id: issued.id,
      };
    }
    if (order?.invoice != null) {
      return {
        punto_venta: null,
        numero: order.invoice.numero,
        cae: order.invoice.cae,
        cae_vto: order.invoice.cae_vto,
        pdf_url: order.invoice.pdf_url,
      };
    }
    return null;
  }, [issued, order]);

  const canInvoice =
    isAdmin &&
    order != null &&
    comprobante == null &&
    isFacturable(order.status, order.paid);

  const invoiceItems: InvoiceItemPayload[] = useMemo(
    () =>
      order
        ? order.items.map((it) => ({
            descripcion: it.note
              ? `${it.display_name} — ${it.note}`
              : it.display_name,
            cantidad: it.qty,
            precio_unit: it.qty > 0 ? Math.round(it.rounded / it.qty) : 0,
          }))
        : [],
    [order],
  );

  const issueInvoice = useCallback(
    async (payload: InvoiceCreatePayload) => {
      setIssuing(true);
      setInvoiceError(null);
      try {
        const inv = await invoicesService.create(payload);
        setIssued(inv);
        setInvoiceOpen(false);
      } catch (e) {
        setInvoiceError(invoiceErrorMessage(e));
      } finally {
        setIssuing(false);
      }
    },
    [],
  );

  const downloadInvoicePdf = useCallback(async () => {
    if (!comprobante) return;
    setDownloadingPdf(true);
    try {
      await invoicesService.downloadPdf(comprobante.pdf_url);
    } catch (e) {
      setInvoiceError(
        e instanceof Error ? e.message : "No se pudo descargar el PDF",
      );
    } finally {
      setDownloadingPdf(false);
    }
  }, [comprobante]);

  if (loading) {
    return (
      <Stack gap={3} maxW="720px">
        <Skeleton h="32px" />
        <Skeleton h="96px" />
        <Skeleton h="160px" />
      </Stack>
    );
  }

  if (error || !order) {
    return (
      <Alert.Root status="error" maxW="640px">
        <Alert.Content>
          <Alert.Title>No se pudo cargar el pedido</Alert.Title>
          <Alert.Description>{error ?? "Pedido no encontrado"}</Alert.Description>
        </Alert.Content>
      </Alert.Root>
    );
  }

  const nextStatuses = isAdmin ? ALLOWED_TRANSITIONS[order.status] : [];

  // O5/S7 — Comprobante de transferencia pendiente de verificación.
  const isTransfer = order.payment_method === "transfer";
  const receiptPending =
    isTransfer &&
    order.receipt_uploaded &&
    !order.paid &&
    (order.status === "new" || order.status === "confirmed" || order.status === "preparing");
  // With a pending request the admin first accepts or dismisses it.
  const canConfirmReceipt =
    receiptPending &&
    (order.status === "new" || order.status === "confirmed") &&
    !hasPendingCancelRequest(order);
  const canDeleteReceipt =
    isTransfer && order.receipt_uploaded && order.status === "delivered";
  const transferSinComprobante = isTransfer && !order.receipt_uploaded;

  return (
    <Flex direction="column" gap={5}>
      <Flex align="center" justify="space-between" gap={3} flexWrap="wrap">
        <HStack gap={3} align="center">
          <Heading as="h1" fontSize="2xl" textWrap="balance">Pedido {order.id.slice(0, 8)}</Heading>
          <Badge colorPalette={STATUS_COLORS[order.status]} variant="subtle">
            {adminStatusLabel(order)}
          </Badge>
          <Badge
            colorPalette={order.paid ? "green" : "orange"}
            variant="subtle"
          >
            {order.paid ? "Pagado" : "Sin pagar"}
          </Badge>
          {hasPendingCancelRequest(order) ? (
            <Badge colorPalette="orange" variant="solid">Cancelación pedida</Badge>
          ) : null}
          {paidAfterCancel(order) ? (
            <Badge colorPalette="red" variant="solid">Pagado después de cancelar</Badge>
          ) : null}
        </HStack>
        <Button variant="ghost" asChild>
          <NextLink href="/pedidos">Volver al listado</NextLink>
        </Button>
      </Flex>

      {isAdmin && hasPendingCancelRequest(order) ? (
        <Alert.Root status="warning">
          <Alert.Indicator />
          <Alert.Content gap={2}>
            <Alert.Title>El cliente pidió cancelar este pedido</Alert.Title>
            <Alert.Description>
              {order.cancel_reason ? `Motivo: ${order.cancel_reason}` : "No dio motivo."}
              {order.cancel_note ? ` (${order.cancel_note})` : ""} No se puede
              confirmar hasta aceptar o descartar la solicitud. Si ya pagó, la
              devolución se coordina a mano.
            </Alert.Description>
            <Flex gap={2} flexWrap="wrap" mt={1}>
              <Button
                size="sm"
                colorPalette="red"
                loading={actionLoading}
                onClick={() => setPendingTransition("cancelled")}
              >
                Cancelar pedido
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={actionLoading}
                onClick={() => void dismissCancelRequest()}
              >
                Descartar solicitud
              </Button>
            </Flex>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      {isAdmin && paidAfterCancel(order) ? (
        <Alert.Root status="error">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>Pagado después de cancelar</Alert.Title>
            <Alert.Description>
              Mercado Pago aprobó un pago de este pedido cuando ya estaba
              cancelado. El pedido sigue cancelado: coordiná la devolución.
            </Alert.Description>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      <Box borderWidth="1px" borderColor="border" rounded="md" p={4}>
        <VStack align="start" gap={2}>
          <Text fontWeight="600" overflowWrap="anywhere">{order.customer.name}</Text>
          <Text color="fg.muted" fontSize="sm">{order.customer.phone}</Text>
          <HStack gap={4} fontSize="sm" color="fg.muted" wrap="wrap">
            <Text>Fecha del pedido: {order.date}</Text>
            <Text>
              Margen: {order.margin_pct == null ? "margen del negocio" : formatPct(order.margin_pct)}
            </Text>
            {order.whatsapp_sent_at ? (
              <Text>WhatsApp enviado: {order.whatsapp_sent_at}</Text>
            ) : null}
          </HStack>
        </VStack>
      </Box>

      {isAdmin && receiptPending ? (
        <Box borderWidth="2px" borderColor="orange.solid" bg="warning.subtle" rounded="md" p={4}>
          <VStack align="start" gap={3}>
            <HStack gap={2} align="center">
              <Text fontWeight="700">Comprobante de transferencia cargado</Text>
              {order.receipt_viewed_at == null ? (
                <Badge colorPalette="orange" variant="solid">
                  Sin ver
                </Badge>
              ) : null}
            </HStack>
            {order.receipt_content_type?.startsWith("image/") ? (
              <img
                src={receiptUrl(order.id)}
                alt="Comprobante de la transferencia"
                loading="lazy"
                style={{
                  maxWidth: "280px",
                  maxHeight: "280px",
                  objectFit: "contain",
                  borderRadius: "4px",
                }}
              />
            ) : (
              <HStack gap={3} align="center">
                <Button size="sm" variant="outline" asChild>
                  <a href={receiptUrl(order.id)} target="_blank" rel="noreferrer">
                    Ver comprobante (PDF)
                  </a>
                </Button>
                <Text fontSize="sm" color="fg.muted">
                  {order.receipt_content_type ?? "archivo"}
                </Text>
              </HStack>
            )}
            <HStack gap={2} wrap="wrap">
              {canConfirmReceipt ? (
                <Button
                  colorPalette="green"
                  loading={actionLoading}
                  onClick={() => {
                    void confirmReceipt();
                  }}
                >
                  Confirmar comprobante
                </Button>
              ) : null}
              <Button
                colorPalette="red"
                variant="outline"
                onClick={() => setPendingReceipt("reject")}
              >
                Rechazar comprobante
              </Button>
            </HStack>
          </VStack>
        </Box>
      ) : null}

      {}
      <Box borderWidth="1px" borderColor="border" rounded="md" overflowX="auto">
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.875rem" }}>
          <thead>
            <tr>
              {["Producto", "Cant.", "Porc.", "Nota", "Base", "Margen", "Final", "Ajuste"].map((h) => (
                <th
                  key={h}
                  style={{
                    textAlign: ["Cant.", "Porc.", "Base", "Margen", "Final", "Ajuste"].includes(h) ? "right" : "left",
                    padding: "10px 14px",
                    borderBottom: "1px solid var(--chakra-colors-border)",
                    fontWeight: 600,
                    color: "var(--chakra-colors-fg-muted)",
                    whiteSpace: "nowrap",
                  }}
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {order.items.map((item, idx) => (
              <tr key={`${item.product_id}-${idx}`} style={{ borderBottom: "1px solid var(--chakra-colors-border-muted)" }}>
                <td style={{ padding: "10px 14px", fontWeight: 500, overflowWrap: "anywhere" }}>{item.display_name}</td>
                <td style={{ padding: "10px 14px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>{item.qty}</td>
                <td style={{ padding: "10px 14px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>{item.portions}</td>
                <td style={{ padding: "10px 14px", maxWidth: "220px", overflowWrap: "anywhere" }}>{item.note}</td>
                <td style={{ padding: "10px 14px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
                  <FormatNumber value={centsToPesos(item.price.base)} style="currency" currency="ARS" />
                </td>
                <td style={{ padding: "10px 14px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
                  {formatPct(item.price.margin_pct)}
                </td>
                <td style={{ padding: "10px 14px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
                  <FormatNumber value={centsToPesos(item.price.final)} style="currency" currency="ARS" />
                </td>
                <td style={{ padding: "10px 14px", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
                  <FormatNumber value={centsToPesos(item.rounded)} style="currency" currency="ARS" />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Box>

      {}
      {order.items.map((item, idx) =>
        item.lines.length > 0 || item.missing_ingredients.length > 0 ? (
          <Box
            key={`lines-${item.product_id}-${idx}`}
            borderWidth="1px"
            borderColor="border.muted"
            rounded="md"
            p={3}
          >
            <Text fontSize="sm" fontWeight="600" mb={2}>
              {item.display_name} — líneas de costo
            </Text>
            {item.lines.length > 0 ? (
              <Stack gap={1}>
                {item.lines.map((line) => (
                  <HStack key={line.ingredient_id} justify="space-between" fontSize="sm">
                    <Text color={line.is_missing ? "red.fg" : "fg.muted"}>
                      {line.ingredient_name} · {line.qty} {line.unit}
                      {line.is_missing ? " (sin precio)" : ""}
                    </Text>
                    <Text fontVariantNumeric="tabular-nums"><FormatNumber value={centsToPesos(line.cost)} style="currency" currency="ARS" /></Text>
                  </HStack>
                ))}
              </Stack>
            ) : (
              <Text fontSize="sm" color="fg.muted">
                Sin líneas de costo (producto sin precio completo).
              </Text>
            )}
            {item.missing_ingredients.length > 0 ? (
              <Alert.Root status="warning" mt={2}>
                <Alert.Content>
                  <Alert.Description fontSize="sm">
                    Insumos sin precio al momento de crear:{" "}
                    {item.missing_ingredients.join(", ")}.
                  </Alert.Description>
                </Alert.Content>
              </Alert.Root>
            ) : null}
          </Box>
        ) : null,
      )}

      {}
      <HStack justify="flex-end" gap={2}>
        <Text fontWeight="600">Total</Text>
        <Text fontWeight="700" fontSize="xl" fontVariantNumeric="tabular-nums">
          <FormatNumber value={centsToPesos(order.total)} style="currency" currency="ARS" />
        </Text>
      </HStack>

      {}
      {isAdmin ? (
        <HStack gap={3} wrap="wrap">
          {order.status === "new" ? (
            <Button variant="outline" asChild>
              <NextLink href={`/pedidos/${order.id}/editar`}>Editar</NextLink>
            </Button>
          ) : null}
          {order.paid ? (
            <Text fontSize="sm" color="fg.muted" alignSelf="center">
              Pago registrado
            </Text>
          ) : receiptPending ? null : (
            <>
            <Button
              variant="outline"
              colorPalette="green"
              loading={actionLoading}
              disabled={transferSinComprobante}
              onClick={() => {
                void markPaid();
              }}
            >
              Marcar pagado
            </Button>
            {transferSinComprobante ? (
              <Text fontSize="sm" color="fg.muted" alignSelf="center">
                El cliente aún no cargó el comprobante de la transferencia
              </Text>
            ) : null}
            </>
          )}
          {nextStatuses.map((s) => (
            <Button
              key={s}
              colorPalette={s === "cancelled" ? "red" : "brand"}
              variant={s === "cancelled" ? "outline" : "solid"}
              loading={actionLoading && pendingTransition === s}
              onClick={() => setPendingTransition(s)}
            >
              Pasar a {ORDER_STATUS_LABELS[s].toLowerCase()}
            </Button>
          ))}
          <Button
            variant="outline"
            loading={whatsappLoading}
            onClick={() => {
              void sendWhatsApp();
            }}
          >
            WhatsApp
          </Button>
          {canInvoice ? (
            <Button variant="outline" onClick={() => setInvoiceOpen(true)}>
              Facturar
            </Button>
          ) : null}
          {canDeleteReceipt ? (
            <Button
              variant="ghost"
              colorPalette="red"
              onClick={() => setPendingReceipt("delete")}
            >
              Borrar comprobante
            </Button>
          ) : null}
        </HStack>
      ) : null}

      {isAdmin && comprobante != null ? (
        <InvoiceResult
          comprobante={comprobante}
          impTotal={issued?.imp_total ?? null}
          downloading={downloadingPdf}
          onDownload={() => {
            void downloadInvoicePdf();
          }}
        />
      ) : null}

      {whatsapp ? (
        <Alert.Root status="success">
          <Alert.Content>
            <Alert.Title>Enlace de WhatsApp</Alert.Title>
            <HStack mt={2} gap={3} wrap="wrap">
              <Text fontSize="sm" color="fg.muted" maxW="480px" overflowWrap="anywhere">
                {whatsapp.message}
              </Text>
              <Button size="sm" colorPalette="brand" asChild>
                <a href={whatsapp.url} target="_blank" rel="noreferrer">
                  Abrir chat
                </a>
              </Button>
            </HStack>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      {actionError ? (
        <Alert.Root status="error">
          <Alert.Content>
            <Alert.Description>{actionError}</Alert.Description>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      {isAdmin ? (
        <DeliveryQrSection orderId={order.id} orderStatus={order.status} />
      ) : null}

      {}
      <Dialog.Root
        open={pendingTransition !== null}
        onOpenChange={(e) => {
          if (!e.open) setPendingTransition(null);
        }}
        role="alertdialog"
      >
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content overscrollBehavior="contain">
            <Dialog.Header>
              <Dialog.Title>
                ¿Pasar el pedido a {pendingTransition ? ORDER_STATUS_LABELS[pendingTransition] : ""}?
              </Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <Text>
                {pendingTransition === "confirmed"
                  ? "Al confirmar se descuenta stock de los insumos. Si no alcanza, el pedido queda sin cambios."
                  : pendingTransition === "cancelled"
                    ? "Al cancelar se devuelve el stock que se había descontado."
                    : "Esta acción no se puede deshacer desde la interfaz."}
              </Text>
            </Dialog.Body>
            <Dialog.Footer>
              <Button variant="ghost" onClick={() => setPendingTransition(null)}>
                Cancelar
              </Button>
              <Button
                colorPalette={pendingTransition === "cancelled" ? "red" : "brand"}
                loading={actionLoading}
                onClick={() => {
                  if (pendingTransition) void runTransition(pendingTransition);
                }}
              >
                Confirmar
              </Button>
            </Dialog.Footer>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      <Dialog.Root
        open={pendingReceipt !== null}
        onOpenChange={(e) => {
          if (!e.open) setPendingReceipt(null);
        }}
        role="alertdialog"
      >
        <Dialog.Backdrop />
        <Dialog.Positioner>
          <Dialog.Content overscrollBehavior="contain">
            <Dialog.Header>
              <Dialog.Title>
                {pendingReceipt === "reject"
                  ? "¿Rechazar el comprobante?"
                  : "¿Borrar el comprobante?"}
              </Dialog.Title>
            </Dialog.Header>
            <Dialog.Body>
              <Text>
                {pendingReceipt === "reject"
                  ? "El rechazo cancela el pedido y el comprobante queda irrevocable: no se puede volver a cargar en este pedido. El cliente deberá crear un nuevo pedido para retomar la compra. Esta acción no se puede deshacer desde la interfaz."
                  : "Se pierde el archivo del comprobante. El medio de pago queda registrado en el pedido."}
              </Text>
            </Dialog.Body>
            <Dialog.Footer>
              <Button variant="ghost" onClick={() => setPendingReceipt(null)}>
                Cancelar
              </Button>
              <Button
                colorPalette="red"
                loading={receiptBusy}
                onClick={() => {
                  if (pendingReceipt) void runReceiptAction(pendingReceipt);
                }}
              >
                {pendingReceipt === "reject" ? "Rechazar" : "Borrar"}
              </Button>
            </Dialog.Footer>
          </Dialog.Content>
        </Dialog.Positioner>
      </Dialog.Root>

      <InvoiceDialog
        open={invoiceOpen}
        onOpenChange={(o) => setInvoiceOpen(o)}
        orderId={order.id}
        orderCode={order.id.slice(0, 8)}
        total={order.total}
        receptorNombreInicial={order.customer.name}
        items={invoiceItems}
        issuing={issuing}
        error={invoiceError}
        onConfirm={(payload) => {
          void issueInvoice(payload);
        }}
      />
    </Flex>
  );
}
