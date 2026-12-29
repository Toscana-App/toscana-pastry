import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test-utils";
import RegistrationForm from "./RegistrationForm";

const h = vi.hoisted(() => ({
  register: vi.fn(),
  routerReplace: vi.fn(),
  toastSuccess: vi.fn(),
}));

vi.mock("@/services/authService", () => ({
  authService: {
    register: (...a: unknown[]) => h.register(...a),
  },
}));

vi.mock("goey-toast", () => ({
  gooeyToast: {
    success: (...a: unknown[]) => h.toastSuccess(...a),
    error: vi.fn(),
  },
}));

vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),

  useRouter: () => ({ replace: h.routerReplace }),
  useSearchParams: () => new URLSearchParams(),
}));

const STRONG = "CabraVieja#47tostado";
const WEAK = "password1";

function fillEmail() {
  fireEvent.change(screen.getByTestId("register-email"), {
    target: { value: "gaspar@toscana.pa" },
  });
}

function fillPassword(password: string) {
  fireEvent.change(screen.getByTestId("register-password"), {
    target: { value: password },
  });
}

function fillConfirm(password: string) {
  fireEvent.change(screen.getByTestId("register-confirm"), {
    target: { value: password },
  });
}

function submitButton() {
  return screen.getByRole("button", { name: /Crear cuenta/ });
}

describe("RegistrationForm", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    h.register.mockResolvedValue({
      user_id: "u1",
      email: "gaspar@toscana.pa",
      role: "customer",
      state: "registered",
    });
  });

  it("submit deshabilitado en el estado inicial", () => {
    renderWithProviders(<RegistrationForm />);
    expect(submitButton()).toBeDisabled();
  });

  it("doble ingreso: contraseñas diferentes → error + submit bloqueado (no avanza)", () => {
    renderWithProviders(<RegistrationForm />);
    fillEmail();
    fillPassword(STRONG);
    fillConfirm("OtraCosa#2026");

    expect(screen.getByText("Las contraseñas no coinciden")).toBeInTheDocument();
    expect(submitButton()).toBeDisabled();
    // Forzar el submit tampoco avanza.
    fireEvent.click(submitButton());
    expect(h.register).not.toHaveBeenCalled();
  });

  it("doble ingreso idéntico + contraseña fuerte → habilita y registra", async () => {
    renderWithProviders(<RegistrationForm />);
    fillEmail();
    fillPassword(STRONG);
    expect(submitButton()).toBeDisabled(); // falta confirmar
    fillConfirm(STRONG);

    expect(await waitFor(() => expect(submitButton()).toBeEnabled()));

    await act(async () => {
      fireEvent.click(submitButton());
    });

    expect(h.register).toHaveBeenCalledTimes(1);
    expect(h.register).toHaveBeenCalledWith({
      email: "gaspar@toscana.pa",
      password: STRONG,
    });
    expect(h.toastSuccess).toHaveBeenCalled();
    expect(h.routerReplace).toHaveBeenCalledWith("/");
  });

  it("contraseña débil (score < 3): submit bloqueado incluso con confirm idéntica", () => {
    renderWithProviders(<RegistrationForm />);
    fillEmail();
    fillPassword(WEAK);
    fillConfirm(WEAK);

    expect(submitButton()).toBeDisabled();
    fireEvent.click(submitButton());
    expect(h.register).not.toHaveBeenCalled();
  });

  it("contraseña de 7 caracteres: bloqueada por longitud", () => {
    renderWithProviders(<RegistrationForm />);
    fillEmail();
    fillPassword("xK9!mQ2");
    fillConfirm("xK9!mQ2");
    expect(submitButton()).toBeDisabled();
  });

  it("sin email: bloqueado", () => {
    renderWithProviders(<RegistrationForm />);
    fillPassword(STRONG);
    fillConfirm(STRONG);
    expect(submitButton()).toBeDisabled();
  });

  it("no pide nombre y usa el copy pedido en repetir contraseña y footer", () => {
    renderWithProviders(<RegistrationForm />);
    expect(screen.queryByLabelText(/nombre/i)).not.toBeInTheDocument();
    expect(
      screen.getByPlaceholderText("Ingresar nuevamente la contraseña"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ingresá aquí" })).toHaveAttribute(
      "href",
      "/login",
    );
  });

  it("muestra el logo horizontal dentro de la card", () => {
    renderWithProviders(<RegistrationForm />);
    expect(screen.getByRole("img", { name: "Toscana" })).toBeInTheDocument();
  });

  it("email ya registrado: muestra el error del backend en el campo email", async () => {
    const { ApiError } = await import("@/lib/api");
    h.register.mockRejectedValue(
      new ApiError(400, "email_already_registered", {
        detail: {
          code: "email_already_registered",
          message: "Ese email ya tiene una cuenta.",
        },
      }),
    );

    renderWithProviders(<RegistrationForm />);
    fillEmail();
    fillPassword(STRONG);
    fillConfirm(STRONG);
    await waitFor(() => expect(submitButton()).toBeEnabled());

    await act(async () => {
      fireEvent.click(submitButton());
    });

    expect(
      await screen.findByText("Ese email ya tiene una cuenta."),
    ).toBeInTheDocument();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("meter: muestra feedback en vivo bajo el input de contraseña", () => {
    vi.useFakeTimers();
    renderWithProviders(<RegistrationForm />);
    fillEmail();
    fillPassword(WEAK);
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(screen.getByTestId("strength-label")).toBeInTheDocument();
    vi.useRealTimers();
  });
});
