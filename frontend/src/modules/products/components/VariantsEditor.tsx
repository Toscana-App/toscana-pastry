"use client";

import { useId, useMemo, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  CloseButton,
  Flex,
  FormatNumber,
  Heading,
  Input,
  Switch,
  Table,
  Text,
} from "@chakra-ui/react";
import type {
  Control,
  FieldErrors,
  UseFormRegister,
  UseFormSetValue,
} from "react-hook-form";
import { useFieldArray, useWatch } from "react-hook-form";
import { centsToPesos, formatCents } from "@/lib/format";
import type { Ingredient } from "@/modules/ingredients/types";
import {
  VARIANT_DUPLICATE_MESSAGE,
  VARIANT_MAX_MESSAGE,
  variantNameSchema,
  type ProductFormValues,
  type RecipeItemValues,
} from "../schema";
import { useCostPreview } from "../hooks/useCostPreview";
import { MAX_PRODUCT_VARIANTS, MAX_RECIPE_LINES } from "../types";
import { RecipeEditor } from "./RecipeEditor";

interface VariantsEditorProps {
  control: Control<ProductFormValues>;
  register: UseFormRegister<ProductFormValues>;
  setValue: UseFormSetValue<ProductFormValues>;
  errors: FieldErrors<ProductFormValues>;
  ingredients: Ingredient[];
  ingredientsLoading: boolean;
  ingredientById: Map<string, Ingredient>;
  baseRecipe: RecipeItemValues[];
  prepMinutes: number;
  /** Variant names already used by other products (GET /products/variants). */
  suggestions: string[];
}

/**
 * Variants are shown as "sabores": pills with suggestions, and a panel per
 * variant with its availability, its extra ingredients and its live cost.
 * Nothing reaches the API until the product form is saved.
 */
