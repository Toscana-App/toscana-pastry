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
  Skeleton,
  Spinner,
  Stack,
  Table,
  Text,
  Textarea,
} from "@chakra-ui/react";
import { useRouter } from "@/router/navigation";
import { toaster } from "@/lib/toaster";
import { arcaService } from "@/modules/arca/service";
import { ArcaApiError } from "@/modules/arca/errors";
import { arcaInvoiceTypeLabel } from "@/modules/arca/invoice-types";
import type { ArcaExpectedPatchInput } from "@/modules/arca/schema-extension";
import type {
  ArcaBalanceGroup,
  ArcaBreakdownResponse,
  ArcaCategory,
  ArcaExpectedInvoice,
  ArcaExpectedSearchCandidate,
  ArcaExpectedStatus,
} from "@/modules/arca/types-extension";
import type { ArcaFileStatus } from "@/modules/arca/types";

const fmtMoney = (n: number | null | undefined) =>
  n == null
    ? "—"
    : n.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const fmtDate = (d: string | null | undefined) => {
  if (!d) return "—";
  const [y, m, day] = d.split("-");
  return y && m && day ? `${day}/${m}/${y}` : d;
};

const fullNumber = (inv: { pointOfSale: number; invoiceNumber: number }) =>
  `${inv.pointOfSale}-${String(inv.invoiceNumber).padStart(8, "0")}`;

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

function FixedRow({ label, value }: { label: string; value: string }) {
  return (
    <Flex justify="space-between" gap={3} py={1.5} borderBottomWidth={1} borderColor="border">
      <Text fontSize="sm" color="fg.muted">
        {label}
      </Text>
      <Text fontSize="sm" fontWeight="semibold" textAlign="right">
        {value}
      </Text>
    </Flex>
  );
}

