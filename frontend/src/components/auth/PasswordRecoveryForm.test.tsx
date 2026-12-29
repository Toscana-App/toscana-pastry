import { act, fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test-utils";
import PasswordRecoveryForm from "./PasswordRecoveryForm";

const h = vi.hoisted(() => ({
  request: vi.fn(),
  toastSuccess: vi.fn(),
}));

vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock("@/services/authService", () => ({
  authService: {
    requestPasswordRecovery: (...a: unknown[]) => h.request(...a),
  },
}));

vi.mock("goey-toast", () => ({
  gooeyToast: {
    success: (...a: unknown[]) => h.toastSuccess(...a),
    error: vi.fn(),
  },
}));

describe("PasswordRecoveryForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.request.mockResolvedValue({ sent: true });
  });

  it("botón deshabilitado sin email", () => {
    renderWithProviders(<PasswordRecoveryForm />);
    expect(
      screen.getByRole("button", { name: /Enviar enlace de recuperación/ }),
    ).toBeDisabled();
  });

  it("POST /auth/password-recovery con el email normalizado", async () => {
    renderWithProviders(<PasswordRecoveryForm />);
    fireEvent.change(screen.getByTestId("recovery-email"), {
      target: { value: "  Gaspar@Toscana.Pa " },
    });
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: /Enviar enlace de recuperación/ }),
      );
    });

    expect(h.request).toHaveBeenCalledWith("gaspar@toscana.pa");
    expect(h.toastSuccess).toHaveBeenCalled();
    await screen.findByTestId("recovery-sent");
  });

  it("estado de éxito: mensaje genérico (anti-enumeración), igual para email inexistente", async () => {
    h.request.mockResolvedValue({ sent: true });
    renderWithProviders(<PasswordRecoveryForm />);
    fireEvent.change(screen.getByTestId("recovery-email"), {
      target: { value: "nadie@toscana.pa" },
    });
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: /Enviar enlace de recuperación/ }),
      );
    });

    const sent = await screen.findByTestId("recovery-sent");
    expect(sent.textContent).toContain("Verificá tu email");
    expect(sent.textContent).not.toContain("no existe");
  });

  it("error de red: muestra error, no estado de éxito", async () => {
    h.request.mockRejectedValue(new TypeError("Failed to fetch"));
    renderWithProviders(<PasswordRecoveryForm />);
    fireEvent.change(screen.getByTestId("recovery-email"), {
      target: { value: "gaspar@toscana.pa" },
    });
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: /Enviar enlace de recuperación/ }),
      );
    });

    expect(
      await screen.findByText("No pudimos procesar la solicitud. Intentá de nuevo."),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("recovery-sent")).toBeNull();
  });
});