export function VariantsEditor({
  control,
  register,
  setValue,
  errors,
  ingredients,
  ingredientsLoading,
  ingredientById,
  baseRecipe,
  prepMinutes,
  suggestions,
}: VariantsEditorProps) {
  const { fields, append, remove } = useFieldArray({
    control,
    name: "variants",
    // The variant's own `id` must survive: keep RHF's key apart from it.
    keyName: "fieldKey",
  });
  const watched = useWatch({ control, name: "variants" });
  const variants = useMemo(() => watched ?? [], [watched]);
  const [selected, setSelected] = useState<number | null>(null);
  const [draft, setDraft] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const listId = useId();

  const full = fields.length >= MAX_PRODUCT_VARIANTS;
  const usedNames = useMemo(
    () => new Set(variants.map((variant) => variant.name.trim().toLowerCase())),
    [variants],
  );
  const freeSuggestions = useMemo(
    () => suggestions.filter((name) => !usedNames.has(name.toLowerCase())),
    [suggestions, usedNames],
  );

  function addVariant() {
    const name = draft.trim();
    if (!name) return;
    if (full) {
      setLocalError(VARIANT_MAX_MESSAGE);
      return;
    }
    const parsed = variantNameSchema.safeParse(name);
    if (!parsed.success) {
      setLocalError(parsed.error.issues[0]?.message ?? "Nombre inválido");
      return;
    }
    if (usedNames.has(parsed.data.toLowerCase())) {
      setLocalError(VARIANT_DUPLICATE_MESSAGE);
      return;
    }
    append(
      { name: parsed.data, available: true, extras: [] },
      { shouldFocus: false },
    );
    setSelected(fields.length);
    setDraft("");
    setLocalError(null);
  }

  function removeVariant(index: number) {
    remove(index);
    setLocalError(null);
    setSelected((current) => {
      if (current === null || current === index) return null;
      return current > index ? current - 1 : current;
    });
  }

  const variantErrors = errors.variants;
  const listMessage = variantErrors?.message;
  const selectedVariant = selected !== null ? variants[selected] : undefined;

  return (
    <Flex direction="column" gap={4}>
      <Text fontSize="sm" color="fg.muted">
        Cada sabor usa la receta base y le suma sus insumos extra. Su precio se
        calcula solo. Hasta {MAX_PRODUCT_VARIANTS} sabores por producto.
      </Text>

      <Flex direction="column" gap={2}>
        <Flex gap={2} align="flex-start">
          <Input
            autoComplete="off"
            list={listId}
            value={draft}
            placeholder={full ? "Máximo alcanzado" : "Ej: chocolate"}
            aria-label="Agregar sabor"
            disabled={full}
            aria-invalid={Boolean(localError)}
            onChange={(event) => {
              setDraft(event.target.value);
              setLocalError(null);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === ",") {
                event.preventDefault();
                addVariant();
              }
            }}
          />
          <Button
            type="button"
            variant="outline"
            onClick={addVariant}
            disabled={full || draft.trim().length === 0}
          >
            Agregar
          </Button>
        </Flex>
        <datalist id={listId}>
          {freeSuggestions.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
        {localError ? (
          <Text fontSize="sm" color="fg.error" role="alert">
            {localError}
          </Text>
        ) : null}
        {listMessage ? (
          <Text fontSize="sm" color="fg.error">
            {listMessage}
          </Text>
        ) : null}
      </Flex>

      {fields.length > 0 ? (
        <Flex gap={2} wrap="wrap" role="list" aria-label="Sabores">
          {fields.map((field, index) => {
            const variant = variants[index];
            const name = variant?.name ?? "";
            const invalid = Boolean(variantErrors?.[index]);
            return (
              <Badge
                key={field.fieldKey}
                role="listitem"
                variant={selected === index ? "solid" : "subtle"}
                colorPalette={invalid ? "red" : "brand"}
                size="md"
                gap={1}
              >
                <Button
                  type="button"
                  variant="plain"
                  size="xs"
                  px={0}
                  h="auto"
                  minW={0}
                  color="inherit"
                  aria-pressed={selected === index}
                  aria-label={`Editar sabor ${name}`}
                  onClick={() =>
                    setSelected((current) => (current === index ? null : index))
                  }
                >
                  {name}
                  {variant && !variant.available ? " (no disponible)" : ""}
                </Button>
                <CloseButton
                  size="2xs"
                  aria-label={`Quitar sabor ${name}`}
                  onClick={() => removeVariant(index)}
                />
              </Badge>
            );
          })}
        </Flex>
      ) : (
        <Text fontSize="sm" color="fg.muted">
          Sin sabores: el producto se vende con su receta base.
        </Text>
      )}

      {fields.map((field, index) =>
        variantErrors?.[index]?.name?.message ? (
          <Text key={field.fieldKey} fontSize="sm" color="fg.error">
            {variants[index]?.name}: {variantErrors[index]?.name?.message}
          </Text>
        ) : null,
      )}

      {selected !== null && selectedVariant ? (
        <VariantPanel
          key={fields[selected]?.fieldKey}
          index={selected}
          name={selectedVariant.name}
          available={selectedVariant.available}
          control={control}
          register={register}
          setValue={setValue}
          errors={errors}
          ingredients={ingredients}
          ingredientsLoading={ingredientsLoading}
          ingredientById={ingredientById}
          baseRecipe={baseRecipe}
          prepMinutes={prepMinutes}
        />
      ) : fields.length > 0 ? (
        <Text fontSize="sm" color="fg.muted">
          Tocá un sabor para cargar sus insumos extra y ver su costo.
        </Text>
      ) : null}
    </Flex>
  );
}

interface VariantPanelProps
  extends Omit<VariantsEditorProps, "suggestions"> {
  index: number;
  name: string;
  available: boolean;
}

