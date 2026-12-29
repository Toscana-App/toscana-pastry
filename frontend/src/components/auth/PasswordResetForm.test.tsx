import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api";
import { renderWithProviders } from "@/test-utils";
import PasswordResetForm from "./PasswordResetForm";

const h = vi.hoisted(() => ({
  reset: vi.fn(),
  toastSuccess: vi.fn(),
}));

vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

vi.mock("@/services/authService", () => ({
  authService: {
    resetPassword: (...a: unknown[]) => h.reset(...a),
  },
}));

vi.mock("goey-toast", () => ({
  gooeyToast: {
    success: (...a: unknown[]) => h.toastSuccess(...a),
    error: vi.fn(),
  },
}));

const STRONG = "CabraVieja#47tostado";
const WEAK = "password1";
const TOKEN = "tok-1234567890";

describe("PasswordResetForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.reset.mockResolvedValue({ reset: true });
  });

  it("doble ingreso: contraseñas diferentes → bloqueado", () => {
    renderWithProviders(<PasswordResetForm token={TOKEN} />);
    fireEvent.change(screen.getByTestId("reset-password"), {
      target: { value: STRONG },
    });
    fireEvent.change(screen.getByTestId("reset-confirm"), {
      target: { value: "Distinta#2026" },
    });

    expect(screen.getByText("Las contraseñas no coinciden")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Actualizar contraseña/ }),
    ).toBeDisabled();
    expect(h.reset).not.toHaveBeenCalled();
  });

  it("contraseña débil: bloqueado aunque esté confirmada", () => {
    renderWithProviders(<PasswordResetForm token={TOKEN} />);
    fireEvent.change(screen.getByTestId("reset-password"), {
      target: { value: WEAK },
    });
    fireEvent.change(screen.getByTestId("reset-confirm"), {
      target: { value: WEAK },
    });

    expect(
      screen.getByRole("button", { name: /Actualizar contraseña/ }),
    ).toBeDisabled();
  });

  it("fuerte + idénticas: envía token y nueva contraseña", async () => {
    renderWithProviders(<PasswordResetForm token={TOKEN} />);
    fireEvent.change(screen.getByTestId("reset-password"), {
      target: { value: STRONG },
    });
    fireEvent.change(screen.getByTestId("reset-confirm"), {
      target: { value: STRONG },
    });
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /Actualizar contraseña/ }),
      ).toBeEnabled(),
    );

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Actualizar contraseña/ }));
    });

    expect(h.reset).toHaveBeenCalledWith(TOKEN, STRONG);
    await screen.findByTestId("reset-done");
    expect(h.toastSuccess).toHaveBeenCalled();
  });

  it("token inválido (400): mensaje claro, sin estado de éxito", async () => {
    h.reset.mockRejectedValue(
      new ApiError(400, "invalid_token", {
        detail: {
          code: "invalid_token",
          message:
            "El enlace de recuperación es inválido o expiró. Solicitá uno nuevo.",
        },
      }),
    );
    renderWithProviders(<PasswordResetForm token="tok-invalido" />);
    fireEvent.change(screen.getByTestId("reset-password"), {
      target: { value: STRONG },
    });
    fireEvent.change(screen.getByTestId("reset-confirm"), {
      target: { value: STRONG },
    });
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /Actualizar contraseña/ }),
      ).toBeEnabled(),
    );

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /Actualizar contraseña/ }));
    });

    expect(
      await screen.findByText(
        "El enlace es inválido o ya expiró. Solicitá uno nuevo.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("reset-done")).toBeNull();
  });
});
