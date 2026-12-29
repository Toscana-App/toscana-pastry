"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Flex,
  Heading,
  HStack,
  Input,
  NativeSelect,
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
import type {
  ArcaBatchStatsResponse,
  ArcaExpectedImportResult,
  ArcaExpectedInvoice,
  ArcaExpectedListResponse,
  ArcaExpectedStatus,
  ArcaImportBatch,
} from "@/modules/arca/types-extension";

const fmtMoney = (n: number | null | undefined) =>
  n == null
    ? "—"
    : n.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const fmtDate = (d: string | null | undefined) => {
  if (!d) return "—";
  const [y, m, day] = d.split("-");
  return y && m && day ? `${day}/${m}/${y}` : d;
};

const fullNumber = (e: ArcaExpectedInvoice) =>
  `${e.pointOfSale}-${String(e.invoiceNumber).padStart(8, "0")}`;

const STATUS_LABEL: Record<ArcaExpectedStatus, string> = {
  pending: "Pendiente",
  matched: "Matcheado",
  balanced: "Balanceado",
};

const STATUS_COLOR: Record<ArcaExpectedStatus, "orange" | "green" | "teal"> = {
  pending: "orange",
  matched: "green",
  balanced: "teal",
};

function ExpectedStatusBadge({ status }: { status: ArcaExpectedStatus }) {
  return (
    <Badge colorPalette={STATUS_COLOR[status]} variant="subtle">
      {STATUS_LABEL[status]}
    </Badge>
  );
}