function VariantPanel({
  index,
  name,
  available,
  control,
  register,
  setValue,
  errors,
  ingredients,
  ingredientsLoading,
  ingredientById,
  baseRecipe,
  prepMinutes,
}: VariantPanelProps) {
  const extras = useWatch({ control, name: `variants.${index}.extras` });
  const headingId = useId();

  return (
    <Flex
      as="section"
      aria-labelledby={headingId}
      direction="column"
      gap={4}
      borderWidth="1px"
      borderColor="border"
      rounded="md"
      p={4}
    >
      <Heading as="h3" id={headingId} fontSize="md" overflowWrap="anywhere">
        Sabor {name}
      </Heading>

      <Flex align="center" gap={3}>
        <Switch.Root
          checked={available}
          onCheckedChange={(details) =>
            setValue(`variants.${index}.available`, details.checked, {
              shouldDirty: true,
              shouldValidate: true,
            })
          }
        >
          <Switch.HiddenInput aria-label={`Disponible sabor ${name}`} />
          <Switch.Control>
            <Switch.Thumb />
          </Switch.Control>
        </Switch.Root>
        <Flex direction="column" gap={0.5}>
          <Text fontWeight="500">Disponible</Text>
          <Text fontSize="sm" color="fg.muted">
            {available
              ? "Se puede elegir en la tienda y en los pedidos."
              : "No disponible: no se puede elegir."}
          </Text>
        </Flex>
      </Flex>

      <RecipeEditor
        control={control}
        register={register}
        errors={errors}
        ingredients={ingredients}
        ingredientsLoading={ingredientsLoading}
        name={`variants.${index}.extras`}
        lineLabelSuffix={` del sabor ${name}`}
        intro="Insumos que este sabor suma a la receta base. No pueden repetir un insumo de la base."
        emptyText="Sin extras: el sabor usa la receta base tal cual."
        addLabel="+ Agregar extra"
        maxLines={Math.max(MAX_RECIPE_LINES - baseRecipe.length, 0)}
      />

      <VariantCost
        name={name}
        baseRecipe={baseRecipe}
        extras={extras ?? []}
        prepMinutes={prepMinutes}
        ingredientById={ingredientById}
      />
    </Flex>
  );
}

interface VariantCostProps {
  name: string;
  baseRecipe: RecipeItemValues[];
  extras: RecipeItemValues[];
  prepMinutes: number;
  ingredientById: Map<string, Ingredient>;
}

/** Live cost of the effective recipe (base + extras), always from the backend. */
function VariantCost({
  name,
  baseRecipe,
  extras,
  prepMinutes,
  ingredientById,
}: VariantCostProps) {
  const recipe = useMemo(() => [...baseRecipe, ...extras], [baseRecipe, extras]);
  const { breakdown, error, loading } = useCostPreview(
    recipe,
    prepMinutes,
    ingredientById,
  );

  if (error) {
    return (
      <Alert.Root status="warning">
        <Alert.Content>
          <Alert.Title>No se pudo calcular el costo del sabor</Alert.Title>
          <Alert.Description>{error}</Alert.Description>
        </Alert.Content>
      </Alert.Root>
    );
  }

  return (
    <Flex direction="column" gap={2}>
      <Text fontSize="sm" fontWeight="600">
        Costo del sabor {name}
      </Text>
      {loading ? (
        <Text fontSize="xs" color="fg.muted" aria-live="polite">
          Calculando…
        </Text>
      ) : null}
      {breakdown ? (
        <Table.Root size="sm">
          <Table.Body>
            <Table.Row>
              <Table.Cell color="fg.muted">Materiales con merma</Table.Cell>
              <Table.Cell textAlign="end" fontVariantNumeric="tabular-nums" w="40%">
                {formatCents(breakdown.materials_con_merma)}
              </Table.Cell>
            </Table.Row>
            <Table.Row>
              <Table.Cell fontWeight="600">Precio final</Table.Cell>
              <Table.Cell
                textAlign="end"
                fontWeight="600"
                fontVariantNumeric="tabular-nums"
              >
                <FormatNumber
                  value={centsToPesos(breakdown.rounded)}
                  style="currency"
                  currency="ARS"
                />
              </Table.Cell>
            </Table.Row>
          </Table.Body>
        </Table.Root>
      ) : !loading ? (
        <Text fontSize="sm" color="fg.muted">
          Cargá la receta base para ver el costo del sabor.
        </Text>
      ) : null}
    </Flex>
  );
}
