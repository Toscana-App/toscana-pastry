import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { AllergensEditor } from "./AllergensEditor";

describe("AllergensEditor", () => {
  it("offers the five allergens and saves the checked ones", async () => {
    const onSave = vi.fn(async () => {});
    const user = userEvent.setup();
    renderWithProviders(<AllergensEditor initial={["tree_nuts"]} reviewed={false} onSave={onSave} />);

    for (const label of ["Frutos secos", "Huevo", "Leche", "Gluten", "Soja"]) {
      expect(screen.getByRole("checkbox", { name: label })).toBeInTheDocument();
    }
    expect(screen.getByRole("checkbox", { name: "Frutos secos" })).toBeChecked();
    expect(screen.getByText(/Alérgenos sin revisar/)).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: "Huevo" }));
    await user.click(screen.getByRole("button", { name: "Guardar alérgenos" }));

    await waitFor(() => expect(onSave).toHaveBeenCalledWith(["tree_nuts", "egg"]));
  });

  it("says when saving fails", async () => {
    const onSave = vi.fn(async () => {
      throw new Error("offline");
    });
    const user = userEvent.setup();
    renderWithProviders(<AllergensEditor initial={[]} reviewed onSave={onSave} />);

    await user.click(screen.getByRole("button", { name: "Guardar alérgenos" }));

    expect(
      await screen.findByText("No se pudieron guardar los alérgenos. Intentá de nuevo."),
    ).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = renderWithProviders(
      <AllergensEditor initial={[]} reviewed onSave={vi.fn(async () => {})} />,
    );
    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