export function ExpectedInvoices() {
  const [data, setData] = useState<ArcaExpectedListResponse | null>(null);
  const [batches, setBatches] = useState<ArcaImportBatch[]>([]);
  const [batchStats, setBatchStats] = useState<ArcaBatchStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);

  const [status, setStatus] = useState<"" | "pending" | "matched" | "balanced">("");
  const [batchId, setBatchId] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [importing, setImporting] = useState(false);
  const [templateBusy, setTemplateBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setDown(false);
    try {
      const [list, batchList] = await Promise.all([
        arcaService.listExpectedInvoices({
          ...(status ? { status } : {}),
          ...(batchId != null ? { batchId } : {}),
          limit: 500,
        }),
        arcaService.listBatches().catch(() => ({ success: true, batches: [] as ArcaImportBatch[] })),
      ]);
      setData(list);
      setBatches(batchList.batches);
    } catch (err) {
      if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      else
        toaster.create({
          title: "¡Ups!",
          description: err instanceof Error ? err.message : "No se pudieron cargar las esperadas.",
          type: "error",
        });
    } finally {
      setLoading(false);
    }
  }, [status, batchId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch inicial
    void load();
  }, [load]);

  useEffect(() => {
    if (batchId == null) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reset al cambiar batch
      setBatchStats(null);
      return;
    }
    let active = true;
    arcaService
      .getBatchStats(batchId)
      .then((res) => active && setBatchStats(res))
      .catch(() => active && setBatchStats(null));
    return () => {
      active = false;
    };
  }, [batchId]);

  const onImport = useCallback(
    async (file: File) => {
      setImporting(true);
      try {
        const res: ArcaExpectedImportResult = await arcaService.importExpectedExcel(file);
        if ("batchId" in res) {
          toaster.create({
            title: "Lote importado",
            description: `${res.imported} importadas · ${res.updated} actualizadas · ${res.unchanged} sin cambios (${res.totalRows} filas)`,
            type: "success",
          });
          if (res.errors.length > 0) {
            toaster.create({
              title: "Filas con error",
              description: res.errors
                .slice(0, 5)
                .map((e) => `fila ${e.row}: ${e.error}`)
                .join(" · "),
              type: "error",
            });
          }
        } else {
          toaster.create({
            title: "Formato Emitidos",
            description: `${res.created} creadas en comprobantes emitidos (${res.totalRows} filas)`,
            type: "warning",
          });
        }
        await load();
      } catch (err) {
        toaster.create({
          title: "No se pudo importar",
          description: err instanceof Error ? err.message : "Error al importar el Excel.",
          type: "error",
        });
      } finally {
        setImporting(false);
      }
    },
    [load]
  );

  const onTemplate = useCallback(async () => {
    setTemplateBusy(true);
    try {
      const blob = await arcaService.downloadExpectedTemplate();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "template-facturas-afip.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      toaster.create({
        title: "No se pudo descargar la plantilla",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    } finally {
      setTemplateBusy(false);
    }
  }, []);

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Comprobantes esperados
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

  const invoices = (data?.invoices ?? []).filter((e) => {
    if (!search.trim()) return true;
    const q = search.trim().toLowerCase();
    return (
      e.cuit.toLowerCase().includes(q) ||
      (e.emitterName ?? "").toLowerCase().includes(q) ||
      String(e.invoiceNumber).includes(q)
    );
  });
  const stats = data?.stats;

  return (
    <Flex direction="column" gap={6}>
      <Flex justify="space-between" align="flex-start" gap={3} wrap="wrap">
        <Stack gap={2}>
          <HStack gap={3} align="center">
            <Heading as="h1" fontSize="2xl" textWrap="balance">
              Comprobantes esperados
            </Heading>
            {stats && (
              <Badge colorPalette="orange" variant="subtle">
                {stats.pending} pendientes
              </Badge>
            )}
          </HStack>
          <Text color="fg.muted" fontSize="sm">
            Lo que debería llegar: registrá los comprobantes y matchéalos contra el
            PDF procesado.
          </Text>
          {data && (
            <Text fontSize="sm" color="fg.muted" fontVariantNumeric="tabular-nums">
              {data.total} total
              {stats &&
                ` · ${stats.pending} pendientes · ${stats.matched} matcheados · ${stats.balanced} balanceados`}
            </Text>
          )}
        </Stack>
        <Flex gap={2}>
          <Button variant="outline" size="sm" loading={templateBusy} onClick={() => void onTemplate()}>
            Descargar plantilla
          </Button>
          <Button colorPalette="brand" size="sm" loading={importing} onClick={() => inputRef.current?.click()}>
            Importar Excel
          </Button>
          <input
            ref={inputRef}
            type="file"
            accept=".xlsx,.xls,.csv"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void onImport(f);
              e.target.value = "";
            }}
          />
        </Flex>
      </Flex>

      <Card.Root>
        <Card.Body>
          <Flex gap={3} wrap="wrap" align="center">
            <NativeSelect.Root minW="160px">
              <NativeSelect.Field
                aria-label="Estado"
                value={status}
                onChange={(e) => setStatus(e.target.value as typeof status)}
              >
                <option value="">Todos los estados</option>
                <option value="pending">Pendiente</option>
                <option value="matched">Matcheado</option>
                <option value="balanced">Balanceado</option>
              </NativeSelect.Field>
              <NativeSelect.Indicator />
            </NativeSelect.Root>
            <Input
              type="search"
              aria-label="Buscar CUIT, emisor o número"
              placeholder="Buscar CUIT, emisor o N°…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              maxW="280px"
            />
            {(status || search || batchId != null) && (
              <Button
                size="sm"
                variant="ghost"
                onClick={() => {
                  setStatus("");
                  setSearch("");
                  setBatchId(null);
                }}
              >
                Limpiar
              </Button>
            )}
          </Flex>
        </Card.Body>
      </Card.Root>

      {batchStats?.batch && (
        <Text fontSize="sm" color="fg.muted" fontVariantNumeric="tabular-nums">
          Lote N°{batchStats.batch.id} · {fmtDate(batchStats.batch.importDate?.slice(0, 10))} ·{" "}
          {(batchStats.statusCounts.pending ?? 0)} pendientes ·{" "}
          {(batchStats.statusCounts.matched ?? 0)} matcheados ·{" "}
          {(batchStats.statusCounts.balanced ?? 0)} balanceados
        </Text>
      )}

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
                {data && data.invoices.length === 0
                  ? "Todavía no hay comprobantes esperados. Importá un Excel de AFIP («Mis Comprobantes») para registrar lo que debería llegar."
                  : "Sin resultados con los filtros actuales."}
              </Text>
            </Box>
          ) : (
            <Table.ScrollArea rounded="md">
              <Table.Root size="sm" variant="outline" stickyHeader>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Emisor</Table.ColumnHeader>
                    <Table.ColumnHeader>Doc</Table.ColumnHeader>
                    <Table.ColumnHeader>N°</Table.ColumnHeader>
                    <Table.ColumnHeader>Fecha</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Monto</Table.ColumnHeader>
                    <Table.ColumnHeader>Estado</Table.ColumnHeader>
                    <Table.ColumnHeader>Lote</Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {invoices.map((e) => (
                    <Table.Row key={e.id}>
                      <Table.Cell minW={0}>
                        <Flex direction="column" gap={1} minW={0}>
                          <NextLink
                            href={`/admin/arca/esperadas/${e.id}`}
                            className="text-sm font-bold hover:underline"
                          >
                            {e.emitterName ?? "—"}
                          </NextLink>
                          <Text fontSize="xs" color="fg.muted">
                            {e.cuit}
                          </Text>
                        </Flex>
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap">
                        {arcaInvoiceTypeLabel(e.invoiceType)}
                      </Table.Cell>
                      <Table.Cell>
                        <NextLink
                          href={`/admin/arca/esperadas/${e.id}`}
                          className="text-sm hover:underline tabular-nums"
                        >
                          {fullNumber(e)}
                        </NextLink>
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap" fontVariantNumeric="tabular-nums">
                        {fmtDate(e.issueDate)}
                      </Table.Cell>
                      <Table.Cell
                        textAlign="right"
                        whiteSpace="nowrap"
                        fontVariantNumeric="tabular-nums"
                      >
                        {fmtMoney(e.total)}
                        {e.currency && e.currency !== "ARS" && (
                          <Text as="span" fontSize="xs" color="fg.muted">
                            {" "}
                            {e.currency}
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell>
                        <ExpectedStatusBadge status={e.status ?? "pending"} />
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap" color="fg.muted">
                        {e.batchId != null ? `N°${e.batchId}` : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>
            </Table.ScrollArea>
          )}
        </Card.Body>
      </Card.Root>

      {batches.length > 0 && (
        <Flex gap={2} wrap="wrap">
          {batches.map((b) => (
            <Button
              key={b.id}
              size="xs"
              variant={batchId === b.id ? "solid" : "outline"}
              colorPalette={batchId === b.id ? "brand" : "gray"}
              onClick={() => setBatchId(batchId === b.id ? null : b.id)}
              aria-label={`Lote N°${b.id} — ${b.totalRows} filas`}
            >
              N°{b.id} · {fmtDate(b.importDate?.slice(0, 10))} · {b.totalRows} filas
            </Button>
          ))}
        </Flex>
      )}
    </Flex>
  );
}
