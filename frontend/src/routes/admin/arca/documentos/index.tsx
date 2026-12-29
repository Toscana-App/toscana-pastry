
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Flex,
  Heading,
  Spinner,
  Stack,
  Table,
  Text,
} from "@chakra-ui/react";
import { Link as NextLink } from "@/router/navigation";
import { toaster } from "@/lib/toaster";
import { arcaService } from "@/modules/arca/service";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaFileListResponse, ArcaFileStatus } from "@/modules/arca/types";

const fmtDate = new Intl.DateTimeFormat("es-AR", {
  dateStyle: "medium",
  timeStyle: "short",
});
const fmtMoney = new Intl.NumberFormat("es-AR", {
  style: "currency",
  currency: "ARS",
});

const ACCEPTED =
  ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.webp,.heic,.heif";
const MAX_BYTES = 10 * 1024 * 1024;

function formatBytes(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function FileStatusBadge({ file }: { file: ArcaFileStatus }) {
  if (!file.exists) {
    return (
      <Badge colorPalette="red" variant="subtle">
        Faltante
      </Badge>
    );
  }
  if (file.error) {
    return (
      <Badge colorPalette="red" variant="subtle">
        Error
      </Badge>
    );
  }
  if (file.processed) {
    return (
      <Badge colorPalette="green" variant="subtle">
        Procesado
      </Badge>
    );
  }
  return (
    <Badge colorPalette="orange" variant="subtle">
      Pendiente
    </Badge>
  );
}

function ArcaDocumentsPage() {
  const [data, setData] = useState<ArcaFileListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await arcaService.listFiles();
      setData(res);
      setDown(false);
    } catch (err) {
      if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      else
        toaster.create({
          title: "¡Ups!",
          description:
            err instanceof Error ? err.message : "No se pudieron cargar los documentos.",
          type: "error",
        });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch inicial
    void load();
  }, [load]);

  const handleFiles = useCallback(
    async (list: FileList | File[]) => {
      const files = Array.from(list);
      if (files.length === 0) return;

      const rejected = files.filter((f) => f.size > MAX_BYTES);
      const accepted = files.filter((f) => f.size <= MAX_BYTES);
      if (rejected.length > 0) {
        toaster.create({
          title: "Archivos demasiado grandes",
          description: `${rejected.map((f) => f.name).join(", ")} — máximo 10 MB por archivo.`,
          type: "error",
        });
      }
      if (accepted.length === 0) return;

      setUploading(true);
      try {
        const upload = await arcaService.uploadFiles(accepted);
        toaster.create({
          title: "Archivos cargados",
          description: `${upload.uploadedFiles.length} archivo(s) listos para procesar.`,
          type: "success",
        });

        const ids = upload.uploadedFiles.map((f) => f.id);
        if (ids.length > 0) {
          const proc = await arcaService.processFiles({ fileIds: ids });
          const ok = proc.results.filter((r) => r.success).length;
          const fail = proc.results.length - ok;
          toaster.create({
            title:
              fail === 0
                ? "Procesamiento completado"
                : "Procesamiento con errores",
            description: `${ok} exitoso(s), ${fail} fallido(s).`,
            type: fail === 0 ? "success" : "error",
          });
        }

        if (upload.errors.length > 0) {
          toaster.create({
            title: "Errores de carga",
            description: upload.errors
              .map((e) => `${e.filename}: ${e.error}`)
              .join(" · "),
            type: "error",
          });
        }
        await load();
      } catch (err) {
        toaster.create({
          title: "¡Ups!",
          description:
            err instanceof Error ? err.message : "Error al cargar los archivos.",
          type: "error",
        });
      } finally {
        setUploading(false);
      }
    },
    [load]
  );

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Documentos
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

  const files = data?.files ?? [];
  const stats = data?.stats;

  return (
    <Flex direction="column" gap={6}>
      <Stack gap={2}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Documentos
        </Heading>
        <Text color="fg.muted" fontSize="sm">
          Cargá facturas en PDF o imagen (JPG, PNG, TIFF, WEBP, HEIC) para
          extraer los datos con OCR y código QR de ARCA.
        </Text>
      </Stack>

      <Box
        borderStyle="dashed"
        borderWidth={1}
        borderColor={dragOver ? "brand.fg" : "border"}
        bg={dragOver ? "brand.subtle" : "bg.panel"}
        rounded="md"
        px={6}
        py={10}
        textAlign="center"
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          void handleFiles(e.dataTransfer.files);
        }}
      >
        <Stack gap={3} align="center">
          {uploading ? (
            <>
              <Spinner color="brand.fg" />
              <Text color="fg.muted">Cargando y procesando…</Text>
            </>
          ) : (
            <>
              <Text fontWeight="bold">
                Arrastrá los documentos acá o seleccionalos
              </Text>
              <Text fontSize="sm" color="fg.muted">
                PDF, JPG, PNG, TIFF, WEBP, HEIC — máximo 10 MB por archivo
              </Text>
              <Button
                colorPalette="brand"
                size="sm"
                onClick={() => inputRef.current?.click()}
              >
                Seleccionar archivos
              </Button>
              <Text fontSize="xs" color="fg.subtle">
                Al cargar se ejecuta el procesado OCR automáticamente.
              </Text>
            </>
          )}
          <input
            ref={inputRef}
            type="file"
            multiple
            accept={ACCEPTED}
            hidden
            onChange={(e) => {
              if (e.target.files) void handleFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </Stack>
      </Box>

      {stats && (
        <Text fontSize="sm" color="fg.muted" fontVariantNumeric="tabular-nums">
          {stats.total} total · {stats.processed} procesados ·{" "}
          {stats.pending} pendientes · {stats.missing} faltantes
        </Text>
      )}

      <Card.Root>
        <Card.Body>
          {loading ? (
            <Flex justify="center" py={10}>
              <Spinner color="brand.fg" />
            </Flex>
          ) : files.length === 0 ? (
            <Box
              borderStyle="solid"
              borderWidth={1}
              borderColor="border"
              rounded="md"
              py={10}
              textAlign="center"
            >
              <Text color="fg.muted">
                Todavía no hay documentos cargados.
              </Text>
            </Box>
          ) : (
            <Table.ScrollArea rounded="md">
              <Table.Root size="sm" variant="outline" stickyHeader>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Archivo</Table.ColumnHeader>
                    <Table.ColumnHeader>Tamaño</Table.ColumnHeader>
                    <Table.ColumnHeader>Cargado</Table.ColumnHeader>
                    <Table.ColumnHeader>Estado</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      Factura
                    </Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      Acciones
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {files.map((file) => (
                    <Table.Row key={file.fileName}>
                      <Table.Cell overflowWrap="anywhere">
                        <Flex direction="column" gap={1} minW={0}>
                          {file.id != null ? (
                            <NextLink
                              href={`/admin/arca/documentos/${file.id}`}
                              className="text-sm font-bold hover:underline"
                              style={{ overflowWrap: "anywhere" }}
                            >
                              {file.fileName}
                            </NextLink>
                          ) : (
                            <Text fontWeight="bold" fontSize="sm">
                              {file.fileName}
                            </Text>
                          )}
                          {file.error && (
                            <Text fontSize="xs" color="red.fg" lineClamp={1}>
                              {file.error}
                            </Text>
                          )}
                        </Flex>
                      </Table.Cell>
                      <Table.Cell
                        whiteSpace="nowrap"
                        fontVariantNumeric="tabular-nums"
                      >
                        {formatBytes(file.fileSize)}
                      </Table.Cell>
                      <Table.Cell
                        whiteSpace="nowrap"
                        fontVariantNumeric="tabular-nums"
                      >
                        {file.uploadedAt
                          ? fmtDate.format(new Date(file.uploadedAt))
                          : "—"}
                      </Table.Cell>
                      <Table.Cell>
                        <FileStatusBadge file={file} />
                      </Table.Cell>
                      <Table.Cell textAlign="right">
                        {file.invoice ? (
                          <Flex direction="column" gap={1} align="end">
                            <Text fontSize="sm">
                              {file.invoice.fullInvoiceNumber ?? "—"}
                            </Text>
                            <Text
                              fontSize="sm"
                              color="fg.muted"
                              fontVariantNumeric="tabular-nums"
                            >
                              {file.invoice.total != null
                                ? fmtMoney.format(file.invoice.total)
                                : "—"}
                            </Text>
                          </Flex>
                        ) : (
                          <Text fontSize="sm" color="fg.subtle">
                            —
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell textAlign="right">
                        {file.exists && (
                          <Button
                            size="xs"
                            variant="ghost"
                            asChild
                            aria-label={`Ver ${file.fileName}`}
                          >
                            <a
                              href={arcaService.fileUrl(file.fileName)}
                              target="_blank"
                              rel="noreferrer"
                            >
                              Ver
                            </a>
                          </Button>
                        )}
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


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/documentos")({
  errorComponent: RouteErrorFallback,
  component: ArcaDocumentsPage,
});
