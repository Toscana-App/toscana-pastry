"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Field,
  Flex,
  HStack,
  Heading,
  Input,
  NativeSelect,
  Spinner,
  Stack,
  Table,
  Text,
} from "@chakra-ui/react";
import { toaster } from "@/lib/toaster";
import { arcaService } from "@/modules/arca/service";
import { ArcaApiError } from "@/modules/arca/errors";
import type {
  ArcaBucketConcept,
  ArcaTaxBreakdownListResponse,
  ArcaTaxReconciliationItem,
  ArcaTaxReconciliationReason,
  ArcaTaxReconciliationStatus,
} from "@/modules/arca/types-extension";

const fmtMoney = new Intl.NumberFormat("es-AR", {
  style: "currency",
  currency: "ARS",
});

const STATUS_META: Record<
  ArcaTaxReconciliationStatus,
  { label: string; palette: "orange" | "gray" | "green" | "red" }
> = {
  completable: { label: "Por completar", palette: "orange" },
  manual: { label: "Manual", palette: "gray" },
  ok: { label: "OK", palette: "green" },
  divergent: { label: "Divergente", palette: "red" },
};

const REASON_LABEL: Record<ArcaTaxReconciliationReason, string> = {
  no_total: "Sin total en el comprobante",
  no_expected: "Sin entrada esperada vinculada",
  arca_no_breakdown: "ARCA sin desglose (tipo de comprobante no derivable)",
  arca_missing_breakdown: "A/M sin desglose en ARCA",
  not_required: "No requiere comparación con ARCA",
  arca_sum_mismatch: "El desglose de ARCA no suma el total",
  arca_available: "Hay desglose consistente en ARCA",
  matches_arca: "Coincide con el desglose de ARCA",
  no_arca_reference: "Hay desglose pero ARCA no tiene referencia",
  accepted: "Diferencia reconocida con la huella vigente",
  differs: "Difiere del desglose de ARCA",
};

const CONCEPT_LABEL: Record<
  ArcaBucketConcept,
  string | ((rate: number | null) => string)
> = {
  NET_TAXED: "Neto gravado",
  VAT: (rate: number | null) => `IVA ${rate}%`,
  NET_UNTAXED: "Neto no gravado",
  EXEMPT: "Exento",
  UNDISCRIMINATED: "Impuesto no discriminado",
  OTHER: "Otros",
};

function conceptLabel(concept: ArcaBucketConcept, rate: number | null): string {
  const label = CONCEPT_LABEL[concept];
  return typeof label === "string" ? label : label(rate);
}

function periodOptions(): Array<{ value: string; label: string }> {
  const now = new Date();
  const y = now.getFullYear();
  const m = now.getMonth() + 1;
  const mm = String(m).padStart(2, "0");
  const prev = m === 1 ? { y: y - 1, m: 12 } : { y, m: m - 1 };
  const q = Math.ceil(m / 3);
  const months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  return [
    { value: `${y}-${mm}`, label: `${months[m - 1]} ${y} (mes actual)` },
    { value: `${prev.y}-${String(prev.m).padStart(2, "0")}`, label: `${months[prev.m - 1]} ${prev.y}` },
    { value: `${y}-Q${q}`, label: `Q${q} ${y}` },
    { value: `${y}`, label: `Año ${y}` },
  ];
}

