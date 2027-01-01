"use client";

import { useState } from "react";
import { useRouter } from "@/router/navigation";
import {
  Alert,
  Badge,
  Button,
  FileUpload,
  Flex,
  FormatNumber,
  Heading,
  Spinner,
  Switch,
  Table,
  Tabs,
  Text,
} from "@chakra-ui/react";
import { ProductImage } from "@/components/media/ProductImage";
import { DetailPageSkeleton } from "@/components/ui/skeleton";

import { Link as NextLink } from "@/router/navigation";
import { formatCents, formatQty, centsToPesos } from "@/lib/format";
import { toaster } from "@/lib/toaster";
import { useAuth } from "@/contexts/AuthContext";
import { useProductDetail } from "../hooks/useProductDetail";
import { productsService } from "../service";
import { prepareImageForUpload } from "../lib/downscaleImage";
import type { ProductDetail, VariantDetail } from "../types";
import { containsLine } from "@/modules/allergens/allergens";
import { AllergensEditor } from "./AllergensEditor";
import { DeleteProductDialog } from "./DeleteProductDialog";

const DIFFICULTY_LABELS: Record<string, string> = {
  simple: "Simple",
  intermedio: "Intermedio",
  complejo: "Complejo",
};

interface ProductDetailPageProps {
  productId: string;
}

