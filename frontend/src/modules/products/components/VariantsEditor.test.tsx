import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useForm, useWatch } from "react-hook-form";
import { renderWithProviders } from "@/test-utils";
import type { Ingredient } from "@/modules/ingredients/types";
import { PRODUCT_CREATE_DEFAULTS } from "../hooks/useProductDraft";
import type { ProductFormValues, VariantValues } from "../schema";
import { productsService } from "../service";
import type { PriceBreakdown } from "../types";
import { VariantsEditor } from "./VariantsEditor";

vi.mock("../service", () => ({
  productsService: {
    preview: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
  },
}));

const preview = vi.mocked(productsService.preview);

const flour: Ingredient = {
  id: "harina",
  name: "Harina",
  unit: "kg",
  price_per_unit: 1000,
  stock_qty: "1",
  low_stock_threshold: "0",
  status: "OK",
};
const cocoa: Ingredient = { ...flour, id: "cacao", name: "Cacao", price_per_unit: 4000 };
const ingredients = [flour, cocoa];
const ingredientById = new Map(ingredients.map((item) => [item.id, item]));

const breakdown = {
  materials: 50000,
  waste: 0,
  materials_con_merma: 50000,
  labor: 0,
  gas: 0,
  base: 50000,
  margin_pct: "0",
  final: 120000,
  rounded: 120000,
} as PriceBreakdown;

function Harness({ variants = [] }: { variants?: VariantValues[] }) {
  const form = useForm<ProductFormValues>({
    defaultValues: {
      ...PRODUCT_CREATE_DEFAULTS,
      recipe: [{ ingredient_id: "harina", qty: 200, unit: "g" }],
      variants,
    },
  });
  const recipe = useWatch({ control: form.control, name: "recipe" });
  return (
    <VariantsEditor
      control={form.control}
      register={form.register}
      setValue={form.setValue}
      errors={form.formState.errors}
      ingredients={ingredients}
      ingredientsLoading={false}
      ingredientById={ingredientById}
      baseRecipe={recipe}
      prepMinutes={30}
      suggestions={["Limón", "Chocolate"]}
    />
  );
}

function renderEditor(variants?: VariantValues[]) {
  return renderWithProviders(<Harness variants={variants} />);
}

beforeEach(() => {
  preview.mockReset();
  preview.mockResolvedValue(breakdown);
  vi.mocked(productsService.create).mockReset();
  vi.mocked(productsService.update).mockReset();
});

describe("VariantsEditor — pills (US-SAB-01 T8)", () => {
  it("Enter y coma agregan un sabor", async () => {
    const user = userEvent.setup();
    renderEditor();
    const input = screen.getByLabelText("Agregar sabor");

    await user.type(input, "Chocolate{Enter}");
    await user.type(input, "Limón,");

    const list = screen.getByRole("list", { name: "Sabores" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Editar sabor Chocolate" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar sabor Limón" })).toBeInTheDocument();
    expect(input).toHaveValue("");
  });

  it("un sabor repetido (sin importar mayúsculas) muestra el aviso y no se agrega", async () => {
    const user = userEvent.setup();
    renderEditor([{ name: "Chocolate", available: true, extras: [] }]);

    await user.type(screen.getByLabelText("Agregar sabor"), "chocolate{Enter}");

    expect(screen.getByText("Ese sabor ya está cargado")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });

  it("un nombre de 1 carácter muestra el mínimo", async () => {
    const user = userEvent.setup();
    renderEditor();

    await user.type(screen.getByLabelText("Agregar sabor"), "C{Enter}");

    expect(screen.getByText("El sabor necesita al menos 2 caracteres")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Sabores" })).not.toBeInTheDocument();
  });

  it("con 10 sabores el input queda deshabilitado con 'Máximo alcanzado'", () => {
    renderEditor(
      Array.from({ length: 10 }, (_, i) => ({
        name: `Sabor ${i + 1}`,
        available: true,
        extras: [],
      })),
    );

    const input = screen.getByLabelText("Agregar sabor");
    expect(input).toBeDisabled();
    expect(input).toHaveAttribute("placeholder", "Máximo alcanzado");
    expect(screen.getByRole("button", { name: "Agregar" })).toBeDisabled();
  });

  it("la cruz se usa con teclado y se llama 'Quitar sabor Chocolate'", async () => {
    const user = userEvent.setup();
    renderEditor([
      { name: "Chocolate", available: true, extras: [] },
      { name: "Limón", available: true, extras: [] },
    ]);

    screen.getByRole("button", { name: "Quitar sabor Chocolate" }).focus();
    await user.keyboard("{Enter}");

    expect(screen.queryByRole("button", { name: "Editar sabor Chocolate" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Editar sabor Limón" })).toBeInTheDocument();
  });

  it("sugiere los sabores ya usados que el producto no tiene", () => {
    const { container } = renderEditor([{ name: "Chocolate", available: true, extras: [] }]);

    const options = Array.from(container.querySelectorAll("datalist option")).map(
      (option) => option.getAttribute("value"),
    );
    expect(options).toEqual(["Limón"]);
  });
});

describe("VariantsEditor — panel del sabor (US-SAB-01 T9)", () => {
  it("el costo del sabor sale del preview con base más extras y se recalcula al cambiar un extra", async () => {
    const user = userEvent.setup();
    renderEditor([
      {
        id: "v1",
        name: "Chocolate",
        available: true,
        extras: [{ ingredient_id: "cacao", qty: 50, unit: "g" }],
      },
    ]);

    await user.click(screen.getByRole("button", { name: "Editar sabor Chocolate" }));
    expect(screen.getByRole("region", { name: "Sabor Chocolate" })).toBeInTheDocument();

    await waitFor(() =>
      expect(preview).toHaveBeenLastCalledWith(
        [
          { qty: 200, unit: "g", price_per_purchase_unit: 1000, purchase_unit: "kg" },
          { qty: 50, unit: "g", price_per_purchase_unit: 4000, purchase_unit: "kg" },
        ],
        30,
      ),
    );
    expect(await screen.findByText(/1\.200/)).toBeInTheDocument();

    const qty = screen.getByRole("spinbutton", {
      name: "Cantidad de la línea 1 del sabor Chocolate",
    });
    await user.clear(qty);
    await user.type(qty, "80");

    await waitFor(() =>
      expect(preview).toHaveBeenLastCalledWith(
        [
          { qty: 200, unit: "g", price_per_purchase_unit: 1000, purchase_unit: "kg" },
          { qty: 80, unit: "g", price_per_purchase_unit: 4000, purchase_unit: "kg" },
        ],
        30,
      ),
    );
    expect(productsService.create).not.toHaveBeenCalled();
    expect(productsService.update).not.toHaveBeenCalled();
  });

  it("el switch Disponible marca el sabor como no disponible sin llamar a la API", async () => {
    const user = userEvent.setup();
    renderEditor([{ name: "Chocolate", available: true, extras: [] }]);

    await user.click(screen.getByRole("button", { name: "Editar sabor Chocolate" }));
    await user.click(screen.getByLabelText("Disponible sabor Chocolate"));

    expect(
      await screen.findByRole("button", { name: "Editar sabor Chocolate" }),
    ).toHaveTextContent("Chocolate (no disponible)");
    expect(productsService.update).not.toHaveBeenCalled();
  });
});
