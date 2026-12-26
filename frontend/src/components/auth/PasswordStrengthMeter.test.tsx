import { screen, act } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test-utils";
import PasswordStrengthMeter from "./PasswordStrengthMeter";

describe("PasswordStrengthMeter", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("no renderiza nada con valor vacío", () => {
    const { container } = renderWithProviders(<PasswordStrengthMeter value="" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("con el primer carácter y después del debounce muestra el meter", () => {
    const { container } = renderWithProviders(<PasswordStrengthMeter value="1" />);
    // El estado inicial (useState(value)) ya pinta el meter con el primer carácter.
    expect(screen.getByTestId("strength-label")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(300);
    });

    expect(screen.getByTestId("strength-label")).toBeInTheDocument();
    expect(
      screen.getByRole("progressbar", { name: "Fortaleza de la contraseña" }),
    ).toHaveAttribute("aria-valuenow", "0");
    // Feedback en español, no inglés.
    expect(screen.getByTestId("strength-feedback").textContent).toBeTruthy();
    expect(container.textContent).not.toMatch(new RegExp("\\btoo weak\\b", "i"));
  });

  it("password fuerte: label 'Fuerte', aria-valuenow 4, estado ok", () => {
    renderWithProviders(<PasswordStrengthMeter value="CabraVieja#47tostado" />);
    act(() => {
      vi.advanceTimersByTime(300);
    });

    const label = screen.getByTestId("strength-label");
    expect(label).toHaveTextContent("Fuerte");
    expect(
      screen.getByRole("progressbar", { name: "Fortaleza de la contraseña" }),
    ).toHaveAttribute("aria-valuenow", "4");
    expect(screen.getByTestId("strength-ok")).toBeInTheDocument();
  });

  it("password débil: label 'Muy débil', sin estado ok", () => {
    renderWithProviders(<PasswordStrengthMeter value="password1" />);
    act(() => {
      vi.advanceTimersByTime(300);
    });

    expect(screen.getByTestId("strength-label")).toHaveTextContent("Muy débil");
    expect(screen.queryByTestId("strength-ok")).toBeNull();
  });

  it("re-evalúa al cambiar el valor (debounce reinicia)", () => {
    const { rerender } = renderWithProviders(<PasswordStrengthMeter value="password1" />);
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(screen.getByTestId("strength-label")).toHaveTextContent("Muy débil");

    rerender(<PasswordStrengthMeter value="CabraVieja#47tostado" />);
    // Antes del nuevo debounce sigue el valor anterior...
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(screen.getByTestId("strength-label")).toHaveTextContent("Fuerte");
  });

  it("identity: la contraseña derivada del email no puntúa mejor que sin identity", () => {
    const without = renderWithProviders(<PasswordStrengthMeter value="Gaspar2026" />);
    act(() => {
      vi.advanceTimersByTime(300);
    });
    const base = Number(
      screen
        .getByRole("progressbar", { name: "Fortaleza de la contraseña" })
        .getAttribute("aria-valuenow"),
    );
    without.unmount();

    renderWithProviders(
      <PasswordStrengthMeter
        value="Gaspar2026"
        identity={["gaspar@toscana.pa"]}
      />,
    );
    act(() => {
      vi.advanceTimersByTime(300);
    });
    const derived = Number(
      screen
        .getByRole("progressbar", { name: "Fortaleza de la contraseña" })
        .getAttribute("aria-valuenow"),
    );
    expect(derived).toBeLessThanOrEqual(base);
  });
});