function ItemDetail({
  item,
  onNormalize,
  onAck,
  onUnack,
  busy,
}: {
  item: ArcaTaxReconciliationItem;
  onNormalize: () => void;
  onAck: (note: string) => void;
  onUnack: () => void;
  busy: boolean;
}) {
  const [note, setNote] = useState("");

  return (
    <Stack gap={4}>
      <HStack gap={3} wrap="wrap" align="center">
        <Text fontSize="sm" color="fg.muted">
          Motivo: <Text as="span" color="fg">{REASON_LABEL[item.reason]}</Text>
        </Text>
        {item.arcaFingerprint && (
          <Text fontSize="xs" fontFamily="mono" color="fg.muted">
            huella {item.arcaFingerprint.slice(0, 12)}…
          </Text>
        )}
        {item.ackStale && (
          <Badge colorPalette="orange" variant="subtle">
            La huella de ARCA cambió: el reconocimiento está desactualizado
          </Badge>
        )}
      </HStack>

      {item.buckets.length > 0 && (
        <Table.ScrollArea maxH="320px" rounded="md">
          <Table.Root size="sm" variant="outline">
            <Table.Header>
              <Table.Row>
                <Table.ColumnHeader>Concepto</Table.ColumnHeader>
                <Table.ColumnHeader textAlign="right">Tasa</Table.ColumnHeader>
                <Table.ColumnHeader textAlign="right">Factura</Table.ColumnHeader>
                <Table.ColumnHeader textAlign="right">ARCA</Table.ColumnHeader>
                <Table.ColumnHeader textAlign="right">Diferencia</Table.ColumnHeader>
                <Table.ColumnHeader textAlign="center">Coincide</Table.ColumnHeader>
              </Table.Row>
            </Table.Header>
            <Table.Body>
              {item.buckets.map((b) => (
                <Table.Row key={b.key}>
                  <Table.Cell whiteSpace="nowrap">
                    <Text fontSize="sm">{conceptLabel(b.concept, b.rate)}</Text>
                  </Table.Cell>
                  <Table.Cell textAlign="right" whiteSpace="nowrap" fontVariantNumeric="tabular-nums">
                    {b.rate != null ? `${b.rate}%` : "—"}
                  </Table.Cell>
                  <Table.Cell
                    textAlign="right"
                    whiteSpace="nowrap"
                    fontVariantNumeric="tabular-nums"
                  >
                    {fmtMoney.format(b.invoice)}
                  </Table.Cell>
                  <Table.Cell
                    textAlign="right"
                    whiteSpace="nowrap"
                    fontVariantNumeric="tabular-nums"
                  >
                    {fmtMoney.format(b.arca)}
                  </Table.Cell>
                  <Table.Cell
                    textAlign="right"
                    whiteSpace="nowrap"
                    fontVariantNumeric="tabular-nums"
                    fontWeight={b.matches ? "normal" : "bold"}
                    color={b.matches ? "fg" : "red.fg"}
                  >
                    {fmtMoney.format(b.diff)}
                  </Table.Cell>
                  <Table.Cell textAlign="center">
                    <Text aria-hidden="true" color={b.matches ? "green.fg" : "red.fg"}>
                      {b.matches ? "✓" : "✗"}
                    </Text>
                  </Table.Cell>
                </Table.Row>
              ))}
            </Table.Body>
          </Table.Root>
        </Table.ScrollArea>
      )}

      {item.ack && (
        <Box
          borderStyle="solid"
          borderWidth={1}
          borderColor="border.muted"
          rounded="md"
          px={3}
          py={2}
        >
          <Text fontSize="sm">
            Reconocido el {new Date(item.ack.createdAt).toLocaleDateString("es-AR")}
            {item.ack.note ? (
              <>
                {" · "}
                <Text as="span" color="fg.muted">
                  {item.ack.note}
                </Text>
              </>
            ) : null}
          </Text>
        </Box>
      )}

      <Flex gap={2} wrap="wrap" align="center">
        {item.arcaFingerprint && (item.status === "divergent" || item.status === "completable") && (
          <Button size="xs" variant="outline" disabled={busy} onClick={onNormalize}>
            Normalizar
          </Button>
        )}
        {item.status === "divergent" && (
          <>
            <Field.Root minW="220px">
              <Field.Label htmlFor={`nota-${item.invoiceId}`}>Nota</Field.Label>
              <Input
                id={`nota-${item.invoiceId}`}
                placeholder="Opcional"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </Field.Root>
            <Button size="xs" colorPalette="teal" disabled={busy} onClick={() => onAck(note.trim())}>
              Reconocer diferencia
            </Button>
          </>
        )}
        {item.ack && (
          <Button size="xs" variant="ghost" disabled={busy} onClick={onUnack}>
            Quitar reconocimiento
          </Button>
        )}
      </Flex>
    </Stack>
  );
}

