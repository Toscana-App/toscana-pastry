"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Flex,
  Grid,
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
import {
  ARCA_TAX_LINE_CONCEPTS,
  type ArcaInvoice,
  type ArcaTaxLineConcept,
  type ArcaTaxLinesResponse,
} from "@/modules/arca/types";
import type {
  ArcaConsistencyDivergence,
  ArcaConsistencyField,
  ArcaConsistencySource,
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

const FIELD_LABEL: Record<ArcaConsistencyField, string> = {
  category: "Categoría",
  total: "Total",
  date: "Fecha",
  type: "Tipo",
};

const KIND_LABEL: Record<ArcaConsistencyDivergence["kind"], string> = {
  missing: "Faltante",
  different: "Diferente",
};

const SOURCE_LABEL: Record<ArcaConsistencySource, string> = {
  expected: "esperada",
  file: "archivo",
};

function fmtValue(v: string | number | null | undefined) {
  if (v == null) return "—";
  if (typeof v === "number") return fmtMoney(v);
  return v;
}

function isRelevant(err: unknown) {
  return (
    err instanceof ArcaApiError && !err.unavailable && err.status !== 404
  );
}

export function InvoiceDetail({ invoiceId }: { invoiceId: number }) {
  const [invoice, setInvoice] = useState<ArcaInvoice | null>(null);
  const [tax, setTax] = useState<ArcaTaxLinesResponse | null>(null);
  const [divs, setDivs] = useState<ArcaConsistencyDivergence[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [concept, setConcept] = useState<ArcaTaxLineConcept>(ARCA_TAX_LINE_CONCEPTS[0]);
  const [lineAmount, setLineAmount] = useState("");
  const [saving, setSaving] = useState(false);
  const [acting, setActing] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setDown(false);
    setNotFound(false);
    const [inv, tx, cs] = await Promise.allSettled([
      arcaService.getInvoice(invoiceId),
      arcaService.getTaxLines(invoiceId),
      arcaService.getConsistency(invoiceId),
    ]);
    if (inv.status === "rejected") {
      const err = inv.reason;
      if (err instanceof ArcaApiError && err.status === 404) setNotFound(true);
      else if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      else
        toaster.create({
          title: "¡Ups!",
          description: err instanceof Error ? err.message : "No se pudo cargar la factura.",
          type: "error",
        });
    } else {
      setInvoice(inv.value);
    }
    if (tx.status === "fulfilled") setTax(tx.value);
    else if (isRelevant(tx.reason))
      toaster.create({
        title: "No se pudo cargar el desglose",
        description: tx.reason instanceof Error ? tx.reason.message : "Error.",
        type: "error",
      });
    if (cs.status === "fulfilled") setDivs(cs.value.divergences);
    else if (isRelevant(cs.reason))
      toaster.create({
        title: "No se pudo cargar la consistencia",
        description: cs.reason instanceof Error ? cs.reason.message : "Error.",
        type: "error",
      });
    setLoading(false);
  }, [invoiceId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch inicial
    void load();
  }, [load]);

  const onAddLine = useCallback(() => {
    if (!tax) return;
    const amount = Number(lineAmount);
    if (!Number.isFinite(amount) || amount <= 0) {
      toaster.create({ title: "Monto inválido", description: "Ingresá un monto mayor a cero.", type: "error" });
      return;
    }
    setTax({
      ...tax,
      lines: [...tax.lines, { concept, rate: null, amount, label: null }],
    });
    setLineAmount("");
  }, [tax, concept, lineAmount]);

  const onSaveTaxLines = useCallback(async () => {
    if (!tax) return;
    setSaving(true);
    try {
      const res = await arcaService.saveTaxLines(invoiceId, { lines: tax.lines });
      setTax(res);
      toaster.create({ title: "Desglose guardado", type: "success" });
    } catch (err) {
      toaster.create({
        title: "No se pudo guardar el desglose",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    } finally {
      setSaving(false);
    }
  }, [invoiceId, tax]);

  const runConsistencyAction = useCallback(
    async (key: string, fn: () => Promise<{ success: boolean; divergences: ArcaConsistencyDivergence[] }>, okMsg: string, errTitle: string) => {
      setActing(key);
      try {
        const res = await fn();
        setDivs(res.divergences);
        toaster.create({ title: okMsg, type: "success" });
      } catch (err) {
        toaster.create({
          title: errTitle,
          description: err instanceof Error ? err.message : "Error.",
          type: "error",
        });
      } finally {
        setActing(null);
      }
    },
    []
  );

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Factura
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

  if (notFound) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Factura
        </Heading>
        <Card.Root>
          <Card.Body>
            <Stack gap={3}>
              <Text fontWeight="bold" color="red.fg">
                La factura no fue encontrada
              </Text>
              <Text fontSize="sm" color="fg.muted">
                Puede que haya sido eliminada o que el id sea inválido.
              </Text>
              <NextLink href="/admin/arca/facturas" className="text-sm hover:underline">
                Volver a facturas
              </NextLink>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Flex>
    );
  }

  if (loading) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl">
          Factura
        </Heading>
        <Flex justify="center" py={10}>
          <Spinner color="brand.fg" />
        </Flex>
      </Flex>
    );
  }

  if (!invoice) return null;

  return (
    <Flex direction="column" gap={6}>
      <Stack gap={2}>
        <HStack gap={3} align="center" wrap="wrap">
          <Heading as="h1" fontSize="2xl" textWrap="balance">
            Factura {invoice.fullInvoiceNumber}
          </Heading>
          <Badge colorPalette="teal" variant="subtle">
            {arcaInvoiceTypeLabel(invoice.invoiceType) ?? "Tipo —"}
          </Badge>
        </HStack>
        <HStack gap={3} wrap="wrap">
          <NextLink href="/admin/arca/facturas" className="text-sm hover:underline">
            Volver a facturas
          </NextLink>
          {invoice.fileId != null && (
            <NextLink href={`/admin/arca/documentos/${invoice.fileId}`} className="text-sm hover:underline">
              Documento original
            </NextLink>
          )}
          {invoice.expectedInvoiceId != null && (
            <NextLink href={`/admin/arca/esperadas/${invoice.expectedInvoiceId}`} className="text-sm hover:underline">
              Esperada origen
            </NextLink>
          )}
        </HStack>
      </Stack>

      <Card.Root>
        <Card.Body>
          <Heading as="h2" fontSize="md" mb={4}>
            Datos
          </Heading>
          <Grid templateColumns={{ base: "1fr 1fr", md: "repeat(3, 1fr)" }} gap={4}>
            <Box>
              <Text fontSize="xs" color="fg.muted">
                Emisor (CUIT)
              </Text>
              <Text fontSize="sm" fontVariantNumeric="tabular-nums">
                {invoice.emitterCuit}
              </Text>
            </Box>
            <Box>
              <Text fontSize="xs" color="fg.muted">
                Fecha de emisión
              </Text>
              <Text fontSize="sm" fontVariantNumeric="tabular-nums">
                {fmtDate(invoice.issueDate)}
              </Text>
            </Box>
            <Box>
              <Text fontSize="xs" color="fg.muted">
                Total
              </Text>
              <Text fontSize="sm" fontVariantNumeric="tabular-nums">
                {fmtMoney(invoice.total)}
                {invoice.currency !== "ARS" && (
                  <Text as="span" fontSize="xs" color="fg.muted">
                    {" "}
                    {invoice.currency}
                  </Text>
                )}
              </Text>
            </Box>
          </Grid>
        </Card.Body>
      </Card.Root>

      <Card.Root>
        <Card.Body>
          <HStack justify="space-between" align="center" wrap="wrap" gap={3}>
            <Heading as="h2" fontSize="md">
              Desglose impositivo
            </Heading>
            <Button
              size="sm"
              loading={saving}
              onClick={() => void onSaveTaxLines()}
              disabled={!tax}
            >
              Guardar desglose
            </Button>
          </HStack>
          {tax && (
            <>
              <Table.ScrollArea rounded="md" mt={4}>
                <Table.Root size="sm" variant="outline">
                  <Table.Header>
                    <Table.Row>
                      <Table.ColumnHeader>Concepto</Table.ColumnHeader>
                      <Table.ColumnHeader>Tasa</Table.ColumnHeader>
                      <Table.ColumnHeader textAlign="right">Monto</Table.ColumnHeader>
                    </Table.Row>
                  </Table.Header>
                  <Table.Body>
                    {tax.lines.map((line, i) => (
                      <Table.Row key={`${line.concept}-${i}`}>
                        <Table.Cell>
                          <Text fontSize="sm">{line.concept}</Text>
                          {line.label && (
                            <Text fontSize="xs" color="fg.muted">
                              {line.label}
                            </Text>
                          )}
                        </Table.Cell>
                        <Table.Cell whiteSpace="nowrap" fontVariantNumeric="tabular-nums">
                          {line.rate != null ? `${line.rate}%` : "—"}
                        </Table.Cell>
                        <Table.Cell
                          textAlign="right"
                          whiteSpace="nowrap"
                          fontVariantNumeric="tabular-nums"
                        >
                          {fmtMoney(line.amount)}
                        </Table.Cell>
                      </Table.Row>
                    ))}
                    <Table.Row>
                      <Table.Cell colSpan={2}>
                        <Text fontSize="sm" fontWeight="bold">
                          Suma / diferencia vs total
                        </Text>
                      </Table.Cell>
                      <Table.Cell
                        textAlign="right"
                        whiteSpace="nowrap"
                        fontVariantNumeric="tabular-nums"
                      >
                        {fmtMoney(tax.sum)} · {fmtMoney(tax.diff)}
                      </Table.Cell>
                    </Table.Row>
                  </Table.Body>
                </Table.Root>
              </Table.ScrollArea>
              <Flex gap={3} wrap="wrap" align="end" mt={4}>
                <NativeSelect.Root minW="180px">
                  <NativeSelect.Field
                    aria-label="Concepto"
                    value={concept}
                    onChange={(e) => setConcept(e.target.value as ArcaTaxLineConcept)}
                  >
                    {ARCA_TAX_LINE_CONCEPTS.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </NativeSelect.Field>
                  <NativeSelect.Indicator />
                </NativeSelect.Root>
                <Input
                  type="number"
                  min={0}
                  step="0.01"
                  aria-label="Monto de la línea"
                  placeholder="Monto"
                  value={lineAmount}
                  onChange={(e) => setLineAmount(e.target.value)}
                  maxW="160px"
                />
                <Button size="sm" variant="outline" onClick={onAddLine}>
                  Agregar línea
                </Button>
                {tax.complete ? (
                  <Badge colorPalette="green" variant="subtle">
                    Completa
                  </Badge>
                ) : (
                  <Badge colorPalette="orange" variant="subtle">
                    Incompleta
                  </Badge>
                )}
              </Flex>
            </>
          )}
        </Card.Body>
      </Card.Root>

      <Card.Root>
        <Card.Body>
          <HStack justify="space-between" align="center" wrap="wrap" gap={3}>
            <Heading as="h2" fontSize="md">
              Consistencia
            </Heading>
            {invoice.categoryId != null && (
              <HStack gap={2}>
                <Button
                  size="xs"
                  variant="outline"
                  loading={acting === "cat-expected"}
                  onClick={() =>
                    void runConsistencyAction(
                      "cat-expected",
                      () => arcaService.copyConsistencyCategory(invoiceId, "expected"),
                      "Categoría copiada a la esperada",
                      "No se pudo copiar la categoría"
                    )
                  }
                >
                  Copiar categoría a esperada
                </Button>
                <Button
                  size="xs"
                  variant="outline"
                  loading={acting === "cat-file"}
                  onClick={() =>
                    void runConsistencyAction(
                      "cat-file",
                      () => arcaService.copyConsistencyCategory(invoiceId, "file"),
                      "Categoría copiada al archivo",
                      "No se pudo copiar la categoría"
                    )
                  }
                >
                  Copiar categoría a archivo
                </Button>
              </HStack>
            )}
          </HStack>
          {divs == null ? (
            <Flex justify="center" py={6}>
              <Spinner color="brand.fg" />
            </Flex>
          ) : divs.length === 0 ? (
            <Text fontSize="sm" color="fg.muted" mt={4}>
              Sin divergencias entre la factura y sus referencias.
            </Text>
          ) : (
            <Stack gap={3} mt={4}>
              {divs.map((d) => {
                const key = `${d.field}-${d.source}`;
                return (
                  <Box
                    key={key}
                    borderStyle="solid"
                    borderWidth={1}
                    borderColor="border"
                    rounded="md"
                  >
                    <Card.Body>
                      <Flex gap={3} align="center" wrap="wrap" justify="space-between">
                        <HStack gap={2}>
                          <Text fontSize="sm" fontWeight="bold">
                            {FIELD_LABEL[d.field]}
                          </Text>
                          <Badge
                            colorPalette={d.kind === "missing" ? "orange" : "red"}
                            variant="subtle"
                          >
                            {KIND_LABEL[d.kind]}
                          </Badge>
                          {d.acked && (
                            <Badge colorPalette="green" variant="subtle">
                              Aceptada
                            </Badge>
                          )}
                        </HStack>
                        {d.acked ? (
                          <Button
                            size="xs"
                            variant="outline"
                            colorPalette="red"
                            loading={acting === key}
                            onClick={() =>
                              void runConsistencyAction(
                                key,
                                () =>
                                  arcaService.removeConsistencyAck(invoiceId, {
                                    field: d.field,
                                    source: d.source,
                                  }),
                                "Reconocimiento quitado",
                                "No se pudo quitar el reconocimiento"
                              )
                            }
                          >
                            Quitar reconocimiento
                          </Button>
                        ) : (
                          <Button
                            size="xs"
                            variant="outline"
                            loading={acting === key}
                            disabled={d.kind === "missing"}
                            onClick={() =>
                              void runConsistencyAction(
                                key,
                                () =>
                                  arcaService.acknowledgeConsistency(invoiceId, {
                                    field: d.field,
                                    source: d.source,
                                  }),
                                "Diferencia reconocida",
                                "No se pudo reconocer la diferencia"
                              )
                            }
                          >
                            Reconocer
                          </Button>
                        )}
                        {d.kind === "missing" ? (
                          <Text fontSize="xs" color="fg.muted">
                            Un dato faltante no se puede reconocer; completalo.
                          </Text>
                        ) : null}
                      </Flex>
                      <HStack gap={3} mt={2} wrap="wrap" fontSize="sm">
                        <Text>
                          Factura: <Text as="span" fontVariantNumeric="tabular-nums">{fmtValue(d.invoiceValue)}</Text>
                        </Text>
                        <Text>
                          {SOURCE_LABEL[d.source]}: <Text as="span" fontVariantNumeric="tabular-nums">{fmtValue(d.sourceValue)}</Text>
                        </Text>
                        {d.note && (
                          <Text fontSize="xs" color="fg.muted">
                            Nota: {d.note}
                          </Text>
                        )}
                      </HStack>
                    </Card.Body>
                  </Box>
                );
              })}
            </Stack>
          )}
        </Card.Body>
      </Card.Root>
    </Flex>
  );
}
