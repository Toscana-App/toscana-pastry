"use client";

import { useEffect, useState } from "react";
import {
  Alert,
  Badge,
  Box,
  Button,
  Flex,
  FormatNumber,
  Heading,
  Input,
  InputGroup,
  Pagination,
  Skeleton,
  Text,
} from "@chakra-ui/react";
import { Link as NextLink } from "@/router/navigation";
import { SearchIcon } from "@/components/ui/search-icon";
import { useAuth } from "@/contexts/AuthContext";
import { formatDateTime, centsToPesos } from "@/lib/format";
import { EmptyState } from "@/modules/shared/EmptyState";
import { orderWindowService } from "@/modules/settings/service";
import type { OrderWindow } from "@/modules/settings/types";
import { useOrders } from "../hooks/useOrders";
import { ordersService } from "../service";
import { WeeklySummaryView } from "./WeeklySummaryView";
import {
  adminStatusLabel,
  hasPendingCancelRequest,
  ORDER_STATUS_LABELS,
  ORDER_STATUSES,
  paidAfterCancel,
  type OrderListItem,
  type OrderStatus,
} from "../types";

const PAGE_SIZE = 20;

const STATUS_COLORS: Record<OrderStatus, "blue" | "green" | "gray" | "red" | "orange"> = {
  new: "blue",
  confirmed: "green",
  preparing: "orange",
  pending_delivery: "blue",
  delivered: "gray",
  cancelled: "red",
};

/**
 * O5/S7 — Badge de comprobante de transferencia pendiente de verificación.
 * Solo transfer con comprobante subido, no pagado y en estado accionable
 * (los botones de confirmar/rechazar existen solo hasta "preparando").
 * Sólido mientras nadie lo vio (`receipt_viewed_at === null`), suave después.
 */
const RECEIPT_ACTIONABLE: ReadonlySet<OrderStatus> = new Set([
  "new",
  "confirmed",
  "preparing",
]);

function receiptBadgeOf(order: OrderListItem): {
  label: string;
  solid: boolean;
} | null {
  if (order.payment_method !== "transfer") return null;
  if (!order.receipt_uploaded || order.paid) return null;
  if (!RECEIPT_ACTIONABLE.has(order.status)) return null;
  return order.receipt_viewed_at === null
    ? { label: "Comprobante nuevo", solid: true }
    : { label: "Comprobante pendiente", solid: false };
}

