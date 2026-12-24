import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import OnboardingChoicePage from "./page";

const h = vi.hoisted(() => ({
  routerPush: vi.fn(),
  routerReplace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: h.routerPush,
    replace: h.routerReplace,
  }),
}));

beforeEach(() => {
  h.routerPush.mockClear();
  h.routerReplace.mockClear();
});

describe("OnboardingChoicePage", () => {
  it("muestra el título y la pregunta de tipo de cliente", () => {
    renderWithProviders(<OnboardingChoicePage />);
    expect(screen.getByRole("heading", { name: "Tu cuenta" })).toBeTruthy();
    expect(
      screen.getByText("¿Qué tipo de cliente sos?")
    ).toBeTruthy();
  });

  it("muestra dos tarjetas radio con label y descripción, sin el wording viejo", () => {
    renderWithProviders(<OnboardingChoicePage />);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(2);
    expect(screen.getByRole("radio", { name: /Consumidor Final/ })).toBeTruthy();
    expect(screen.getByRole("radio", { name: /Comercio/ })).toBeTruthy();
    expect(
      screen.getByText(/particulares que realizan un pedido/i)
    ).toBeTruthy();
    expect(screen.getByText(/Sin monto mínimo/i)).toBeTruthy();
    expect(screen.getByText(/monto mínimo de pedido/i)).toBeTruthy();
    expect(
      screen.getByText(/autorización de la administración de la pastelería/i)
    ).toBeTruthy();
    expect(screen.queryByText(/Quiero comprar/i)).toBeNull();
    expect(screen.queryByText(/Quiero vender/i)).toBeNull();
  });

  it("los títulos de las opciones usan fg, no fg.muted, sin seleccionar", () => {
    const { container } = renderWithProviders(<OnboardingChoicePage />);
    const labels = Array.from(container.querySelectorAll("span")).filter(
      (el) =>
        el.textContent?.includes("Consumidor Final") ||
        el.textContent?.includes("Comercio"),
    );
    expect(labels).toHaveLength(2);
    for (const label of labels) {
      expect(getComputedStyle(label).color).toBe("var(--chakra-colors-fg)");
    }
  });

  it("tiene Continuar deshabilitado hasta seleccionar una opción", () => {
    renderWithProviders(<OnboardingChoicePage />);
    const continueButton = screen.getByTestId("choice-continue");
    expect(continueButton).toBeDisabled();
  });

  it("selecciona Consumidor Final, habilita Continuar y navega al onboarding personal", async () => {
    const user = userEvent.setup();
    renderWithProviders(<OnboardingChoicePage />);
    await user.click(screen.getByRole("radio", { name: /Consumidor Final/ }));
    const continueButton = screen.getByTestId("choice-continue");
    expect(continueButton).toBeEnabled();
    await user.click(continueButton);
    expect(h.routerPush).toHaveBeenCalledWith("/onboarding/personal");
  });

  it("selecciona Comercio, habilita Continuar y navega al onboarding de negocio", async () => {
    const user = userEvent.setup();
    renderWithProviders(<OnboardingChoicePage />);
    await user.click(screen.getByRole("radio", { name: /Comercio/ }));
    const continueButton = screen.getByTestId("choice-continue");
    expect(continueButton).toBeEnabled();
    await user.click(continueButton);
    expect(h.routerPush).toHaveBeenCalledWith("/onboarding/business");
  });
});
