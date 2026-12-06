import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { OptionGrid } from "./OptionGrid";

const OPTIONS = [
  { value: "torta", label: "Tortas" },
  { value: "facturas", label: "Facturas" },
];

describe("OptionGrid (D12)", () => {
  it("expone un radiogroup con role=radio y aria-checked por card", () => {
    renderWithProviders(
      <OptionGrid options={OPTIONS} value={null} onChange={() => {}} ariaLabel="Categoría" />,
    );

    expect(screen.getByRole("radiogroup", { name: "Categoría" })).toBeInTheDocument();
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(2);
    expect(radios[0]).toHaveAttribute("aria-checked", "false");
    expect(radios[1]).toHaveAttribute("aria-checked", "false");
  });

  it("el clic selecciona la card y llama a onChange", () => {
    const onChange = vi.fn();
    renderWithProviders(
      <OptionGrid options={OPTIONS} value={null} onChange={onChange} ariaLabel="Categoría" />,
    );

    fireEvent.click(screen.getAllByRole("radio")[1]);
    expect(onChange).toHaveBeenCalledWith("facturas");
  });

  it("la card seleccionada marca aria-checked=true y la demás false", () => {
    renderWithProviders(
      <OptionGrid options={OPTIONS} value="torta" onChange={() => {}} ariaLabel="Categoría" />,
    );
    const radios = screen.getAllByRole("radio");
    expect(radios[0]).toHaveAttribute("aria-checked", "true");
    expect(radios[1]).toHaveAttribute("aria-checked", "false");
  });

  it("la card seleccionada expone el check-circle (estado activo nunca solo color)", () => {
    renderWithProviders(
      <OptionGrid options={OPTIONS} value="facturas" onChange={() => {}} ariaLabel="Categoría" />,
    );

    const checks = screen.getAllByTestId("option-check");
    expect(checks).toHaveLength(1);
    const selectedCard = screen.getAllByTestId("option-card")[1];
    expect(selectedCard).toHaveAttribute("data-selected", "true");
    expect(selectedCard).toContainElement(checks[0]);
  });

  it("las flechas navegan el radiogroup y seleccionan", () => {
    const onChange = vi.fn();
    renderWithProviders(
      <OptionGrid options={OPTIONS} value="torta" onChange={onChange} ariaLabel="Categoría" />,
    );

    fireEvent.keyDown(screen.getAllByRole("radio")[0], { key: "ArrowDown" });
    expect(onChange).toHaveBeenCalledWith("facturas");
  });

  it("en modo multiple usa role=group y checkboxes", () => {
    renderWithProviders(
      <OptionGrid
        options={OPTIONS}
        value={["torta"]}
        onChange={() => {}}
        multiple
        ariaLabel="Categorías"
      />,
    );

    expect(screen.getByRole("group", { name: "Categorías" })).toBeInTheDocument();
    const checkboxes = screen.getAllByRole("checkbox");
    expect(checkboxes).toHaveLength(2);
    expect(checkboxes[0]).toHaveAttribute("aria-checked", "true");
    expect(checkboxes[1]).toHaveAttribute("aria-checked", "false");
  });
});
