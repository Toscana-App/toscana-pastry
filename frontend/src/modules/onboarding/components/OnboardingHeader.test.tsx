import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { OnboardingHeader } from "./OnboardingHeader";

describe("OnboardingHeader", () => {
  it("con un solo paso no renderiza header", () => {
    renderWithProviders(<OnboardingHeader step={1} total={1} />);
    expect(screen.queryByRole("banner")).not.toBeInTheDocument();
    expect(screen.queryByText(/Paso/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("onboarding-progress")).not.toBeInTheDocument();
  });

  it("con varios pasos muestra el contador sin repetir el logo del navbar", () => {
    renderWithProviders(<OnboardingHeader step={2} total={4} />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("Paso 2 de 4")).toBeInTheDocument();
    expect(screen.getByTestId("onboarding-progress")).toBeInTheDocument();
  });
});