export function ExpectedDetail({ expectedId }: { expectedId: number }) {
  const router = useRouter();

  const [invoice, setInvoice] = useState<ArcaExpectedInvoice | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [notFound, setNotFound] = useState(false);

  const [files, setFiles] = useState<ArcaFileStatus[]>([]);
  const [categories, setCategories] = useState<ArcaCategory[]>([]);
  const [matchFileId, setMatchFileId] = useState("");
  const [matching, setMatching] = useState(false);

  const [emitterName, setEmitterName] = useState("");
  const [totalStr, setTotalStr] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);

  const [group, setGroup] = useState<ArcaBalanceGroup | null>(null);
  const [memberQuery, setMemberQuery] = useState("");
  const [candidates, setCandidates] = useState<ArcaExpectedSearchCandidate[]>([]);
  const [searching, setSearching] = useState(false);
  const [newPrincipal, setNewPrincipal] = useState("");

  const [breakdown, setBreakdown] = useState<ArcaBreakdownResponse | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setDown(false);
    setNotFound(false);
    try {
      const inv = await arcaService.getExpectedInvoice(expectedId);
      setInvoice(inv);
      setEmitterName(inv.emitterName ?? "");
      setTotalStr(inv.total != null ? String(inv.total) : "");
      setCategoryId(inv.categoryId != null ? String(inv.categoryId) : "");
      setNotes(inv.notes ?? "");
      const [g, b, c, f] = await Promise.all([
        arcaService.getBalanceGroup(expectedId),
        arcaService.getArcaBreakdown(expectedId),
        arcaService.listCategories().catch(() => ({ items: [] as ArcaCategory[] })),
        arcaService.listFiles().catch(() => ({ success: true, files: [] as ArcaFileStatus[] })),
      ]);
      setGroup(g);
      setBreakdown(b);
      setCategories(c.items);
      setFiles(f.files.filter((x) => x.exists && x.processed));
    } catch (err) {
      if (err instanceof ArcaApiError) {
        if (err.unavailable) setDown(true);
        else if (err.status === 404) setNotFound(true);
        else
          toaster.create({
            title: "Error",
            description: err.message,
            type: "error",
          });
      } else {
        toaster.create({
          title: "Error",
          description: err instanceof Error ? err.message : "No se pudo cargar la esperada.",
          type: "error",
        });
      }
    } finally {
      setLoading(false);
    }
  }, [expectedId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- fetch inicial
    void load();
  }, [load]);

  const saveChanges = useCallback(async () => {
    if (!invoice) return;
    const input: ArcaExpectedPatchInput = {};
    if (emitterName !== (invoice.emitterName ?? "")) input.emitterName = emitterName;
    const total = totalStr === "" ? null : Number(totalStr.replace(",", "."));
    if (total !== invoice.total && (total == null || !Number.isNaN(total)))
      input.total = total;
    const catId = categoryId === "" ? null : Number(categoryId);
    if (catId !== invoice.categoryId) input.categoryId = catId;
    if (notes !== (invoice.notes ?? "")) input.notes = notes;
    if (Object.keys(input).length === 0) {
      toaster.create({ title: "Sin cambios", type: "info" });
      return;
    }
    setSaving(true);
    try {
      const updated = await arcaService.updateExpectedInvoice(expectedId, input);
      setInvoice(updated);
      toaster.create({ title: "Esperada actualizada", type: "success" });
    } catch (err) {
      toaster.create({
        title: "No se pudieron guardar los cambios",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    } finally {
      setSaving(false);
    }
  }, [invoice, expectedId, emitterName, totalStr, categoryId, notes]);

  const confirmMatch = useCallback(async () => {
    if (!matchFileId) {
      toaster.create({ title: "Elegí un documento procesado", type: "warning" });
      return;
    }
    setMatching(true);
    try {
      const res = await arcaService.matchFromExpected(expectedId, {
        fileId: Number(matchFileId),
        ...(categoryId !== "" ? { categoryId: Number(categoryId) } : {}),
      });
      toaster.create({
        title: "Match confirmado",
        description: `Comprobante ${res.invoice.fullInvoiceNumber} creado.`,
        type: "success",
      });
      await load();
    } catch (err) {
      toaster.create({
        title: "No se pudo confirmar el match",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    } finally {
      setMatching(false);
    }
  }, [expectedId, matchFileId, categoryId, load]);

  const searchMembers = useCallback(async () => {
    if (!memberQuery.trim()) {
      setCandidates([]);
      return;
    }
    setSearching(true);
    try {
      const q = memberQuery.trim();
      const res = await arcaService.searchExpectedInvoices(
        /^\d{4,13}$/.test(q.replace(/-/g, ""))
          ? { cuit: q, limit: 10 }
          : { invoiceNumber: Number(q) || 1, limit: 10 }
      );
      setCandidates(res.candidates.filter((c) => c.id !== expectedId));
    } catch (err) {
      toaster.create({
        title: "Sin resultados",
        description: err instanceof Error ? err.message : "Error en la búsqueda.",
        type: "error",
      });
      setCandidates([]);
    } finally {
      setSearching(false);
    }
  }, [memberQuery, expectedId]);

  const addMember = useCallback(
    async (memberId: number) => {
      try {
        const res = await arcaService.addBalanceMember(expectedId, memberId);
        setGroup(res.group);
        setCandidates([]);
        setMemberQuery("");
        toaster.create({ title: "Miembro agregado", type: "success" });
        if (res.warnings?.length) {
          toaster.create({
            title: "Advertencias",
            description: res.warnings.join(" · "),
            type: "warning",
          });
        }
      } catch (err) {
        toaster.create({
          title: "No se pudo agregar al grupo",
          description: err instanceof Error ? err.message : "Error.",
          type: "error",
        });
      }
    },
    [expectedId]
  );

  const changePrincipal = useCallback(async () => {
    if (!newPrincipal) return;
    try {
      const res = await arcaService.setBalancePrincipal(expectedId, Number(newPrincipal));
      setGroup(res.group);
      setNewPrincipal("");
      toaster.create({ title: "Principal actualizado", type: "success" });
    } catch (err) {
      toaster.create({
        title: "No se pudo cambiar el principal",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    }
  }, [expectedId, newPrincipal]);

  const removeMember = useCallback(
    async (memberId: number) => {
      try {
        const res = await arcaService.removeBalanceMember(expectedId, memberId);
        setGroup(null);
        setBreakdown(null);
        await load();
        toaster.create({ title: "Miembro quitado", description: res.message, type: "success" });
      } catch (err) {
        toaster.create({
          title: "No se pudo quitar el miembro",
          description: err instanceof Error ? err.message : "Error.",
          type: "error",
        });
      }
    },
    [expectedId, load]
  );

  const dissolve = useCallback(async () => {
    try {
      const res = await arcaService.dissolveBalanceGroup(expectedId);
      setGroup(null);
      setBreakdown(null);
      await load();
      toaster.create({ title: "Grupo disuelto", description: res.message, type: "success" });
    } catch (err) {
      toaster.create({
        title: "No se pudo disolver el grupo",
        description: err instanceof Error ? err.message : "Error.",
        type: "error",
      });
    }
  }, [expectedId, load]);

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Comprobante esperado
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

  if (loading) {
    return (
      <Flex direction="column" gap={6}>
        <Skeleton h="32px" w="280px" />
        <Card.Root>
          <Card.Body>
            <Flex justify="center" py={10}>
              <Spinner color="brand.fg" />
            </Flex>
          </Card.Body>
        </Card.Root>
      </Flex>
    );
  }

  if (notFound || !invoice) {
    return (
      <Flex direction="column" gap={6}>
        <Button
          variant="ghost"
          size="sm"
          alignSelf="flex-start"
          onClick={() => router.push("/admin/arca/esperadas")}
        >
          ← Volver a esperadas
        </Button>
        <Card.Root>
          <Card.Body>
            <Stack gap={2}>
              <Text fontWeight="bold" color="red.fg">
                La esperada no fue encontrada
              </Text>
              <Text fontSize="sm" color="fg.muted">
                Puede que haya sido eliminada o que el id sea incorrecto.
              </Text>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Flex>
    );
  }

  return (
    <Flex direction="column" gap={6}>
      <HStack gap={3} align="center" wrap="wrap">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => router.push("/admin/arca/esperadas")}
        >
          ← Volver
        </Button>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          {arcaInvoiceTypeLabel(invoice.invoiceType)} — {fullNumber(invoice)}
        </Heading>
        <Badge colorPalette={STATUS_COLOR[invoice.status ?? "pending"]} variant="subtle">
          {STATUS_LABEL[invoice.status ?? "pending"]}
        </Badge>
        {invoice.batchId != null && (
          <Text fontSize="sm" color="fg.muted">
            Importada en el lote N°{invoice.batchId}
          </Text>
        )}
      </HStack>

      <Grid templateColumns={{ base: "1fr", xl: "1fr 1fr" }} gap={6}>
        <Card.Root>
          <Card.Body>
            <Stack gap={4}>
              <Heading size="sm">Datos</Heading>
              <FixedRow label="CUIT" value={invoice.cuit} />
              <FixedRow label="Tipo" value={arcaInvoiceTypeLabel(invoice.invoiceType)} />
              <FixedRow label="Punto de venta" value={String(invoice.pointOfSale)} />
              <FixedRow label="Número" value={String(invoice.invoiceNumber)} />
              <FixedRow label="Fecha de emisión" value={fmtDate(invoice.issueDate)} />

              <Stack gap={3} mt={2}>
                <Input
                  aria-label="Nombre del emisor"
                  placeholder="Nombre del emisor"
                  value={emitterName}
                  onChange={(e) => setEmitterName(e.target.value)}
                />
                <Input
                  aria-label="Total"
                  type="number"
                  placeholder="Total"
                  value={totalStr}
                  onChange={(e) => setTotalStr(e.target.value)}
                  fontVariantNumeric="tabular-nums"
                />
                <NativeSelect.Root>
                  <NativeSelect.Field
                    aria-label="Categoría"
                    value={categoryId}
                    onChange={(e) => setCategoryId(e.target.value)}
                  >
                    <option value="">Sin categoría</option>
                    {categories.map((c) => (
                      <option key={c.id} value={String(c.id)}>
                        {c.description || c.key}
                      </option>
                    ))}
                  </NativeSelect.Field>
                  <NativeSelect.Indicator />
                </NativeSelect.Root>
                <Textarea
                  aria-label="Notas"
                  placeholder="Notas (opcional)"
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
                <HStack>
                  <Button
                    colorPalette="brand"
                    size="sm"
                    loading={saving}
                    onClick={() => void saveChanges()}
                  >
                    Guardar cambios
                  </Button>
                </HStack>
              </Stack>
            </Stack>
          </Card.Body>
        </Card.Root>

        <Card.Root>
          <Card.Body>
            <Stack gap={4}>
              <Heading size="sm">Match</Heading>
              <Text fontSize="sm" color="fg.muted">
                Vinculá esta esperada con un PDF procesado para generar el comprobante.
              </Text>
              <NativeSelect.Root>
                <NativeSelect.Field
                  aria-label="Documento procesado"
                  value={matchFileId}
                  onChange={(e) => setMatchFileId(e.target.value)}
                >
                  <option value="">Elegí un documento…</option>
                  {files.map((f) => (
                    <option key={f.id ?? f.fileName} value={String(f.id ?? "")}>
                      {f.fileName}
                    </option>
                  ))}
                </NativeSelect.Field>
                <NativeSelect.Indicator />
              </NativeSelect.Root>
              <Button
                colorPalette="brand"
                size="sm"
                loading={matching}
                onClick={() => void confirmMatch()}
              >
                Confirmar match
              </Button>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Grid>

      <Card.Root>
        <Card.Body>
          <Stack gap={4}>
            <HStack justify="space-between" align="center" wrap="wrap">
              <Heading size="sm">Grupo de balance</Heading>
              {group && (
                <HStack gap={2}>
                  <Badge
                    colorPalette={group.isBalanced ? "green" : "orange"}
                    variant="subtle"
                  >
                    {group.isBalanced ? "Balanceado" : "Desequilibrado"}
                  </Badge>
                  <Text fontSize="sm" fontVariantNumeric="tabular-nums">
                    Total: {fmtMoney(group.total)}
                  </Text>
                </HStack>
              )}
            </HStack>

            {group ? (
              <>
                <Table.ScrollArea rounded="md">
                  <Table.Root size="sm" variant="outline">
                    <Table.Header>
                      <Table.Row>
                        <Table.ColumnHeader>Emisor</Table.ColumnHeader>
                        <Table.ColumnHeader>N°</Table.ColumnHeader>
                        <Table.ColumnHeader textAlign="right">
                          Total
                        </Table.ColumnHeader>
                        <Table.ColumnHeader>Principal</Table.ColumnHeader>
                        <Table.ColumnHeader textAlign="right" />
                      </Table.Row>
                    </Table.Header>
                    <Table.Body>
                      {group.members.map((m) => (
                        <Table.Row key={m.id}>
                          <Table.Cell minW={0}>
                            <Stack gap={0}>
                              <Text fontSize="sm" fontWeight="semibold">
                                {m.emitterName ?? "—"}
                              </Text>
                              <Text fontSize="xs" color="fg.muted">
                                {m.cuit}
                              </Text>
                            </Stack>
                          </Table.Cell>
                          <Table.Cell fontVariantNumeric="tabular-nums">
                            {fullNumber(m)}
                          </Table.Cell>
                          <Table.Cell
                            textAlign="right"
                            fontVariantNumeric="tabular-nums"
                          >
                            {fmtMoney(m.total)}
                          </Table.Cell>
                          <Table.Cell>
                            {m.isPrincipal && (
                              <Badge colorPalette="teal" variant="subtle">
                                Principal
                              </Badge>
                            )}
                          </Table.Cell>
                          <Table.Cell textAlign="right">
                            <Button
                              size="xs"
                              variant="ghost"
                              colorPalette="red"
                              aria-label={`Quitar miembro ${m.id}`}
                              onClick={() => void removeMember(m.id)}
                            >
                              Quitar
                            </Button>
                          </Table.Cell>
                        </Table.Row>
                      ))}
                    </Table.Body>
                  </Table.Root>
                </Table.ScrollArea>

                <Flex gap={3} wrap="wrap" align="center">
                  <NativeSelect.Root minW="200px">
                    <NativeSelect.Field
                      aria-label="Nuevo principal"
                      value={newPrincipal}
                      onChange={(e) => setNewPrincipal(e.target.value)}
                    >
                      <option value="">Nuevo principal…</option>
                      {group.members
                        .filter((m) => !m.isPrincipal)
                        .map((m) => (
                          <option key={m.id} value={String(m.id)}>
                            {fullNumber(m)} — {m.emitterName ?? m.cuit}
                          </option>
                        ))}
                    </NativeSelect.Field>
                    <NativeSelect.Indicator />
                  </NativeSelect.Root>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!newPrincipal}
                    onClick={() => void changePrincipal()}
                  >
                    Cambiar principal
                  </Button>
                  <Box flex="1" />
                  <Button
                    variant="ghost"
                    size="sm"
                    colorPalette="red"
                    onClick={() => void dissolve()}
                  >
                    Disolver grupo
                  </Button>
                </Flex>
              </>
            ) : (
              <Stack gap={3}>
                <Text fontSize="sm" color="fg.muted">
                  Sin grupo de balance. Buscá otra esperada para balancear contra esta.
                </Text>
                <Flex gap={2}>
                  <Input
                    type="search"
                    aria-label="Buscar miembro (CUIT o número)"
                    placeholder="CUIT o N° de la otra esperada…"
                    value={memberQuery}
                    onChange={(e) => setMemberQuery(e.target.value)}
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    loading={searching}
                    onClick={() => void searchMembers()}
                  >
                    Buscar
                  </Button>
                </Flex>
                {candidates.length > 0 && (
                  <Stack gap={2}>
                    {candidates.map((c) => (
                      <Flex
                        key={c.id}
                        justify="space-between"
                        align="center"
                        gap={2}
                        p={2}
                        borderStyle="solid"
                        borderWidth={1}
                        borderColor="border"
                        rounded="md"
                      >
                        <Box>
                          <Text fontSize="sm" fontWeight="semibold">
                            {c.emitterName ?? "—"}
                          </Text>
                          <Text fontSize="xs" color="fg.muted" fontVariantNumeric="tabular-nums">
                            {c.cuit} · {fullNumber(c)} · {fmtMoney(c.total)}
                          </Text>
                        </Box>
                        <Button
                          size="xs"
                          variant="outline"
                          onClick={() => void addMember(c.id)}
                        >
                          Agregar
                        </Button>
                      </Flex>
                    ))}
                  </Stack>
                )}
              </Stack>
            )}
          </Stack>
        </Card.Body>
      </Card.Root>

      {breakdown && (breakdown.fixed.length > 0 || breakdown.others.length > 0) && (
        <Card.Root>
          <Card.Body>
            <Stack gap={4}>
              <HStack gap={3} align="center">
                <Heading size="sm">Desglose ARCA</Heading>
                <Text fontSize="sm" color="fg.muted" fontVariantNumeric="tabular-nums">
                  Total: {fmtMoney(breakdown.total)} {breakdown.currency}
                </Text>
              </HStack>
              <Table.Root size="sm" variant="outline">
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>Concepto</Table.ColumnHeader>
                    <Table.ColumnHeader>Tasa</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">
                      Importe
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {[...breakdown.fixed, ...breakdown.others].map((line, i) => (
                    <Table.Row key={i}>
                      <Table.Cell fontWeight="semibold">{line.concept}</Table.Cell>
                      <Table.Cell>
                        {line.rate != null ? `${line.rate}%` : "—"}
                      </Table.Cell>
                      <Table.Cell
                        textAlign="right"
                        fontVariantNumeric="tabular-nums"
                      >
                        {fmtMoney(line.amount)}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  {breakdown.arcaOtherTaxes !== 0 && (
                    <Table.Row>
                      <Table.Cell fontWeight="semibold">Otros impuestos ARCA</Table.Cell>
                      <Table.Cell>—</Table.Cell>
                      <Table.Cell
                        textAlign="right"
                        fontVariantNumeric="tabular-nums"
                      >
                        {fmtMoney(breakdown.arcaOtherTaxes)}
                      </Table.Cell>
                    </Table.Row>
                  )}
                </Table.Body>
              </Table.Root>
            </Stack>
          </Card.Body>
        </Card.Root>
      )}
    </Flex>
  );
}