export function Reconciliation() {
  const [data, setData] = useState<ArcaTaxBreakdownListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [period, setPeriod] = useState(() => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
  });
  const [expanded, setExpanded] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  // Secuencia de requests de load(): descarta respuestas que llegan fuera de orden
  const loadSeq = useRef(0);

  const load = useCallback(async (p: string) => {
    const seq = ++loadSeq.current;
    setLoading(true);
    setDown(false);
    try {
      const res = await arcaService.listTaxBreakdownReconciliation(p);
      if (seq !== loadSeq.current) return; // respuesta obsoleta: hay un load más nuevo
      setData(res);
    } catch (err) {
      if (seq !== loadSeq.current) return;
      if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      else
        toaster.create({
          title: "¡Ups!",
          description:
            err instanceof Error ? err.message : "No se pudo cargar la reconciliación.",
          type: "error",
        });
    } finally {
      if (seq === loadSeq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch por período
    void load(period);
  }, [period, load]);

  const onCompletable = useCallback(async () => {
    if (!data) return;
    const ids = data.items.filter((i) => i.status === "completable").map((i) => i.invoiceId);
    if (ids.length === 0) {
      toaster.create({ title: "No hay comprobantes por completar", type: "info" });
      return;
    }
    setBusy(true);
    try {
      // El servidor limita cada lote a 500 ids (CompleteFromArcaBodySchema): trocear.
      const CHUNK = 500;
      let applied = 0;
      let skipped = 0;
      for (let i = 0; i < ids.length; i += CHUNK) {
        const res = await arcaService.completeTaxBreakdown(ids.slice(i, i + CHUNK));
        applied += res.applied.length;
        skipped += res.skipped.length;
      }
      toaster.create({
        title: "Desglose completado",
        description: `${applied} aplicados, ${skipped} omitidos.`,
        type: "success",
      });
      await load(period);
    } catch (err) {
      toaster.create({
        title: "No se pudo completar",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    } finally {
      setBusy(false);
    }
  }, [data, load, period]);

  const withItem = useCallback(
    async (
      invoiceId: number,
      fn: () => Promise<{ item: unknown }>
    ) => {
      setBusy(true);
      try {
        await fn();
        await load(period);
      } catch (err) {
        toaster.create({
          title: "¡Ups!",
          description: err instanceof Error ? err.message : "Error al actualizar.",
          type: "error",
        });
      } finally {
        setBusy(false);
      }
    },
    [load, period]
  );

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Reconciliación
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
              <Button variant="outline" size="sm" onClick={() => void load(period)}>
                Reintentar
              </Button>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Flex>
    );
  }

  const items = data?.items ?? [];

  return (
    <Flex direction="column" gap={6}>
      <HStack gap={3} align="center" wrap="wrap">
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Reconciliación
        </Heading>
        {data && (
          <>
            <Badge colorPalette="orange" variant="subtle">
              {data.counts.completable} por completar
            </Badge>
            <Badge colorPalette="red" variant="subtle">
              {data.counts.divergent} divergente
              {data.counts.divergent === 1 ? "" : "s"}
            </Badge>
            <Badge colorPalette="gray" variant="subtle">
              {data.counts.manual} manual
              {data.counts.manual === 1 ? "" : "es"}
            </Badge>
            <Badge colorPalette="green" variant="subtle">
              {data.counts.ok} OK
            </Badge>
          </>
        )}
        <Box flex={1} />
        <Field.Root>
          <Field.Label htmlFor="recon-period">Período</Field.Label>
          <NativeSelect.Root>
            <NativeSelect.Field
              id="recon-period"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
            >
              {periodOptions().map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </NativeSelect.Field>
            <NativeSelect.Indicator />
          </NativeSelect.Root>
        </Field.Root>
        <Button size="sm" colorPalette="teal" disabled={busy} onClick={() => void onCompletable()}>
          Completar desde ARCA
        </Button>
      </HStack>
      <Text color="fg.muted" fontSize="sm">
        Desglose impositivo: comparación entre las líneas de la factura y la
        referencia de ARCA por período.
      </Text>

      <Card.Root>
        <Card.Body>
          {loading ? (
            <Flex justify="center" py={10}>
              <Spinner color="brand.fg" />
            </Flex>
          ) : items.length === 0 ? (
            <Box
              borderStyle="solid"
              borderWidth={1}
              borderColor="border"
              rounded="md"
              py={10}
              textAlign="center"
            >
              <Text color="fg.muted">Sin comprobantes en el período.</Text>
            </Box>
          ) : (
            <Table.ScrollArea rounded="md">
              <Table.Root size="sm" variant="outline" stickyHeader>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Comprobante</Table.ColumnHeader>
                    <Table.ColumnHeader>Emisor</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Total</Table.ColumnHeader>
                    <Table.ColumnHeader>Estado</Table.ColumnHeader>
                    <Table.ColumnHeader>Motivo</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right" />
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {items.map((item) => (
                    <Fragment key={item.invoiceId}>
                      <Table.Row>
                        <Table.Cell whiteSpace="nowrap" fontVariantNumeric="tabular-nums">
                          <Text fontSize="sm">
                            {item.pointOfSale}-{item.invoiceNumber}
                          </Text>
                          <Text fontSize="xs" color="fg.muted">
                            {item.issueDate}
                          </Text>
                        </Table.Cell>
                        <Table.Cell>
                          <Text fontSize="sm">{item.emitterName ?? "—"}</Text>
                          <Text fontSize="xs" color="fg.muted">
                            {item.emitterCuit}
                          </Text>
                        </Table.Cell>
                        <Table.Cell
                          textAlign="right"
                          whiteSpace="nowrap"
                          fontVariantNumeric="tabular-nums"
                        >
                          {item.total != null ? fmtMoney.format(item.total) : "—"}
                        </Table.Cell>
                        <Table.Cell whiteSpace="nowrap">
                          <HStack gap={1} wrap="wrap">
                            <Badge colorPalette={STATUS_META[item.status].palette} variant="subtle">
                              {STATUS_META[item.status].label}
                            </Badge>
                            {item.ack && (
                              <Badge
                                colorPalette={item.ackStale ? "orange" : "teal"}
                                variant="outline"
                              >
                                {item.ackStale ? "Reconocido (desactualizado)" : "Reconocido"}
                              </Badge>
                            )}
                          </HStack>
                        </Table.Cell>
                        <Table.Cell>
                          <Text fontSize="sm" color="fg.muted">
                            {REASON_LABEL[item.reason]}
                          </Text>
                        </Table.Cell>
                        <Table.Cell textAlign="right">
                          <HStack gap={1} justify="flex-end">
                            <Button
                              size="xs"
                              variant="ghost"
                              aria-label={`Ver detalle ${item.invoiceId}`}
                              onClick={() =>
                                setExpanded(expanded === item.invoiceId ? null : item.invoiceId)
                              }
                            >
                              {expanded === item.invoiceId ? "Ocultar" : "Ver detalle"}
                            </Button>
                          </HStack>
                        </Table.Cell>
                      </Table.Row>
                      {expanded === item.invoiceId && (
                        <Table.Row bg="bg.subtle">
                          <Table.Cell colSpan={6} bg="bg.subtle">
                            <ItemDetail
                              item={item}
                              busy={busy}
                              onNormalize={() =>
                                void withItem(item.invoiceId, () =>
                                  arcaService.normalizeTaxBreakdown(
                                    item.invoiceId,
                                    item.arcaFingerprint!
                                  )
                                ).then(() => {
                                  toaster.create({ title: "Normalizado", type: "success" });
                                })
                              }
                              onAck={(note) =>
                                void withItem(item.invoiceId, () =>
                                  arcaService.acknowledgeTaxBreakdown(
                                    item.invoiceId,
                                    item.arcaFingerprint!,
                                    note || null
                                  )
                                ).then(() => {
                                  toaster.create({
                                    title: "Diferencia reconocida",
                                    type: "success",
                                  });
                                })
                              }
                              onUnack={() =>
                                void withItem(item.invoiceId, () =>
                                  arcaService.removeTaxBreakdownAck(item.invoiceId)
                                ).then(() => {
                                  toaster.create({
                                    title: "Reconocimiento quitado",
                                    type: "success",
                                  });
                                })
                              }
                            />
                          </Table.Cell>
                        </Table.Row>
                      )}
                    </Fragment>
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
