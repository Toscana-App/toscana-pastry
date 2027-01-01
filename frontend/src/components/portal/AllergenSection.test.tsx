import { screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { AllergenSection } from "./AllergenSection";

const NOTICE = "Elaborado en un ambiente donde se manipulan frutos secos, huevo y leche. Puede contener trazas.";

describe("AllergenSection", () => {
  it("lists what the product contains and the trace notice", () => {
    renderWithProviders(<AllergenSection allergens={["egg", "tree_nuts"]} reviewed notice={NOTICE} />);

    const section = screen.getByRole("region", { name: "Qué contiene" });
    expect(section).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").map((i) => i.textContent)).toEqual([
      "Frutos secos",
      "Huevo",
    ]);
    expect(screen.getByText(NOTICE)).toBeInTheDocument();
    expect(screen.queryByText(/sin confirmar/)).not.toBeInTheDocument();
  });

  it("says when the allergens are not confirmed yet", () => {
    renderWithProviders(<AllergenSection allergens={["tree_nuts"]} reviewed={false} notice={NOTICE} />);

    expect(screen.getByText("Frutos secos")).toBeInTheDocument();
    expect(screen.getByText("Ingredientes sin confirmar. Consultanos por WhatsApp.")).toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = renderWithProviders(
      <AllergenSection allergens={["milk"]} reviewed notice={NOTICE} />,
    );
    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
