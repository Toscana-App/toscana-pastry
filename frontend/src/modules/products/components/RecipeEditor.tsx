"use client";

import {
  Button,
  chakra,
  Field,
  Flex,
  IconButton,
  Input,
  Text,
} from "@chakra-ui/react";
import { RecipeLinesSkeleton } from "@/components/ui/skeleton";

import type {
  Control,
  FieldError,
  FieldErrors,
  Path,
  UseFormRegister,
} from "react-hook-form";
import { get, useFieldArray } from "react-hook-form";
import { EnumSelect } from "@/components/ui/enum-select";
import type { Ingredient } from "@/modules/ingredients/types";
import type { ProductFormValues, RecipeItemValues } from "../schema";
import { RECIPE_UNITS } from "../types";

/** Field arrays that hold recipe lines: the base recipe or a variant's extras. */
export type RecipeLinesName = "recipe" | `variants.${number}.extras`;

type RecipeLineErrors = Partial<Record<keyof RecipeItemValues, FieldError>>;
type RecipeListErrors = Array<RecipeLineErrors | undefined> & {
  message?: string;
  root?: FieldError;
};

const StyledSelect = chakra("select", {
  base: {
    width: "100%",
    height: "2.5rem",
    paddingInline: "0.75rem",
    borderRadius: "md",
    borderWidth: "1px",
    borderColor: "border",
    background: "transparent",
    fontSize: "sm",
    outline: "none",
    color: "fg",
    "& option": { bg: "bg", color: "fg" },
    _focusVisible: {
      borderColor: "brand.focusRing",
      boxShadow: "0 0 0 1px var(--chakra-tokens-color-brand-focus-ring)",
    },
  },
});

interface RecipeEditorProps {
  control: Control<ProductFormValues>;
  register: UseFormRegister<ProductFormValues>;
  errors: FieldErrors<ProductFormValues>;
  ingredients: Ingredient[];
  ingredientsLoading: boolean;
  name?: RecipeLinesName;
  /** Completes the accessible names, e.g. "de la línea 2 del sabor Chocolate". */
  lineLabelSuffix?: string;
  intro?: string;
  emptyText?: string;
  addLabel?: string;
  maxLines?: number;
}

export function RecipeEditor({
  control,
  register,
  errors,
  ingredients,
  ingredientsLoading,
  name = "recipe",
  lineLabelSuffix = "",
  intro = "Agregá los insumos con su cantidad. Podés usar g o kg, ml o L: el cálculo convierte a la unidad de compra del insumo.",
  emptyText = "La receta está vacía: agregá al menos un insumo.",
  addLabel = "+ Agregar insumo",
  maxLines,
}: RecipeEditorProps) {
  const { fields, append, remove } = useFieldArray({ control, name });
  const listErrors = get(errors, name) as RecipeListErrors | undefined;
  const listMessage = listErrors?.message ?? listErrors?.root?.message;
  const full = maxLines !== undefined && fields.length >= maxLines;
  const field = (index: number, key: keyof RecipeItemValues) =>
    `${name}.${index}.${key}` as Path<ProductFormValues>;

  return (
    <Flex direction="column" gap={4}>
      <Text fontSize="sm" color="fg.muted">
        {intro}
      </Text>

      {ingredientsLoading ? (
        <RecipeLinesSkeleton />
      ) : ingredients.length === 0 ? (
        <Text fontSize="sm" color="orange.fg">
          No hay insumos cargados. Creá al menos uno en Ingredientes para poder
          armar la receta.
        </Text>
      ) : null}

      {fields.length === 0 ? (
        <Text fontSize="sm" color="fg.muted">
          {emptyText}
        </Text>
      ) : null}

      <Flex direction="column" gap={3}>
        {fields.map((line, index) => {
          const rowErrors = listErrors?.[index];
          const lineName = `de la línea ${index + 1}${lineLabelSuffix}`;
          return (
            <Flex key={line.id} direction="column" gap={1}>
              <Flex gap={2} align="flex-end" flexWrap={{ base: "wrap", sm: "nowrap" }}>
                <Field.Root flex="2 1 12rem" invalid={Boolean(rowErrors?.ingredient_id)}>
                  <Field.Label fontSize="xs">Insumo</Field.Label>
                  <StyledSelect
                    {...register(field(index, "ingredient_id"))}
                    aria-label={`Insumo ${lineName}`}
                  >
                    <option value="">Elegí un insumo…</option>
                    {ingredients.map((ing) => (
                      <option key={ing.id} value={ing.id}>
                        {ing.price_per_unit === 0
                          ? `${ing.name} (sin precio)`
                          : `${ing.name} · ${ing.unit}`}
                      </option>
                    ))}
                  </StyledSelect>
                </Field.Root>

                <Field.Root flex="0 1 7rem" invalid={Boolean(rowErrors?.qty)}>
                  <Field.Label fontSize="xs">Cantidad</Field.Label>
                  <Input
                    type="number"
                    inputMode="decimal"
                    step="any"
                    min={0}
                    autoComplete="off"
                    {...register(field(index, "qty"), { valueAsNumber: true })}
                    aria-label={`Cantidad ${lineName}`}
                  />
                </Field.Root>

                <Field.Root flex="0 1 6.5rem" invalid={Boolean(rowErrors?.unit)}>
                  <Field.Label fontSize="xs">Unidad</Field.Label>
                  <EnumSelect
                    options={RECIPE_UNITS}
                    {...register(field(index, "unit"))}
                    aria-label={`Unidad ${lineName}`}
                  />
                </Field.Root>

                <IconButton
                  aria-label={`Quitar la línea ${index + 1}${lineLabelSuffix}`}
                  variant="ghost"
                  colorPalette="red"
                  onClick={() => remove(index)}
                >
                  <span aria-hidden="true">✕</span>
                </IconButton>
              </Flex>
              {rowErrors?.ingredient_id || rowErrors?.qty || rowErrors?.unit ? (
                <Text fontSize="xs" color="red.fg">
                  {rowErrors.ingredient_id?.message ??
                    rowErrors.qty?.message ??
                    rowErrors.unit?.message}
                </Text>
              ) : null}
            </Flex>
          );
        })}
      </Flex>

      <Button
        variant="outline"
        alignSelf="flex-start"
        onClick={() => append({ ingredient_id: "", qty: 1, unit: "g" })}
        disabled={ingredients.length === 0 || full}
      >
        {addLabel}
      </Button>

      {listMessage ? (
        <Text fontSize="sm" color="red.fg">
          {listMessage}
        </Text>
      ) : null}
    </Flex>
  );
}
