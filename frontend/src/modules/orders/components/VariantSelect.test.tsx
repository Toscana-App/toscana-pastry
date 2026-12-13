import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import { productsService } from "@/modules/products/service";
import type { ProductDetail, VariantDetail } from "@/modules/products/types";
import { VariantSelect } from "./VariantSelect";

vi.mock("@/modules/products/service", () => ({
  productsService: { getDetail: vi.fn() },
}));

const getDetail = vi.mocked(productsService.getDetail);

function variant(id: string, name: string, position: number, available = true): VariantDetail {
  return {
    id,
    name,
    available,
    position,
    extras: [],
    complete: true,
    missing_ingredients: [],
    price: null,
    price_per_serving: null,
    prices: null,
  };
}

function detailWith(variants: VariantDetail[]): ProductDetail {
  return { id: "p1", name: "Budín mediano", variants } as ProductDetail;
}

beforeEach(() => {
  getDetail.mockReset();
});

describe("VariantSelect", () => {
  it("lista los sabores disponibles del producto en orden y oculta los sin stock", async () => {
    getDetail.mockResolvedValue(
      detailWith([
        variant("v2", "Vainilla", 2),
        variant("v1", "Chocolate", 1),
        variant("v3", "Limón", 3, false),
      ]),
    );
    renderWithProviders(
      <VariantSelect productId="p1" value="" onChange={vi.fn()} aria-label="Sabor de la línea 1" />,
    );

    const select = screen.getByRole("combobox", { name: "Sabor de la línea 1" });
    await waitFor(() => expect(select).toBeEnabled());
    expect(getDetail).toHaveBeenCalledWith("p1");
    const labels = screen.getAllByRole("option").map((o) => o.textContent);
    expect(labels).toEqual(["Elegir sabor…", "Chocolate", "Vainilla"]);
  });

  it("se usa con teclado y avisa el sabor elegido", async () => {
    getDetail.mockResolvedValue(
      detailWith([variant("v1", "Chocolate", 1), variant("v2", "Vainilla", 2)]),
    );
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <VariantSelect productId="p1" value="" onChange={onChange} aria-label="Sabor de la línea 1" />,
    );

    const select = screen.getByRole("combobox", { name: "Sabor de la línea 1" });
    await waitFor(() => expect(select).toBeEnabled());
    await user.tab();
    expect(select).toHaveFocus();
    await user.selectOptions(select, "Vainilla");
    expect(onChange).toHaveBeenCalledWith("v2", "Vainilla");
  });

  it("mantiene el sabor ya elegido aunque ya no esté disponible", async () => {
    getDetail.mockResolvedValue(
      detailWith([variant("v1", "Chocolate", 1, false), variant("v2", "Vainilla", 2)]),
    );
    renderWithProviders(
      <VariantSelect productId="p1" value="v1" onChange={vi.fn()} aria-label="Sabor de la línea 1" />,
    );

    expect(await screen.findByRole("option", { name: "Chocolate (sin stock)" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Sabor de la línea 1" })).toHaveValue("v1");
  });

  it("si no puede cargar los sabores lo dice y queda deshabilitado", async () => {
    getDetail.mockRejectedValue(new Error("boom"));
    renderWithProviders(
      <VariantSelect productId="p1" value="" onChange={vi.fn()} aria-label="Sabor de la línea 1" />,
    );

    expect(
      await screen.findByRole("option", { name: "No se pudieron cargar los sabores" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Sabor de la línea 1" })).toBeDisabled();
  });
});