export function ProductDetailPage({ productId }: ProductDetailPageProps) {
  const router = useRouter();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const { product, loading, error, reload } = useProductDetail(productId);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [uploading, setUploading] = useState(false);

  async function handleToggleAvailable(checked: boolean) {
    setPublishing(true);
    try {
      await productsService.update(productId, { available: checked });
      reload();
      toaster.create({
        title: checked ? "Publicado en la tienda" : "Retirado de la tienda",
        type: "success",
      });
    } catch (e) {
      toaster.create({
        title: "No se pudo cambiar la publicación",
        description: e instanceof Error ? e.message : undefined,
        type: "error",
      });
    } finally {
      setPublishing(false);
    }
  }

  async function handleUploadImage(file: File) {
    setUploading(true);
    try {
      // Shrink before the network: the server re-encodes anyway (2048 px
      // cap, WebP), so the browser does not ship megabytes for nothing.
      const ready = await prepareImageForUpload(file);
      await productsService.uploadImage(productId, ready);
      reload();
      toaster.create({ title: "Imagen actualizada", type: "success" });
    } catch (e) {
      toaster.create({
        title: "No se pudo subir la imagen",
        description: e instanceof Error ? e.message : undefined,
        type: "error",
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleRemoveImage() {
    setUploading(true);
    try {
      await productsService.removeImage(productId);
      reload();
      toaster.create({ title: "Imagen eliminada", type: "success" });
    } catch (e) {
      toaster.create({
        title: "No se pudo eliminar la imagen",
        description: e instanceof Error ? e.message : undefined,
        type: "error",
      });
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete() {
    setDeleting(true);
    try {
      const impact = await productsService.remove(productId);
      toaster.create({
        title: "Producto eliminado",
        description:
          impact && impact.impacted_orders > 0
            ? `Queda en ${impact.impacted_orders} pedidos históricos.`
            : undefined,
        type: "success",
      });
      router.push("/productos");
    } catch (e) {
      toaster.create({
        title: "No se pudo eliminar",
        description: e instanceof Error ? e.message : undefined,
        type: "error",
      });
      setConfirmDelete(false);
    } finally {
      setDeleting(false);
    }
  }

  if (loading) {
    return <DetailPageSkeleton tabs={3} />;
  }

  if (error || !product) {
    return (
      <Flex direction="column" gap={4}>
        <Alert.Root status="error">
          <Alert.Content>
            <Alert.Title>No se pudo cargar el producto</Alert.Title>
            <Alert.Description>
              {error ?? "El producto no existe o fue eliminado."}
            </Alert.Description>
          </Alert.Content>
        </Alert.Root>
        <Button variant="outline" asChild alignSelf="flex-start">
          <NextLink href="/productos">Volver a productos</NextLink>
        </Button>
      </Flex>
    );
  }

  const variants = product.variants ?? [];

  return (
    <Flex direction="column" gap={5}>
      <Button variant="ghost" size="sm" asChild alignSelf="flex-start">
        <NextLink href="/productos">← Productos</NextLink>
      </Button>

      <Flex align="flex-start" justify="space-between" gap={4} flexWrap="wrap">
        <Flex direction="column" gap={1}>
          <Heading
            as="h1"
            fontSize="2xl"
            textWrap="balance"
            overflowWrap="anywhere"
          >
            {product.name}
          </Heading>
          <Flex gap={2} align="center" flexWrap="wrap">
            <Badge variant="subtle">{product.category}</Badge>
            <Badge
              variant="subtle"
              colorPalette={product.available ? "green" : "gray"}
            >
              {product.available ? "En tienda" : "Oculto"}
            </Badge>
            {!product.complete ? (
              <Badge colorPalette="orange">sin precio</Badge>
            ) : null}
            {product.allergens_reviewed === false ? (
              <Badge colorPalette="orange" variant="subtle">Alérgenos sin revisar</Badge>
            ) : null}
            {product.tags.map((tag) => (
              <Badge key={tag} variant="outline" colorPalette="gray">
                {tag}
              </Badge>
            ))}
          </Flex>
        </Flex>
        {isAdmin ? (
          <Flex gap={2} align="center" flexWrap="wrap">
            <Flex align="center" gap={2}>
              <Switch.Root
                checked={product.available}
                disabled={publishing}
                onCheckedChange={(details) =>
                  handleToggleAvailable(details.checked)
                }
              >
                <Switch.HiddenInput aria-label="Disponible en tienda" />
                <Switch.Control>
                  <Switch.Thumb />
                </Switch.Control>
              </Switch.Root>
              <Text fontSize="sm">Disponible en tienda</Text>
            </Flex>
            <Button variant="outline" asChild>
              <NextLink href={`/productos/${product.id}/edit`}>Editar</NextLink>
            </Button>
            <Button
              variant="ghost"
              colorPalette="red"
              onClick={() => setConfirmDelete(true)}
            >
              Eliminar
            </Button>
          </Flex>
        ) : null}
      </Flex>

      <Tabs.Root defaultValue="info" variant="line">
        <Tabs.List overflowX="auto">
          <Tabs.Trigger value="info">Información</Tabs.Trigger>
          <Tabs.Trigger value="recipe">Ingredientes</Tabs.Trigger>
          {variants.length > 0 ? (
            <Tabs.Trigger value="variants">Sabores</Tabs.Trigger>
          ) : null}
          <Tabs.Trigger value="allergens">Alérgenos</Tabs.Trigger>
          <Tabs.Trigger value="prep">Preparación</Tabs.Trigger>
          <Tabs.Trigger value="costs">Costos</Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="info" pt={4}>
          <InfoTab
            key={product.image_url ?? "sin-imagen"}
            product={product}
            isAdmin={isAdmin}
            uploading={uploading}
            onUploadImage={handleUploadImage}
            onRemoveImage={handleRemoveImage}
          />
        </Tabs.Content>
        <Tabs.Content value="recipe" pt={4}>
          <RecipeTab product={product} />
        </Tabs.Content>
        {variants.length > 0 ? (
          <Tabs.Content value="variants" pt={4}>
            <VariantsTab variants={variants} />
          </Tabs.Content>
        ) : null}
        <Tabs.Content value="allergens" pt={4}>
          {isAdmin ? (
            <AllergensEditor
              key={`${product.id}:${(product.allergens ?? []).join(",")}:${String(product.allergens_reviewed)}`}
              initial={product.allergens ?? []}
              reviewed={product.allergens_reviewed ?? false}
              onSave={async (allergens) => {
                await productsService.update(product.id, { allergens });
                toaster.create({ title: "Alérgenos guardados", type: "success" });
                reload();
              }}
            />
          ) : (
            <Text>{containsLine(product.allergens) ?? "Sin alérgenos cargados."}</Text>
          )}
        </Tabs.Content>
        <Tabs.Content value="prep" pt={4}>
          <PrepTab product={product} />
        </Tabs.Content>
        <Tabs.Content value="costs" pt={4}>
          <CostsTab product={product} />
        </Tabs.Content>
      </Tabs.Root>

      <DeleteProductDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        productName={product.name}
        deleting={deleting}
        onConfirm={handleDelete}
      />
    </Flex>
  );
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <Flex direction="column" gap={0.5}>
      <Text fontSize="xs" color="fg.muted">
        {label}
      </Text>
      <Text overflowWrap="anywhere">{value}</Text>
    </Flex>
  );
}

function InfoTab({
  product,
  isAdmin,
  uploading,
  onUploadImage,
  onRemoveImage,
}: {
  product: ProductDetail;
  isAdmin: boolean;
  uploading: boolean;
  onUploadImage: (file: File) => void;
  onRemoveImage: () => void;
}) {
  // pendingName only lives while the upload is in flight; the parent re-keys
  // this tab with the image url, so a finished/removed photo remounts it
  // with a clean slate.
  const [pendingName, setPendingName] = useState<string | null>(null);

  return (
    <Flex direction="column" gap={4}>
      <Field
        label="Descripción"
        value={product.description || "Sin descripción"}
      />
      <Field label="Categoría" value={product.category} />
      <Field
        label="Tags"
        value={
          product.tags.length > 0 ? product.tags.join(", ") : "Sin tags"
        }
      />
      <Field label="Porciones" value={String(product.servings)} />

      <Flex direction="column" gap={2}>
        <Text fontSize="xs" color="fg.muted">
          Imagen de la tienda
        </Text>
        <ProductImage
          src={product.image_url}
          placeholder={product.image_placeholder}
          alt={`Imagen de ${product.name}`}
          sizes="160px"
          width={160}
          height={160}
          boxSize="160px"
          objectFit="cover"
          rounded="md"
          borderWidth="1px"
          borderColor="border"
          fallback={
            <Text fontSize="sm" color="fg.muted">
              Sin imagen cargada.
            </Text>
          }
        />
        {isAdmin ? (
          // allowDrop off: the trigger button is the only picker affordance,
          // so the row (incl. "Quitar imagen") never opens a dialog on click.
          <FileUpload.Root
            maxFiles={1}
            accept="image/jpeg,image/png,image/webp"
            allowDrop={false}
            disabled={uploading}
            acceptedFiles={[]}
            onFileChange={(details) => {
              const file = details.acceptedFiles[0];
              if (!file) {
                return;
              }
              setPendingName(file.name);
              onUploadImage(file);
            }}
          >
            <Flex gap={2} align="center" flexWrap="wrap">
              <FileUpload.Trigger asChild>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={uploading}
                  aria-label="Subir imagen del producto"
                >
                  {uploading ? (
                    <>
                      <Spinner size="xs" />
                      Subiendo…
                    </>
                  ) : (
                    "Subir imagen"
                  )}
                </Button>
              </FileUpload.Trigger>
              {pendingName ? (
                <Text
                  fontSize="sm"
                  color="fg.muted"
                  maxW="14rem"
                  truncate
                >
                  {pendingName}
                </Text>
              ) : null}
              {product.image_url ? (
                <Button
                  variant="outline"
                  colorPalette="red"
                  size="sm"
                  disabled={uploading}
                  onClick={onRemoveImage}
                >
                  Quitar imagen
                </Button>
              ) : null}
              <FileUpload.HiddenInput />
            </Flex>
          </FileUpload.Root>
        ) : null}
        {isAdmin ? (
          <Text fontSize="xs" color="fg.muted">
            JPEG, PNG o WebP · hasta 15 MB · mínimo 200×200 px.
          </Text>
        ) : null}
      </Flex>
    </Flex>
  );
}

function RecipeTab({ product }: { product: ProductDetail }) {
  return (
    <Flex direction="column" gap={3}>
      <Text color="fg.muted" fontSize="sm">
        Cantidades en la unidad de cada línea; el motor las convierte a la
        unidad de compra del insumo.
      </Text>
      <Table.ScrollArea borderWidth="1px" rounded="md">
        <Table.Root size="sm">
          <Table.Header>
            <Table.Row>
              <Table.ColumnHeader>Insumo</Table.ColumnHeader>
              <Table.ColumnHeader>Cantidad</Table.ColumnHeader>
              <Table.ColumnHeader textAlign="end">Costo</Table.ColumnHeader>
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {product.recipe.map((item) => (
              <Table.Row key={item.ingredient_id}>
                <Table.Cell>
                  <Flex gap={2} align="center">
                    <Text overflowWrap="anywhere">{item.ingredient_name}</Text>
                    {item.missing ? (
                      <Badge colorPalette="orange" size="xs">
                        sin precio
                      </Badge>
                    ) : null}
                  </Flex>
                </Table.Cell>
                <Table.Cell fontVariantNumeric="tabular-nums">{formatQty(item.qty, item.unit)}</Table.Cell>
                <Table.Cell
                  textAlign="end"
                  fontVariantNumeric="tabular-nums"
                  color={item.missing ? "fg.muted" : undefined}
                >
                  {item.line_cost !== null ? <FormatNumber value={centsToPesos(item.line_cost)} style="currency" currency="ARS" /> : "—"}
                </Table.Cell>
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Root>
      </Table.ScrollArea>
    </Flex>
  );
}

function VariantsTab({ variants }: { variants: VariantDetail[] }) {
  return (
    <Flex direction="column" gap={3}>
      <Text color="fg.muted" fontSize="sm">
        Cada sabor suma sus insumos extra a la receta base. El precio se
        calcula con la receta completa del sabor.
      </Text>
      <Table.ScrollArea borderWidth="1px" rounded="md">
        <Table.Root size="sm">
          <Table.Header>
            <Table.Row>
              <Table.ColumnHeader>Sabor</Table.ColumnHeader>
              <Table.ColumnHeader>Extras</Table.ColumnHeader>
              <Table.ColumnHeader>Estado</Table.ColumnHeader>
              <Table.ColumnHeader textAlign="end">Precio final</Table.ColumnHeader>
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {variants.map((variant) => (
              <Table.Row key={variant.id}>
                <Table.Cell>
                  <Text overflowWrap="anywhere">{variant.name}</Text>
                </Table.Cell>
                <Table.Cell>
                  {variant.extras.length > 0 ? (
                    <Text fontSize="sm" overflowWrap="anywhere">
                      {variant.extras
                        .map(
                          (item) =>
                            `${item.ingredient_name} ${formatQty(item.qty, item.unit)}`,
                        )
                        .join(", ")}
                    </Text>
                  ) : (
                    <Text fontSize="sm" color="fg.muted">
                      Sin extras
                    </Text>
                  )}
                </Table.Cell>
                <Table.Cell>
                  <Badge
                    variant="subtle"
                    colorPalette={variant.available ? "green" : "gray"}
                  >
                    {variant.available ? "Disponible" : "No disponible"}
                  </Badge>
                </Table.Cell>
                <Table.Cell textAlign="end" fontVariantNumeric="tabular-nums">
                  {variant.complete && variant.price ? (
                    <FormatNumber
                      value={centsToPesos(variant.price.rounded)}
                      style="currency"
                      currency="ARS"
                    />
                  ) : (
                    <Badge colorPalette="orange">sin precio</Badge>
                  )}
                </Table.Cell>
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Root>
      </Table.ScrollArea>
    </Flex>
  );
}

function PrepTab({ product }: { product: ProductDetail }) {
  return (
    <Flex direction="column" gap={4}>
      <Field
        label="Tiempo de preparación"
        value={`${product.prep_time_min} min`}
      />
      <Field label="Porciones" value={String(product.servings)} />
      <Field
        label="Dificultad"
        value={DIFFICULTY_LABELS[product.difficulty] ?? product.difficulty}
      />
      <Text fontSize="sm" color="fg.muted">
        La mano de obra se deriva del tiempo de preparación según la
        configuración del negocio (hora de trabajo cargada en Configuración).
      </Text>
    </Flex>
  );
}

function CostsTab({ product }: { product: ProductDetail }) {
  if (!product.complete || !product.price) {
    return (
      <Alert.Root status="warning">
        <Alert.Content>
          <Alert.Title>Precio incompleto</Alert.Title>
          <Alert.Description>
            {product.missing_ingredients.length > 0
              ? `Estos insumos no tienen precio: ${product.missing_ingredients.join(", ")}.`
              : "La receta tiene insumos sin precio."}{" "}
            Cargá su precio en Ingredientes para ver el costo real.
          </Alert.Description>
        </Alert.Content>
      </Alert.Root>
    );
  }

  const price = product.price;
  const rows: Array<{ label: string; value: React.ReactNode }> = [
    { label: "Materiales", value: formatCents(price.materials) },
    { label: "Merma", value: formatCents(price.waste) },
    {
      label: "Materiales con merma",
      value: formatCents(price.materials_con_merma),
    },
    { label: "Mano de obra", value: formatCents(price.labor) },
    { label: "Gas / energía", value: formatCents(price.gas) },
    { label: "Subtotal", value: formatCents(price.base) },
    { label: "Margen", value: `${Number(price.margin_pct)}%` },
  ];

  return (
    <Flex direction="column" gap={4}>
      <Table.Root size="sm">
        <Table.Body>
          {rows.map((row) => (
            <Table.Row key={row.label}>
              <Table.Cell color="fg.muted">{row.label}</Table.Cell>
              <Table.Cell
                textAlign="end"
                fontVariantNumeric="tabular-nums"
                w="40%"
              >
                {row.value}
              </Table.Cell>
            </Table.Row>
          ))}
          <Table.Row>
            <Table.Cell fontWeight="600">Precio final</Table.Cell>
            <Table.Cell
              textAlign="end"
              fontSize="xl"
              fontWeight="600"
              fontVariantNumeric="tabular-nums"
            >
              <FormatNumber value={centsToPesos(price.rounded)} style="currency" currency="ARS" />
            </Table.Cell>
          </Table.Row>
        </Table.Body>
      </Table.Root>

      {product.servings > 1 && product.price_per_serving !== null ? (
        <Flex justify="space-between" color="fg.muted">
          <Text>Precio por porción</Text>
          <Text fontVariantNumeric="tabular-nums">
            <FormatNumber value={centsToPesos(product.price_per_serving)} style="currency" currency="ARS" />
          </Text>
        </Flex>
      ) : null}

      {Number(price.final) !== Number(price.rounded) ? (
        <Text fontSize="sm" color="fg.muted">
          Redondeo aplicado: de <FormatNumber value={centsToPesos(price.final)} style="currency" currency="ARS" /> a{" "}
          <FormatNumber value={centsToPesos(price.rounded)} style="currency" currency="ARS" />.
        </Text>
      ) : null}
    </Flex>
  );
}
