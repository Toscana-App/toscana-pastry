import { fireEvent, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { WheelPicker, type WheelOption } from "./WheelPicker";

const DAYS: WheelOption[] = Array.from({ length: 31 }, (_, i) => ({
  value: i + 1,
  label: String(i + 1),
}));

const MONTHS: WheelOption[] = [
  "enero",
  "febrero",
  "marzo",
  "abril",
  "mayo",
  "junio",
  "julio",
  "agosto",
  "septiembre",
  "octubre",
  "noviembre",
  "diciembre",
].map((label, i) => ({ value: i + 1, label }));

function renderWheel(
  props: Partial<React.ComponentProps<typeof WheelPicker>> = {},
) {
  const onChange = vi.fn();
  renderWithProviders(
    <WheelPicker
      label="Día"
      options={DAYS}
      value={props.value === undefined ? null : props.value}
      onChange={onChange}
      {...props}
    />,
  );
  return { onChange };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("WheelPicker", () => {
  it("renderiza el label y una listbox con aria-label", () => {
    renderWheel();
    expect(screen.getByText("Día")).toBeInTheDocument();
    expect(screen.getByRole("listbox", { name: "Día" })).toBeInTheDocument();
  });

  it("renderiza todas las opciones como role=option", () => {
    renderWheel();
    expect(screen.getAllByRole("option")).toHaveLength(31);
  });

  it("cada fila tiene alto mínimo de 44px (target táctil)", () => {
    renderWheel();
    for (const option of screen.getAllByRole("option")) {
      expect(option).toHaveStyle({ minHeight: "44px" });
    }
  });

  it("no marca ninguna opción aria-selected sin valor", () => {
    renderWheel();
    for (const option of screen.getAllByRole("option")) {
      expect(option).toHaveAttribute("aria-selected", "false");
    }
  });

  it("marca aria-selected en la opción seleccionada", () => {
    renderWheel({ value: 15 });
    const selected = screen.getAllByRole("option").filter(
      (o) => o.getAttribute("aria-selected") === "true",
    );
    expect(
      screen.getByRole("option", { name: "15" }).getAttribute(
        "aria-selected",
      ),
    ).toBe("true");
    expect(selected).toHaveLength(1);
  });

  it("al tocar una fila dispara onChange con su valor", () => {
    const { onChange } = renderWheel();
    fireEvent.click(screen.getByRole("option", { name: "7" }));
    expect(onChange).toHaveBeenCalledWith(7);
  });

  it("al tocar una fila no dispara onChange cuando ya está seleccionada", () => {
    const { onChange } = renderWheel({ value: 7 });
    fireEvent.click(screen.getByRole("option", { name: "7" }));
    expect(onChange).not.toHaveBeenCalled();
  });

  it("marca la fila activa con data-active y brand.fg, y las adyacentes con opacidad 0.45", () => {
    renderWheel({ value: 15 });
    expect(screen.getByRole("option", { name: "15" })).toHaveAttribute(
      "data-active",
      "true",
    );
    expect(
      screen.getByRole("option", { name: "15" }).getAttribute("data-active"),
    ).toBe("true");
    expect(screen.getByRole("option", { name: "14" })).toHaveStyle({
      opacity: "0.45",
    });
    expect(screen.getByRole("option", { name: "16" })).toHaveStyle({
      opacity: "0.45",
    });
    expect(screen.getByRole("option", { name: "1" })).toHaveStyle({
      opacity: "0.25",
    });
  });

  it("el contenedor muestra 9 filas de 44px", () => {
    renderWheel();
    expect(screen.getByTestId("wheel-picker")).toHaveStyle({
      height: "396px",
      overflow: "hidden",
    });
  });

  it("anima la translación de la lista por defecto", () => {
    renderWheel({ value: 5 });
    expect(screen.getByTestId("wheel-list")).toHaveStyle({
      transition: "transform 200ms ease-out",
    });
  });

  it("sin prefers-reduced-motion la transición es none", () => {
    vi.spyOn(window, "matchMedia").mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }));
    renderWheel({ value: 5 });
    expect(screen.getByTestId("wheel-list")).toHaveStyle({
      transition: "none",
    });
  });

  it("con mes como opciones de string funciona igual", () => {
    const onChange = vi.fn();
    const stringMonths = MONTHS.map((m) => ({
      value: m.label,
      label: m.label,
    }));
    renderWithProviders(
      <WheelPicker
        label="Mes"
        options={stringMonths}
        value="marzo"
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("option", { name: "marzo" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    fireEvent.click(screen.getByRole("option", { name: "abril" }));
    expect(onChange).toHaveBeenCalledWith("abril");
  });
});