"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Badge,
  Box,
  Button,
  Card,
  Container,
  Field,
  Flex,
  Grid,
  Heading,
  HStack,
  Input,
  NativeSelect,
  Skeleton,
  Stack,
  Table,
  Text,
} from "@chakra-ui/react";
import { toaster } from "@/lib/toaster";
import { arcaService } from "@/modules/arca/service";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaCategory } from "@/modules/arca/types-extension";
import type {
  ArcaCurrency,
  ArcaFileRecord,
  ArcaInvoice,
  ArcaTaxLinesResponse,
} from "@/modules/arca/types";

const ARCA_INVOICE_TYPES: Record<number, string> = {
  101: "Factura A",
  102: "Factura B",
  103: "Factura C",
  111: "Nota de Débito A",
  112: "Nota de Débito B",
  121: "Nota de Crédito A",
  122: "Nota de Crédito B",
  501: "Recibo A",
  502: "Recibo B",
  601: "Crédito Fiscal A",
  602: "Crédito Fiscal B",
  603: "Crédito Fiscal C",
  701: "Comprobante de Pago A",
  702: "Comprobante de Pago B",
  703: "Comprobante de Pago C",
};

const fmtMoney = (n: number | null | undefined) =>
  n == null ? "—" : n.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const fmtDate = (d: string | null | undefined) => {
  if (!d) return "—";
  const [y, m, day] = d.split("-");
  return y && m && day ? `${day}/${m}/${y}` : d;
};

const typeLabel = (t: number | null | undefined) =>
  t == null ? "—" : `${t} · ${ARCA_INVOICE_TYPES[t] ?? "desconocido"}`;

const IMAGE_EXT = ["jpg", "jpeg", "png", "webp"];

function fileExt(name: string): string {
  const i = name.lastIndexOf(".");
  return i >= 0 ? name.slice(i + 1).toLowerCase() : "";
}

interface FormState {
  cuit: string;
  invoiceType: string;
  pointOfSale: string;
  invoiceNumber: string;
  issueDate: string;
  total: string;
  currency: ArcaCurrency;
  categoryId: string;
}

function formFromExtraction(f: ArcaFileRecord): FormState {
  return {
    cuit: f.extractedCuit ?? "",
    invoiceType: f.extractedType != null ? String(f.extractedType) : "",
    pointOfSale: f.extractedPointOfSale != null ? String(f.extractedPointOfSale) : "",
    invoiceNumber: f.extractedInvoiceNumber != null ? String(f.extractedInvoiceNumber) : "",
    issueDate: f.extractedDate ?? "",
    total: f.extractedTotal != null ? String(f.extractedTotal) : "",
    currency: "ARS",
    categoryId: f.categoryId != null ? String(f.categoryId) : "",
  };
}

