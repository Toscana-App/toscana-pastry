"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Checkbox,
  Field,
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
import { toaster } from "@/lib/toaster";
import { arcaService } from "@/modules/arca/service";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaEmitter, ArcaEmitterListResponse } from "@/modules/arca/types-extension";
import type { ArcaCategoryListResponse } from "@/modules/arca/types-extension";

const fmtInt = new Intl.NumberFormat("es-AR");

const PERSON_TYPES = [
  { value: "", label: "—" },
  { value: "FISICA", label: "Persona física" },
  { value: "JURIDICA", label: "Persona jurídica" },
] as const;

type FormState =
  | { mode: "closed" }
  | { mode: "create" }
  | { mode: "edit"; emitter: ArcaEmitter };

function EmitterForm({
  mode,
  emitter,
  onCancel,
  onSubmit,
}: {
  mode: "create" | "edit";
  emitter?: ArcaEmitter;
  onCancel: () => void;
  onSubmit: (fields: {
    cuit: string;
    nombre: string;
    razonSocial: string;
    aliases: string;
    tipoPersona: string;
    active: boolean;
  }) => void;
}) {
  const [cuit, setCuit] = useState("");
  const [nombre, setNombre] = useState(emitter?.name ?? "");
  const [razonSocial, setRazonSocial] = useState(emitter?.legalName ?? "");
  const [aliases, setAliases] = useState(emitter?.aliases.join(", ") ?? "");
  const [tipoPersona, setTipoPersona] = useState(emitter?.personType ?? "");
  const [active, setActive] = useState(emitter?.active ?? true);

  return (
    <Card.Root>
      <Card.Body>
        <Stack gap={4}>
          <Text fontWeight="bold">{mode === "create" ? "Nuevo emisor" : "Editar emisor"}</Text>
          <Grid templateColumns={{ base: "1fr", md: "repeat(2, 1fr)" }} gap={3}>
            {mode === "create" && (
              <Field.Root>
                <Field.Label htmlFor="em-cuit">CUIT</Field.Label>
                <Input
                  id="em-cuit"
                  placeholder="30-12345678-9"
                  value={cuit}
                  onChange={(e) => setCuit(e.target.value)}
                />
              </Field.Root>
            )}
            <Field.Root>
              <Field.Label htmlFor="em-nombre">Nombre</Field.Label>
              <Input
                id="em-nombre"
                placeholder="Nombre comercial"
                value={nombre}
                onChange={(e) => setNombre(e.target.value)}
              />
            </Field.Root>
            <Field.Root>
              <Field.Label htmlFor="em-razon">Razón social</Field.Label>
              <Input
                id="em-razon"
                placeholder="Opcional"
                value={razonSocial}
                onChange={(e) => setRazonSocial(e.target.value)}
              />
            </Field.Root>
            <Field.Root>
              <Field.Label htmlFor="em-alias">Alias</Field.Label>
              <Input
                id="em-alias"
                placeholder="Separados por coma"
                value={aliases}
                onChange={(e) => setAliases(e.target.value)}
              />
            </Field.Root>
            <Field.Root>
              <Field.Label htmlFor="emitter-tipo">Tipo de persona</Field.Label>
              <NativeSelect.Root>
                <NativeSelect.Field
                  id="emitter-tipo"
                  value={tipoPersona}
                  onChange={(e) => setTipoPersona(e.target.value)}
                >
                  {PERSON_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </NativeSelect.Field>
                <NativeSelect.Indicator />
              </NativeSelect.Root>
            </Field.Root>
            {mode === "edit" && (
              <Checkbox.Root
                checked={active}
                onCheckedChange={(e) => setActive(e.checked === true)}
              >
                <Checkbox.Control>
                  <Checkbox.Indicator />
                </Checkbox.Control>
                <Checkbox.Label>Emisor activo</Checkbox.Label>
              </Checkbox.Root>
            )}
          </Grid>
          <Flex gap={2} justify="flex-end">
            <Button variant="ghost" size="sm" onClick={onCancel}>
              Cancelar
            </Button>
            <Button
              size="sm"
              onClick={() =>
                onSubmit({ cuit, nombre, razonSocial, aliases, tipoPersona, active })
              }
            >
              {mode === "create" ? "Crear" : "Guardar"}
            </Button>
          </Flex>
        </Stack>
      </Card.Body>
    </Card.Root>
  );
}

function Categories({ data }: { data: ArcaCategoryListResponse | null }) {
  const categories = data?.items ?? [];
  return (
    <Card.Root>
      <Card.Body>
        <Stack gap={3}>
          <HStack gap={2} align="center" wrap="wrap">
            <Heading as="h2" fontSize="lg">
              Categorías
            </Heading>
            {data && (
              <Badge colorPalette="gray" variant="subtle">
                {categories.length}
              </Badge>
            )}
          </HStack>
          {categories.length === 0 ? (
            <Text fontSize="sm" color="fg.muted">
              Sin categorías definidas en el servicio.
            </Text>
          ) : (
            <Stack gap={2}>
              {categories.map((cat) => (
                <Flex
                  key={cat.id}
                  align="center"
                  gap={3}
                  borderStyle="solid"
                  borderWidth={1}
                  borderColor="border.muted"
                  rounded="md"
                  px={3}
                  py={2}
                >
                  <Text
                    fontSize="sm"
                    fontFamily="mono"
                    color="fg.muted"
                    minW="120px"
                  >
                    {cat.key}
                  </Text>
                  <Text fontSize="sm" flex={1}>
                    {cat.description}
                  </Text>
                  <Badge
                    colorPalette={cat.active ? "green" : "gray"}
                    variant="subtle"
                  >
                    {cat.active ? "Activa" : "Inactiva"}
                  </Badge>
                </Flex>
              ))}
            </Stack>
          )}
        </Stack>
      </Card.Body>
    </Card.Root>
  );
}

export function Emitters() {
  const [data, setData] = useState<ArcaEmitterListResponse | null>(null);
  const [categories, setCategories] = useState<ArcaCategoryListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [down, setDown] = useState(false);
  const [q, setQ] = useState("");
  const [form, setForm] = useState<FormState>({ mode: "closed" });
  const [submitting, setSubmitting] = useState(false);
  const [busyCuit, setBusyCuit] = useState<string | null>(null);
  // Secuencia de requests de load(): descarta respuestas que llegan fuera de orden
  const loadSeq = useRef(0);

  const load = useCallback(async (query?: string) => {
    const seq = ++loadSeq.current;
    setLoading(true);
    setDown(false);
    try {
      const res = query ? await arcaService.listEmitters({ q: query }) : await arcaService.listEmitters();
      if (seq !== loadSeq.current) return; // respuesta obsoleta: hay un load más nuevo
      setData(res);
      if (!query) {
        try {
          const cats = await arcaService.listCategories();
          if (seq === loadSeq.current) setCategories(cats);
        } catch {
          /* las categorías son secundarias */
        }
      }
    } catch (err) {
      if (seq !== loadSeq.current) return;
      if (err instanceof ArcaApiError && err.unavailable) setDown(true);
      else
        toaster.create({
          title: "¡Ups!",
          description:
            err instanceof Error ? err.message : "No se pudieron cargar los emisores.",
          type: "error",
        });
    } finally {
      if (seq === loadSeq.current) setLoading(false);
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

  const onCreate = useCallback(
    async (fields: {
      cuit: string;
      nombre: string;
      razonSocial: string;
      aliases: string;
      tipoPersona: string;
    }) => {
      const input: Record<string, string> = {};
      if (fields.cuit.trim()) input.cuit = fields.cuit.trim();
      if (fields.nombre.trim()) input.nombre = fields.nombre.trim();
      if (fields.razonSocial.trim()) input.razonSocial = fields.razonSocial.trim();
      if (fields.aliases.trim()) input.aliases = fields.aliases.trim();
      if (fields.tipoPersona) input.tipoPersona = fields.tipoPersona;
      setSubmitting(true);
      try {
        await arcaService.createEmitter(input);
        toaster.create({ title: "Emisor creado", type: "success" });
        setForm({ mode: "closed" });
        await load(q.trim() || undefined);
      } catch (err) {
        toaster.create({
          title: "No se pudo crear el emisor",
          description:
            err instanceof Error ? err.message : "El CUIT ya existe o los datos son inválidos.",
          type: "error",
        });
      } finally {
        setSubmitting(false);
      }
    },
    [load, q]
  );

  const onUpdate = useCallback(
    async (emitter: ArcaEmitter, fields: {
      nombre: string;
      razonSocial: string;
      aliases: string;
      tipoPersona: string;
      active: boolean;
    }) => {
      setSubmitting(true);
      try {
        await arcaService.updateEmitter(emitter.cuit, {
          name: fields.nombre.trim(),
          legalName: fields.razonSocial.trim() || undefined,
          aliases: fields.aliases
            .split(",")
            .map((a) => a.trim())
            .filter(Boolean),
          personType: (fields.tipoPersona || undefined) as "FISICA" | "JURIDICA" | undefined,
          active: fields.active,
        });
        toaster.create({ title: "Emisor actualizado", type: "success" });
        setForm({ mode: "closed" });
        await load(q.trim() || undefined);
      } catch (err) {
        toaster.create({
          title: "No se pudo actualizar el emisor",
          description: err instanceof Error ? err.message : "Error.",
          type: "error",
        });
      } finally {
        setSubmitting(false);
      }
    },
    [load, q]
  );

  const onDelete = useCallback(
    async (cuit: string) => {
      setBusyCuit(cuit);
      try {
        await arcaService.deleteEmitter(cuit);
        toaster.create({ title: "Emisor eliminado", type: "success" });
        await load(q.trim() || undefined);
      } catch (err) {
        toaster.create({
          title: "No se pudo eliminar el emisor",
          description:
            err instanceof Error ? err.message : "Tiene comprobantes vinculados.",
          type: "error",
        });
      } finally {
        setBusyCuit(null);
      }
    },
    [load, q]
  );

  if (down) {
    return (
      <Flex direction="column" gap={6}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Emisores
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

  const emitters = data?.emitters ?? [];

  return (
    <Flex direction="column" gap={6}>
      <HStack gap={3} align="center" wrap="wrap">
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Emisores
        </Heading>
        {data && (
          <Badge colorPalette="teal" variant="subtle">
            {emitters.length} emisores
          </Badge>
        )}
        <Box flex={1} />
        <Button size="sm" onClick={() => setForm({ mode: "create" })}>
          Nuevo emisor
        </Button>
      </HStack>
      <Text color="fg.muted" fontSize="sm">
        Emisores de comprobantes: datos de contacto, alias para el match y
        categorías de clasificación.
      </Text>

      {form.mode === "create" && (
        <EmitterForm
          mode="create"
          onCancel={() => setForm({ mode: "closed" })}
          onSubmit={(f) => void onCreate(f)}
        />
      )}

      <Input
        type="search"
        aria-label="Buscar por CUIT o nombre"
        placeholder="Buscar por CUIT o nombre…"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        maxW="320px"
      />

      {form.mode === "edit" && (
        <EmitterForm
          mode="edit"
          emitter={form.emitter}
          onCancel={() => setForm({ mode: "closed" })}
          onSubmit={(f) => void onUpdate(form.emitter, f)}
        />
      )}

      <Card.Root>
        <Card.Body>
          {loading ? (
            <Flex justify="center" py={10}>
              <Spinner color="brand.fg" />
            </Flex>
          ) : emitters.length === 0 ? (
            <Box
              borderStyle="solid"
              borderWidth={1}
              borderColor="border"
              rounded="md"
              py={10}
              textAlign="center"
            >
              <Text color="fg.muted">
                {data && data.emitters.length === 0 && !q
                  ? "Todavía no hay emisores. Procesá un documento para que se creen automáticamente, o agregá uno."
                  : "Sin resultados para la búsqueda."}
              </Text>
            </Box>
          ) : (
            <Table.ScrollArea rounded="md">
              <Table.Root size="sm" variant="outline" stickyHeader>
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader>CUIT</Table.ColumnHeader>
                    <Table.ColumnHeader>Emisor</Table.ColumnHeader>
                    <Table.ColumnHeader>Tipo</Table.ColumnHeader>
                    <Table.ColumnHeader>Alias</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right">Comprobantes</Table.ColumnHeader>
                    <Table.ColumnHeader>Estado</Table.ColumnHeader>
                    <Table.ColumnHeader textAlign="right" />
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {emitters.map((em) => (
                    <Table.Row key={em.cuit}>
                      <Table.Cell whiteSpace="nowrap" fontVariantNumeric="tabular-nums">
                        <Text fontSize="sm">{em.cuit}</Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Text fontSize="sm" fontWeight="bold">
                          {em.name}
                        </Text>
                        {em.legalName && (
                          <Text fontSize="xs" color="fg.muted">
                            {em.legalName}
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap">
                        <Text fontSize="sm">
                          {em.personType === "FISICA"
                            ? "Física"
                            : em.personType === "JURIDICA"
                              ? "Jurídica"
                              : "—"}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <HStack gap={1} wrap="wrap">
                          {em.aliases.length === 0 ? (
                            <Text fontSize="sm" color="fg.muted">
                              —
                            </Text>
                          ) : (
                            em.aliases.slice(0, 3).map((a) => (
                              <Badge key={a} variant="outline" fontSize="xs">
                                {a}
                              </Badge>
                            ))
                          )}
                          {em.aliases.length > 3 && (
                            <Text fontSize="xs" color="fg.muted">
                              +{em.aliases.length - 3}
                            </Text>
                          )}
                        </HStack>
                      </Table.Cell>
                      <Table.Cell
                        textAlign="right"
                        whiteSpace="nowrap"
                        fontVariantNumeric="tabular-nums"
                      >
                        {fmtInt.format(em.totalInvoices)}
                      </Table.Cell>
                      <Table.Cell whiteSpace="nowrap">
                        <Badge
                          colorPalette={em.active ? "green" : "orange"}
                          variant="subtle"
                        >
                          {em.active ? "Activa" : "Inactiva"}
                        </Badge>
                      </Table.Cell>
                      <Table.Cell textAlign="right">
                        <HStack gap={1} justify="flex-end">
                          <Button
                            size="xs"
                            variant="ghost"
                            disabled={submitting}
                            aria-label={`Editar emisor ${em.cuit}`}
                            onClick={() => setForm({ mode: "edit", emitter: em })}
                          >
                            Editar
                          </Button>
                          <Button
                            size="xs"
                            variant="ghost"
                            colorPalette="red"
                            loading={busyCuit === em.cuit}
                            aria-label={`Eliminar emisor ${em.cuit}`}
                            onClick={() => void onDelete(em.cuit)}
                          >
                            Eliminar
                          </Button>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>
            </Table.ScrollArea>
          )}
        </Card.Body>
      </Card.Root>

      <Categories data={categories} />
    </Flex>
  );
}