export function OrdersPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [view, setView] = useState<"list" | "weekly">("list");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const {
    items,
    total,
    unpaidCount,
    page,
    query,
    status,
    paid,
    dateFrom,
    dateTo,
    loading,
    error,
    setQuery,
    setStatus,
    setPaid,
    setDateFrom,
    setDateTo,
    goToPage,
  } = useOrders();

  const [orderWindow, setOrderWindow] = useState<OrderWindow | null>(null);
  useEffect(() => {
    let active = true;
    orderWindowService
      .get()
      .then((w) => {
        if (active) setOrderWindow(w);
      })
      .catch(() => {
        if (active) setOrderWindow(null);
      });
    return () => {
      active = false;
    };
  }, []);
  const windowClosed = orderWindow !== null && !orderWindow.open;

  const handleExport = (format: "csv" | "pdf") => {
    setExporting(true);
    setExportError(null);
    ordersService
      .exportReport(
        {
          status: status ?? undefined,
          paid: paid ?? undefined,
          from: dateFrom || undefined,
          to: dateTo || undefined,
        },
        format,
      )
      .catch((e: unknown) =>
        setExportError(
          e instanceof Error ? e.message : "No se pudo generar el archivo",
        ),
      )
      .finally(() => setExporting(false));
  };

  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const hasFilters =
    query.trim().length > 0 ||
    status !== null ||
    paid !== null ||
    dateFrom !== "" ||
    dateTo !== "";

  return (
    <Flex direction="column" gap={5}>
      <Flex align="center" justify="space-between" gap={3} flexWrap="wrap">
        <Flex direction="column" gap={1}>
          <Heading as="h1" fontSize="2xl" textWrap="balance">Pedidos</Heading>
          <Text color="fg.muted" fontVariantNumeric="tabular-nums" aria-live="polite">
            {total} en total
            {unpaidCount > 0 ? ` · ${unpaidCount} sin pagar` : ""}
          </Text>
        </Flex>
        {view === "list" ? (
          <Flex gap={2}>
            <Button
              size="sm"
              variant="outline"
              disabled={exporting || total === 0}
              onClick={() => handleExport("csv")}
            >
              {exporting ? "Generando…" : "Exportar CSV"}
            </Button>
            <Button
              size="sm"
              variant="outline"
              colorPalette="brand"
              disabled={exporting || total === 0}
              onClick={() => handleExport("pdf")}
            >
              {exporting ? "Generando…" : "Exportar PDF"}
            </Button>
          </Flex>
        ) : null}
        {isAdmin ? (
          windowClosed ? (
            <>
              <Button colorPalette="brand" disabled>
                + Nuevo pedido
              </Button>
              <Text fontSize="sm" color="fg.muted">
                La ventana de pedidos está cerrada
              </Text>
            </>
          ) : (
            <Button colorPalette="brand" asChild>
              <NextLink href="/pedidos/nuevo">+ Nuevo pedido</NextLink>
            </Button>
          )
        ) : null}
      </Flex>

      {windowClosed ? (
        <Alert.Root status="warning" borderRadius="md">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>Sección de pedidos cerrada</Alert.Title>
            <Alert.Description>
              {orderWindow?.message || "No se pueden crear pedidos nuevos."}
              {orderWindow?.reopens_at
                ? ` Reabre el ${formatDateTime(orderWindow.reopens_at)}.`
                : ""}
            </Alert.Description>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      {exportError ? (
        <Alert.Root status="error" borderRadius="md">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Title>No se pudo exportar el reporte</Alert.Title>
            <Alert.Description>{exportError}</Alert.Description>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      {}
      <Flex gap={1} borderBottomWidth="1px" borderColor="border">
        {(
          [
            { id: "list", label: "Listado" },
            { id: "weekly", label: "Resumen semanal" },
          ] as const
        ).map((tab) => (
          <Box
            key={tab.id}
            as="button"
            aria-pressed={view === tab.id}
            onClick={() => setView(tab.id)}
            _hover={{ color: "brand.fg" }}
            _focusVisible={{ outline: "2px solid", outlineColor: "brand.focusRing", outlineOffset: "-2px" }}
            px={4}
            py={2}
            fontSize="sm"
            fontWeight={view === tab.id ? "600" : "400"}
            color={view === tab.id ? "brand.fg" : "fg.muted"}
            borderBottomWidth="2px"
            borderBottomColor={view === tab.id ? "brand.solid" : "transparent"}
            cursor="pointer"
          >
            {tab.label}
          </Box>
        ))}
      </Flex>

      {view === "weekly" ? (
        <WeeklySummaryView />
      ) : (
        <>
      <Flex gap={3} flexWrap="wrap" align="center">
        <InputGroup startElement={<SearchIcon />} maxW="320px">
          <Input
            name="q"
            type="search"
            autoComplete="off"
            spellCheck={false}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar por cliente…"
            aria-label="Buscar pedidos por nombre de cliente"
          />
        </InputGroup>

        <Flex gap={1} align="center">
          <Button
            size="sm"
            rounded="full"
            variant={status === null ? "solid" : "outline"}
            colorPalette={status === null ? "brand" : undefined}
            aria-pressed={status === null}
            onClick={() => setStatus(null)}
          >
            Todos
          </Button>
          {ORDER_STATUSES.map((s) => (
            <Button
              key={s}
              size="sm"
              rounded="full"
              whiteSpace="nowrap"
              variant={status === s ? "solid" : "outline"}
              colorPalette={status === s ? "brand" : undefined}
              aria-pressed={status === s}
              onClick={() => setStatus(status === s ? null : s)}
            >
              {ORDER_STATUS_LABELS[s]}
            </Button>
          ))}
          <Button
            size="sm"
            rounded="full"
            whiteSpace="nowrap"
            variant={paid === false ? "solid" : "outline"}
            colorPalette={paid === false ? "orange" : undefined}
            aria-pressed={paid === false}
            onClick={() => setPaid(paid === false ? null : false)}
          >
            Sin pagar
          </Button>
        </Flex>

        <Flex gap={2} align="center">
          <Input
            type="date"
            name="from"
            autoComplete="off"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            maxW="160px"
            aria-label="Filtrar desde fecha"
          />
          <Text color="fg.muted" fontSize="sm">
            a
          </Text>
          <Input
            type="date"
            name="to"
            autoComplete="off"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            maxW="160px"
            aria-label="Filtrar hasta fecha"
          />
        </Flex>
      </Flex>

      {error ? (
        <Alert.Root status="error">
          <Alert.Content>
            <Alert.Title>No se pudo cargar la lista</Alert.Title>
            <Alert.Description>{error}</Alert.Description>
          </Alert.Content>
        </Alert.Root>
      ) : null}

      {loading ? (
        <Flex direction="column" gap={3}>
          {[1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} h="40px" />
          ))}
        </Flex>
      ) : items.length === 0 ? (
        <EmptyState
          title={hasFilters ? "Sin resultados" : "Todavía no hay pedidos"}
          description={
            hasFilters
              ? "Probá cambiar los filtros o la búsqueda."
              : isAdmin
                ? "Cargá el primer pedido desde el wizard."
                : "Los pedidos que haga tu panadero aparecerán acá."
          }
          actionLabel={
            isAdmin && !hasFilters && !windowClosed
              ? "Crear el primer pedido"
              : undefined
          }
          actionHref={
            isAdmin && !hasFilters && !windowClosed ? "/pedidos/nuevo" : undefined
          }
        />
      ) : (
        <Box overflowX="auto" borderWidth="1px" borderColor="border" rounded="md">
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.875rem" }}>
            <thead>
              <tr>
                {[
                  "Fecha",
                  "Cliente",
                  "Teléfono",
                  "Ítems",
                  "Total",
                  "Pago",
                  "Estado",
                  "Ver",
                ].map((h) => (
                  <th
                    key={h}
                    style={{
                      textAlign: h === "Total" ? "right" : "left",
                      padding: "10px 14px",
                      borderBottom: "1px solid var(--chakra-colors-border)",
                      fontWeight: 600,
                      color: "var(--chakra-colors-fg-muted)",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {h === "Ver" ? (
                      <span style={{ position: "absolute", width: "1px", height: "1px", overflow: "hidden", clip: "rect(0 0 0 0)", whiteSpace: "nowrap" }}>
                        Ver
                      </span>
                    ) : (
                      h
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {items.map((order) => (
                <tr key={order.id} style={{ borderBottom: "1px solid var(--chakra-colors-border-muted)" }}>
                  <td style={{ padding: "10px 14px", whiteSpace: "nowrap" }}>
                    {order.date}
                  </td>
                  <td style={{ padding: "10px 14px", fontWeight: 500, overflowWrap: "anywhere" }}>
                    {order.customer_name}
                  </td>
                  <td style={{ padding: "10px 14px", whiteSpace: "nowrap" }}>
                    {order.customer_phone || "—"}
                  </td>
                  <td style={{ padding: "10px 14px", fontVariantNumeric: "tabular-nums" }}>{order.item_count}</td>
                  <td style={{ padding: "10px 14px", whiteSpace: "nowrap", textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
                    <FormatNumber value={centsToPesos(order.total)} style="currency" currency="ARS" />
                  </td>
                  <td style={{ padding: "10px 14px" }}>
                    <Flex gap={1} flexWrap="wrap" align="center">
                      <Badge
                        colorPalette={order.paid ? "green" : "orange"}
                        variant="subtle"
                      >
                        {order.paid ? "Pagado" : "Sin pagar"}
                      </Badge>
                      {(() => {
                        const badge = receiptBadgeOf(order);
                        if (!badge) return null;
                        return badge.solid ? (
                          <Badge colorPalette="orange" variant="solid">
                            {badge.label}
                          </Badge>
                        ) : (
                          <Badge
                            bg="warning.subtle"
                            color="fg.warning"
                            borderWidth="1px"
                            borderColor="warning.border"
                          >
                            {badge.label}
                          </Badge>
                        );
                      })()}
                    </Flex>
                  </td>
                  <td style={{ padding: "10px 14px" }}>
                    <Flex gap={1} flexWrap="wrap" align="center">
                      <Badge colorPalette={STATUS_COLORS[order.status]} variant="subtle">
                        {adminStatusLabel(order)}
                      </Badge>
                      {hasPendingCancelRequest(order) ? (
                        <Badge colorPalette="orange" variant="solid">
                          Cancelación pedida
                          {order.cancel_reason ? `: ${order.cancel_reason}` : ""}
                        </Badge>
                      ) : null}
                      {paidAfterCancel(order) ? (
                        <Badge colorPalette="red" variant="solid">
                          Pagado después de cancelar
                        </Badge>
                      ) : null}
                    </Flex>
                  </td>
                  <td style={{ padding: "10px 14px", textAlign: "right" }}>
                    <Button size="xs" variant="outline" asChild>
                      <NextLink href={`/pedidos/${order.id}`}>Ver</NextLink>
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Box>
      )}

      {!loading && pageCount > 1 ? (
        <Pagination.Root
          colorPalette="brand"
          count={total}
          pageSize={PAGE_SIZE}
          page={page}
          onPageChange={(details) => goToPage(details.page)}
        >
          <Pagination.PrevTrigger />
          <Pagination.Items
            render={(item) =>
              item.type === "page" ? (
                <Pagination.Item type="page" value={item.value}>
                  {item.value}
                </Pagination.Item>
              ) : null
            }
          />
          <Pagination.NextTrigger />
        </Pagination.Root>
      ) : null}
        </>
      )}
    </Flex>
  );
}
