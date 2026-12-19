import { describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import { VariantQtyPicker } from "./VariantQtyPicker";

const VARIANTS = [
  { id: "v1", name: "Chocolate", price: "15000", available: true },
  { id: "v2", name: "Frutilla", price: "16500", available: false },
  { id: "v3", name: "Vainilla", price: "17000", available: true },
];

describe("VariantQtyPicker (US-SAB-03)", () => {
  it("con 0 unidades el botón está deshabilitado", () => {
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Agregar al carrito" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Quitar uno de Chocolate" })).toBeDisabled();
  });

  it("2 de un sabor + 3 de otro dice \"Agregar 5 al carrito\" y manda esas líneas", async () => {
    const onAdd = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={onAdd} />);

    const moreChocolate = screen.getByRole("button", { name: "Sumar uno de Chocolate" });
    await user.click(moreChocolate);
    await user.click(moreChocolate);
    const moreVanilla = screen.getByRole("button", { name: "Sumar uno de Vainilla" });
    for (let i = 0; i < 3; i += 1) await user.click(moreVanilla);

    await user.click(screen.getByRole("button", { name: "Agregar 5 al carrito" }));

    expect(onAdd).toHaveBeenCalledWith([
      { variant: VARIANTS[0], qty: 2 },
      { variant: VARIANTS[2], qty: 3 },
    ]);
    // Counters go back to 0 after a successful add.
    expect(await screen.findByRole("button", { name: "Agregar al carrito" })).toBeDisabled();
  });

  it("el sabor sin stock no se puede contar", () => {
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Sumar uno de Frutilla" })).toBeDisabled();
    expect(screen.getByText("Sin stock")).toBeInTheDocument();
  });

  it("queda deshabilitado mientras se agrega", async () => {
    let resolve: () => void = () => {};
    const onAdd = vi.fn(
      () =>
        new Promise<void>((done) => {
          resolve = done;
        }),
    );
    const user = userEvent.setup();
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={onAdd} />);

    await user.click(screen.getByRole("button", { name: "Sumar uno de Chocolate" }));
    const add = screen.getByRole("button", { name: /agregar 1 al carrito/i });
    await user.click(add);

    expect(add).toBeDisabled();
    expect(screen.getByRole("button", { name: "Sumar uno de Vainilla" })).toBeDisabled();
    expect(onAdd).toHaveBeenCalledTimes(1);
    resolve();
    expect(await screen.findByRole("button", { name: "Agregar al carrito" })).toBeDisabled();
  });

  it("si un sabor falla, el error nombra ese sabor", async () => {
    const onAdd = vi.fn().mockRejectedValue(
      new ApiError(422, "x", { detail: { code: "variant_not_available", variant_id: "v3" } }),
    );
    const user = userEvent.setup();
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={onAdd} />);

    await user.click(screen.getByRole("button", { name: "Sumar uno de Vainilla" }));
    await user.click(screen.getByRole("button", { name: "Agregar 1 al carrito" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Vainilla ya no está disponible.");
    // Nothing was added, so the count stays for a retry.
    expect(screen.getByRole("button", { name: "Agregar 1 al carrito" })).toBeEnabled();
  });

  it("el tope de 50 líneas del carrito tiene su mensaje", async () => {
    const onAdd = vi.fn().mockRejectedValue(
      new ApiError(422, "Maximo 50 lineas en el carrito", {
        detail: "Maximo 50 lineas en el carrito",
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={onAdd} />);

    await user.click(screen.getByRole("button", { name: "Sumar uno de Chocolate" }));
    await user.click(screen.getByRole("button", { name: "Agregar 1 al carrito" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Tu carrito llegó al máximo de 50 líneas.",
    );
  });

  it("se usa con teclado: Tab hasta Sumar y Enter suma", async () => {
    const user = userEvent.setup();
    renderWithProviders(<VariantQtyPicker variants={VARIANTS} onAdd={vi.fn()} />);

    // Quitar uno de Chocolate starts disabled, so the first stop is Sumar.
    await user.tab();
    expect(screen.getByRole("button", { name: "Sumar uno de Chocolate" })).toHaveFocus();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");

    expect(screen.getByTestId("qty-v1")).toHaveTextContent("2");
    expect(screen.getByRole("button", { name: "Agregar 2 al carrito" })).toBeEnabled();
  });
});
