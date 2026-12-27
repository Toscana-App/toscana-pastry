import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import BusinessStatusPage from "./page";

const h = vi.hoisted(() => ({
  getMyBusinessApplication: vi.fn(),
  clearSession: vi.fn(),
  routerPush: vi.fn(),
  routerReplace: vi.fn(),
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    getMyBusinessApplication: h.getMyBusinessApplication,
    clearSession: h.clearSession,
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: h.routerPush,
    replace: h.routerReplace,
  }),
}));

const PENDING = {
  id: "b1",
  user_id: "u1",
  status: "pending",
  first_name: "Gaspar",
  last_name: "Spalla",
  dni: "35161234",
  street_line_1: "Av. Belgrano 1234",
  city: "Río Tercero",
  created_at: "2026-12-01T10:00:00Z",
  decided_at: null,
};

const REJECTED = { ...PENDING, id: "b2", status: "rejected" };

beforeEach(() => {
  vi.clearAllMocks();
});

describe("F5 — estado de la solicitud de negocio", () => {
  it("pending muestra el título de revisión y el aviso", async () => {
    h.getMyBusinessApplication.mockResolvedValue(PENDING);
    renderWithProviders(<BusinessStatusPage />);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Tu solicitud está en revisión",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Te avisaremos cuando tu cuenta esté lista."),
    ).toBeInTheDocument();
  });

  it("pending ofrece Salir para no dejar la pantalla sin salida", async () => {
    h.getMyBusinessApplication.mockResolvedValue(PENDING);
    renderWithProviders(<BusinessStatusPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Salir" }));
    expect(h.clearSession).toHaveBeenCalled();
    expect(h.routerReplace).toHaveBeenCalledWith("/login");
  });

  it("rejected muestra los botones Volver a intentar y Salir", async () => {
    h.getMyBusinessApplication.mockResolvedValue(REJECTED);
    renderWithProviders(<BusinessStatusPage />);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Tu solicitud fue rechazada",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Volver a intentar" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Salir" })).toBeInTheDocument();
  });

  it("Volver a intentar navega a /onboarding/business", async () => {
    h.getMyBusinessApplication.mockResolvedValue(REJECTED);
    renderWithProviders(<BusinessStatusPage />);
    await screen.findByRole("button", { name: "Volver a intentar" });
    await userEvent.click(
      screen.getByRole("button", { name: "Volver a intentar" }),
    );
    expect(h.routerPush).toHaveBeenCalledWith("/onboarding/business");
  });

  it("Salir limpia la sesión y va a /login", async () => {
    h.getMyBusinessApplication.mockResolvedValue(REJECTED);
    renderWithProviders(<BusinessStatusPage />);
    await screen.findByRole("button", { name: "Salir" });
    await userEvent.click(screen.getByRole("button", { name: "Salir" }));
    expect(h.clearSession).toHaveBeenCalled();
    expect(h.routerReplace).toHaveBeenCalledWith("/login");
  });

  it("sin solicitud (null) redirige a /onboarding/choice sin renderizar", async () => {
    h.getMyBusinessApplication.mockResolvedValue(null);
    const { container } = renderWithProviders(<BusinessStatusPage />);
    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/onboarding/choice"),
    );
    expect(
      screen.queryByRole("heading", { name: /solicitud/i }),
    ).toBeNull();
    expect(container).toBeEmptyDOMElement();
  });
});