"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Flex,
  Heading,
  HStack,
  Input,
  Spinner,
  Stack,
  Table,
  Text,
} from "@chakra-ui/react";
import { Link as NextLink } from "@/router/navigation";
import { toaster } from "@/lib/toaster";
import { arcaService } from "@/modules/arca/service";
import { ArcaApiError } from "@/modules/arca/errors";
import { arcaInvoiceTypeLabel } from "@/modules/arca/invoice-types";
import type { ArcaInvoice, ArcaInvoiceListResponse } from "@/modules/arca/types";

const fmtMoney = (n: number | null | undefined) =>
  n == null
    ? "—"
    : n.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const fmtDate = (d: string | null | undefined) => {
  if (!d) return "—";
  const [y, m, day] = d.split("-");
  return y && m && day ? `${day}/${m}/${y}` : d;
};

export function Invoices() {
  const [data, setData] = useState<ArcaInvoiceListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [q, setQ] = useState("");
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const load = useCallback(async (query?: string) => {
    setLoading(true);
    setDown(false);
    try {
      const res = query
        ? await arcaService.searchInvoices(query, 50)
        : await arcaService.listInvoices();
      setData(res);
    } catch (err) {
      if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      else
        toaster.create({
          title: "¡Ups!",
          description: err instanceof Error ? err.message : "No se pudieron cargar las facturas.",
          type: "error",
        });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!q.trim()) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch por query
      void load();
      return;
    }
    const t = setTimeout(() => void load(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q, load]);

  const onDelete = useCallback(
    async (id: number) => {
      setDeletingId(id);
      try {
        await arcaService.deleteInvoice(id);
        toaster.create({ title: "Factura eliminada", type: "success" });
        await load(q.trim() || undefined);
      } catch (err) {
        toaster.create({
          title: "No se pudo eliminar la factura",
          description: err instanceof Error ? err.message : "Error.",
          type: "error",
        });
      } finally {
        setDeletingId(null);
      }
    },
    [load, q]
  );

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Facturas
        </Heading>
        <Card.Root>
          <Card.Body>
            <Stack gap={3}>
              <Text fontWeight="bold" color="red.fg">
                Servicio de documentos ARCA no disponible
              </Text>
              <Text fontSize="sm" color="fg.muted">
                Verificá que el contenedor arca-processor esté en ejecución.
              </Text>
              <Button variant="outline" size="sm" onClick={() => void load()}>
                Reintentar
              </Button>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Flex>
    );
  }

  const invoices = data?.invoices ?? [];

  return (
    <Flex direction="column" gap={6}>
      <HStack gap={3} align="center" wrap="wrap">
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Facturas
        </Heading>
        {data && (
          <Badge colorPalette="teal" variant="subtle">
            {invoices.length} facturas
          </Badge>
        )}
      </HStack>
      <Text color="fg.muted" fontSize="sm">
        Comprobantes creados por el procesador (desde PDF, QR o match de esperadas).
      </Text>

      <Input
        type="search"
        aria-label="Buscar por CUIT, número o emisor"
        placeholder="Buscar por CUIT, N° o emisor…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        maxW="320px"
      />

      <Card.Root>
        <Card.Body>
          {loading ? (
            <Flex justify="center" py={10}>
              <Spinner color="brand.fg" />
            </Flex>
          ) : invoices.length === 0 ? (
            <Box
              borderStyle="solid"
              borderWidth={1}
              borderColor="border"
              rounded="md"
              py={10}
              textAlign="center"
            >
              <Text color="fg.muted">
                {data && data.invoices.length === 0 && !q
                  ? "Todavía no hay facturas creadas. Procesá un documento o confirmá un match de una esperada."
                  : "Sin resultados para la búsqueda."}
              </Text>
            </Box>
          ) : (
            <Table.ScrollArea rounded="md">
              <Table.Root size="sm" variant="outline" stickyHeader>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Emisor (CUIT)</Table.ColumnHeader>
                    <Table.ColumnHeader>Doc</Table.ColumnHeader>
                    <Table.ColumnHeader>N°</Table.ColumnHeader>
                    <Table.ColumnHeader>Fecha</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Monto</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right" />
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {invoices.map((inv) => (
                    <Table.Row key={inv.id}>
                      <Table.Cell>
                        <Text fontSize="sm" fontVariantNumeric="tabular-nums">
                          {inv.emitterCuit}
                        </Text>
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap">
                        {inv.invoiceType != null
                          ? arcaInvoiceTypeLabel(inv.invoiceType)
                          : "—"}
                      </Table.Cell>
                      <Table.Cell>
                        <NextLink
                          href={`/admin/arca/facturas/${inv.id}`}
                          className="text-sm hover:underline tabular-nums"
                        >
                          {inv.fullInvoiceNumber}
                        </NextLink>
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap" fontVariantNumeric="tabular-nums">
                        {fmtDate(inv.issueDate)}
                      </Table.Cell>
                      <Table.Cell
                        textAlign="right"
                        whiteSpace="nowrap"
                        fontVariantNumeric="tabular-nums"
                      >
                        {fmtMoney(inv.total)}
                        {inv.currency !== "ARS" && (
                          <Text as="span" fontSize="xs" color="fg.muted">
                            {" "}
                            {inv.currency}
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell textAlign="right">
                        <Button
                          size="xs"
                          variant="ghost"
                          colorPalette="red"
                          loading={deletingId === inv.id}
                          aria-label={`Eliminar factura ${inv.id}`}
                          onClick={() => void onDelete(inv.id)}
                        >
                          Eliminar
                        </Button>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>
            </Table.ScrollArea>
          )}
        </Card.Body>
      </Card.Root>
    </Flex>
  );
}