export function DocumentDetail({ fileId }: { fileId: number }) {
  const router = useRouter();
  const [file, setFile] = useState<ArcaFileRecord | null>(null);
  const [invoice, setInvoice] = useState<ArcaInvoice | null>(null);
  const [taxLines, setTaxLines] = useState<ArcaTaxLinesResponse | null>(null);
  const [categories, setCategories] = useState<ArcaCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [method, setMethod] = useState<"auto" | "ocr" | "pdf_text" | "qr">("auto");
  const [processing, setProcessing] = useState(false);
  const [qrUrl, setQrUrl] = useState("");
  const [qrBusy, setQrBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const [form, setForm] = useState<FormState | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setDown(false);
    setLoadError(null);
    try {
      const f = await arcaService.getFile(fileId);
      setFile(f);
      setForm(formFromExtraction(f));
      const [cats, inv] = await Promise.all([
        arcaService.listCategories().catch(() => ({ items: [] as ArcaCategory[] })),
        f.linkedInvoiceId ? arcaService.getInvoice(f.linkedInvoiceId).catch(() => null) : Promise.resolve(null),
      ]);
      setCategories(cats.items);
      setInvoice(inv);
      if (inv) {
        arcaService.getTaxLines(inv.id).then(setTaxLines).catch(() => setTaxLines(null));
      }
    } catch (err) {
      if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      setLoadError(err instanceof Error ? err.message : "Error al cargar el documento");
    } finally {
      setLoading(false);
    }
  }, [fileId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch inicial
    void load();
  }, [load]);

  const preview = useMemo(() => {
    if (!file) return null;
    const url = arcaService.fileUrl(file.filePath);
    const ext = fileExt(file.originalFilename);
    if (ext === "pdf") return <iframe src={url} title={file.originalFilename} style={{ width: "100%", height: "100%", border: 0 }} />;
    if (IMAGE_EXT.includes(ext)) return <img src={url} alt={file.originalFilename} style={{ width: "100%", height: "100%", objectFit: "contain" }} />;
    return (
      <Flex direction="column" align="center" justify="center" gap={3} p={8}>
        <Text fontSize="sm" color="fg.muted">
          Vista previa no soportada para .{ext || "binario"}
        </Text>
        <Button size="sm" variant="outline" asChild>
          <a href={url} target="_blank" rel="noreferrer">
            Abrir archivo
          </a>
        </Button>
      </Flex>
    );
  }, [file]);

  const onProcess = async () => {
    setProcessing(true);
    try {
      const res = await arcaService.processFiles({ fileIds: [fileId], ...(method !== "auto" ? { method } : {}) });
      const r = res.results[0];
      if (r?.success) {
        toaster.create({
          title: "Procesado",
          description: `Confianza ${r.result?.confidence ?? "?"}% (${r.result?.method ?? method})`,
          type: "success",
        });
      } else {
        toaster.create({
          title: "Requiere revisión",
          description: r?.error ?? `Confianza ${r?.result?.confidence ?? "?"}%`,
          type: "warning",
        });
      }
      await load();
    } catch (err) {
      toaster.create({ title: "¡Ups!", description: err instanceof Error ? err.message : "Error al procesar", type: "error" });
    } finally {
      setProcessing(false);
    }
  };

  const onQrPaste = async () => {
    if (!qrUrl.trim()) return;
    setQrBusy(true);
    try {
      const res = await arcaService.qrPaste(fileId, { qrUrl: qrUrl.trim() });
      if (res.success && res.extraction) {
        toaster.create({
          title: "QR leído",
          description: `Confianza ${res.extraction.confidence}%`,
          type: "success",
        });
        setQrUrl("");
        await load();
      }
    } catch (err) {
      toaster.create({ title: "QR inválido", description: err instanceof Error ? err.message : "No se pudo leer la URL", type: "error" });
    } finally {
      setQrBusy(false);
    }
  };

  const onCreateInvoice = async () => {
    if (!form) return;
    setCreating(true);
    try {
      const res = await arcaService.createInvoiceFromFile(fileId, {
        source: "extraction",
        data: {
          cuit: form.cuit,
          invoiceType: Number(form.invoiceType),
          pointOfSale: Number(form.pointOfSale),
          invoiceNumber: Number(form.invoiceNumber),
          issueDate: form.issueDate,
          total: Number(form.total),
          currency: form.currency,
          ...(form.categoryId ? { categoryId: Number(form.categoryId) } : {}),
        },
      });
      if (res.success && res.invoice) {
        toaster.create({ title: "Factura creada", description: res.invoice.fullInvoiceNumber, type: "success" });
        await load();
      }
    } catch (err) {
      const msg = err instanceof ArcaApiError && err.status === 409 ? "Ya existe una factura para este comprobante" : err instanceof Error ? err.message : "Error al crear la factura";
      toaster.create({ title: "No se pudo crear", description: msg, type: "error" });
    } finally {
      setCreating(false);
    }
  };

  const onSaveInvoice = async () => {
    if (!form || !invoice) return;
    setSaving(true);
    try {
      const updated = await arcaService.updateInvoice(invoice.id, {
        emitterCuit: form.cuit,
        invoiceType: Number(form.invoiceType) || null,
        pointOfSale: Number(form.pointOfSale),
        invoiceNumber: Number(form.invoiceNumber),
        issueDate: form.issueDate,
        total: Number(form.total),
        currency: form.currency,
        ...(form.categoryId ? { categoryId: Number(form.categoryId) } : {}),
      });
      setInvoice(updated);
      toaster.create({ title: "Factura actualizada", type: "success" });
    } catch (err) {
      toaster.create({ title: "No se pudo guardar", description: err instanceof Error ? err.message : "Error", type: "error" });
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async () => {
    setDeleting(true);
    try {
      await arcaService.deleteFile(fileId);
      toaster.create({ title: "Documento eliminado", type: "success" });
      router.push("/admin/arca/documentos");
    } catch (err) {
      toaster.create({ title: "No se pudo eliminar", description: err instanceof Error ? err.message : "Error", type: "error" });
      setDeleting(false);
    }
  };

  if (loading) {
    return (
      <Container maxW="6xl" py={6}>
        <Skeleton height="1.25rem" mb={4} />
        <Skeleton height="320px" />
      </Container>
    );
  }

  if (down) {
    return (
      <Container maxW="6xl" py={6}>
        <Card.Root>
          <Card.Body>
            <Stack gap={3} align="center" py={8}>
              <Text color="status.error">Servicio de documentos ARCA no disponible</Text>
              <Text fontSize="sm" color="fg.muted">
                Revisá NEXT_PUBLIC_ARCA_URL / NEXT_PUBLIC_ARCA_TOKEN y que el contenedor esté corriendo.
              </Text>
              <Button size="sm" variant="outline" onClick={() => void load()}>
                Reintentar
              </Button>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Container>
    );
  }

  if (!file || !form) {
    return (
      <Container maxW="6xl" py={6}>
        <Card.Root>
          <Card.Body>
            <Text color="status.error">{loadError ?? "Documento no encontrado"}</Text>
          </Card.Body>
        </Card.Root>
      </Container>
    );
  }

  const hasExtraction = Boolean(
    file.extractedCuit || file.extractedTotal != null || file.extractedInvoiceNumber != null
  );

  return (
    <Container maxW="6xl" py={6}>
      <Flex justify="space-between" align="center" mb={4} gap={3} wrap="wrap">
        <HStack gap={3}>
          <Button size="sm" variant="ghost" onClick={() => router.push("/admin/arca/documentos")}>
            ← Documentos
          </Button>
          <Heading as="h1" fontSize="xl" textWrap="balance">
            {file.originalFilename}
          </Heading>
          <Badge colorPalette={file.status === "processed" ? "green" : "orange"} variant="subtle">
            {file.status === "processed" ? "Procesado" : "Pendiente"}
          </Badge>
        </HStack>
        <Button size="sm" variant="ghost" colorPalette="red" loading={deleting} onClick={() => void onDelete()}>
          Eliminar
        </Button>
      </Flex>

      <Grid templateColumns={{ base: "1fr", lg: "minmax(0,3fr) minmax(0,2fr)" }} gap={5}>
        {/* Preview */}
        <Card.Root>
          <Card.Body p={2}>
            <Box borderRadius="sm" overflow="hidden" bg="blackAlpha.100" minH={420}>
              {preview}
            </Box>
          </Card.Body>
        </Card.Root>

        <Stack gap={5}>
          {/* Procesamiento */}
          <Card.Root>
            <Card.Body>
              <Heading size="sm" mb={3}>
                Procesamiento
              </Heading>
              <Stack gap={3}>
                <Flex gap={3} align="center" wrap="wrap">
                  <NativeSelect.Root minW="150px">
                    <NativeSelect.Field
                      aria-label="Método de extracción"
                      value={method}
                      onChange={(e) => setMethod(e.target.value as typeof method)}
                    >
                      <option value="auto">Método auto</option>
                      <option value="pdf_text">PDF (texto)</option>
                      <option value="ocr">OCR</option>
                      <option value="qr">QR</option>
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                  <Button size="sm" loading={processing} onClick={() => void onProcess()}>
                    {file.status === "processed" ? "Reprocesar" : "Procesar"}
                  </Button>
                </Flex>
                <Flex gap={2} align="center">
                  <Input
                    size="sm"
                    placeholder="URL del QR de AFIP (pegar y extraer)"
                    value={qrUrl}
                    onChange={(e) => setQrUrl(e.target.value)}
                  />
                  <Button size="sm" variant="outline" loading={qrBusy} onClick={() => void onQrPaste()}>
                    Leer QR
                  </Button>
                </Flex>
              </Stack>
            </Card.Body>
          </Card.Root>

          {/* Extracción */}
          <Card.Root>
            <Card.Body>
              <HStack mb={3}>
                <Heading size="sm">Datos extraídos</Heading>
                {file.extractionConfidence != null && (
                  <Badge
                    colorPalette={file.extractionConfidence >= 80 ? "green" : "orange"}
                    variant="subtle"
                  >
                    conf. {file.extractionConfidence}%
                  </Badge>
                )}
                {file.extractionMethod && (
                  <Badge variant="subtle" colorPalette="gray">
                    {file.extractionMethod}
                  </Badge>
                )}
              </HStack>
              {!hasExtraction ? (
                <Text fontSize="sm" color="fg.muted">
                  Sin datos extraídos todavía. Procesá el documento o leé el QR.
                </Text>
              ) : (
                <Table.Root size="sm" variant="line">
                  <Table.Body>
                    <Table.Row>
                      <Table.Cell fontWeight="medium">CUIT</Table.Cell>
                      <Table.Cell>{file.extractedCuit ?? "—"}</Table.Cell>
                    </Table.Row>
                    <Table.Row>
                      <Table.Cell fontWeight="medium">Fecha</Table.Cell>
                      <Table.Cell>{fmtDate(file.extractedDate)}</Table.Cell>
                    </Table.Row>
                    <Table.Row>
                      <Table.Cell fontWeight="medium">Tipo</Table.Cell>
                      <Table.Cell>{typeLabel(file.extractedType)}</Table.Cell>
                    </Table.Row>
                    <Table.Row>
                      <Table.Cell fontWeight="medium">Punto de venta</Table.Cell>
                      <Table.Cell>{file.extractedPointOfSale ?? "—"}</Table.Cell>
                    </Table.Row>
                    <Table.Row>
                      <Table.Cell fontWeight="medium">Número</Table.Cell>
                      <Table.Cell>{file.extractedInvoiceNumber ?? "—"}</Table.Cell>
                    </Table.Row>
                    <Table.Row>
                      <Table.Cell fontWeight="medium">Total</Table.Cell>
                      <Table.Cell textAlign="right" fontFamily="mono" fontFeatureSettings="'tnum'">
                        ${fmtMoney(file.extractedTotal)}
                      </Table.Cell>
                    </Table.Row>
                  </Table.Body>
                </Table.Root>
              )}
              {file.extractionErrors && (
                <Text mt={2} fontSize="sm" color="status.error" whiteSpace="pre-wrap">
                  {file.extractionErrors}
                </Text>
              )}
            </Card.Body>
          </Card.Root>

          {/* Factura (crear o editar) */}
          <Card.Root>
            <Card.Body>
              <HStack mb={3}>
                <Heading size="sm">{invoice ? "Factura vinculada" : "Confirmar como factura"}</Heading>
                {invoice && (
                  <Badge colorPalette="green" variant="subtle">
                    {invoice.fullInvoiceNumber}
                  </Badge>
                )}
              </HStack>
              <Grid templateColumns={{ base: "1fr", md: "1fr 1fr" }} gap={3}>
                <Field.Root>
                  <Field.Label>CUIT</Field.Label>
                  <Input
                    size="sm"
                    placeholder="30-12345678-9"
                    value={form.cuit}
                    onChange={(e) => setForm({ ...form, cuit: e.target.value })}
                  />
                </Field.Root>
                <Field.Root>
                  <Field.Label>Tipo</Field.Label>
                  <Input
                    size="sm"
                    type="number"
                    value={form.invoiceType}
                    onChange={(e) => setForm({ ...form, invoiceType: e.target.value })}
                  />
                </Field.Root>
                <Field.Root>
                  <Field.Label>Punto de venta</Field.Label>
                  <Input
                    size="sm"
                    type="number"
                    value={form.pointOfSale}
                    onChange={(e) => setForm({ ...form, pointOfSale: e.target.value })}
                  />
                </Field.Root>
                <Field.Root>
                  <Field.Label>Número</Field.Label>
                  <Input
                    size="sm"
                    type="number"
                    value={form.invoiceNumber}
                    onChange={(e) => setForm({ ...form, invoiceNumber: e.target.value })}
                  />
                </Field.Root>
                <Field.Root>
                  <Field.Label>Fecha</Field.Label>
                  <Input
                    size="sm"
                    type="date"
                    value={form.issueDate}
                    onChange={(e) => setForm({ ...form, issueDate: e.target.value })}
                  />
                </Field.Root>
                <Field.Root>
                  <Field.Label>Total</Field.Label>
                  <Input
                    size="sm"
                    type="number"
                    value={form.total}
                    onChange={(e) => setForm({ ...form, total: e.target.value })}
                  />
                </Field.Root>
                <Field.Root>
                  <Field.Label>Moneda</Field.Label>
                  <NativeSelect.Root>
                    <NativeSelect.Field
                      value={form.currency}
                      onChange={(e) => setForm({ ...form, currency: e.target.value as ArcaCurrency })}
                    >
                      <option value="ARS">ARS</option>
                      <option value="USD">USD</option>
                      <option value="EUR">EUR</option>
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                </Field.Root>
                <Field.Root>
                  <Field.Label>Categoría</Field.Label>
                  <NativeSelect.Root>
                    <NativeSelect.Field
                      value={form.categoryId}
                      onChange={(e) => setForm({ ...form, categoryId: e.target.value })}
                    >
                      <option value="">Sin categoría</option>
                      {categories.map((c) => (
                        <option key={c.id} value={String(c.id)}>
                          {c.description}
                        </option>
                      ))}
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                </Field.Root>
              </Grid>
              <Flex mt={3} justify="flex-end">
                {invoice ? (
                  <Button size="sm" loading={saving} onClick={() => void onSaveInvoice()}>
                    Guardar cambios
                  </Button>
                ) : (
                  <Button size="sm" loading={creating} onClick={() => void onCreateInvoice()}>
                    Crear factura
                  </Button>
                )}
              </Flex>
            </Card.Body>
          </Card.Root>

          {/* Tax lines */}
          {invoice && taxLines && (
            <Card.Root>
              <Card.Body>
                <HStack mb={3}>
                  <Heading size="sm">Desglose impositivo</Heading>
                  <Badge colorPalette={taxLines.complete ? "green" : "orange"} variant="subtle">
                    {taxLines.complete ? "Completo" : "Incompleto"}
                  </Badge>
                </HStack>
                {taxLines.lines.length === 0 ? (
                  <Text fontSize="sm" color="fg.muted">Sin líneas de impuestos.</Text>
                ) : (
                  <Table.Root size="sm" variant="line">
                    <Table.Body>
                      {taxLines.lines.map((l, i) => (
                        <Table.Row key={i}>
                          <Table.Cell>{l.label ?? l.concept}</Table.Cell>
                          <Table.Cell>{l.rate != null ? `${l.rate}%` : "—"}</Table.Cell>
                          <Table.Cell textAlign="right" fontFamily="mono" fontFeatureSettings="'tnum'">
                            ${fmtMoney(l.amount)}
                          </Table.Cell>
                        </Table.Row>
                      ))}
                    </Table.Body>
                  </Table.Root>
                )}
              </Card.Body>
            </Card.Root>
          )}
        </Stack>
      </Grid>
    </Container>
  );
}
