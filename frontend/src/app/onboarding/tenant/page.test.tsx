import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import TenantOnboardingPage from "./page";

const h = vi.hoisted(() => ({
  getTenant: vi.fn(),
  createTenant: vi.fn(),
  routerReplace: vi.fn(),
  toastSuccess: vi.fn(),
  toastError: vi.fn(),
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    getTenant: h.getTenant,
    createTenant: h.createTenant,
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: h.routerReplace }),
}));

vi.mock("goey-toast", () => ({
  gooeyToast: { success: h.toastSuccess, error: h.toastError },
}));

function notFound() {
  return Promise.reject(new ApiError(404, "Tenant not found"));
}

function unauthorized() {
  return Promise.reject(new ApiError(401, "Unauthorized"));
}

function createdTenant() {
  return Promise.resolve({
    tenant: {
      id: "t1",
      user_id: "u1",
      name: "Repostería La Flor",
      currency: "ARS",
      city: null,
    },
  });
}

async function renderWizard() {
  h.getTenant.mockReturnValue(notFound());
  renderWithProviders(<TenantOnboardingPage />);
  await screen.findByRole("heading", { level: 1 });
}

async function goToStep2(name = "Repostería La Flor") {
  await renderWizard();
  fireEvent.change(screen.getByTestId("field-step-input"), {
    target: { value: name },
  });
  fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
  await screen.findByRole("heading", {
    level: 1,
    name: "¿En qué ciudad está tu local?",
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  h.createTenant.mockResolvedValue(createdTenant());
});

describe("D8 — mount guard", () => {
  it("con 401 redirige a /login", async () => {
    h.getTenant.mockReturnValue(unauthorized());
    renderWithProviders(<TenantOnboardingPage />);
    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/login"),
    );
  });

  it("con 200 redirige a / (tenant ya configurado)", async () => {
    h.getTenant.mockResolvedValue(createdTenant());
    renderWithProviders(<TenantOnboardingPage />);
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
  });

  it("con 404 muestra el wizard", async () => {
    h.getTenant.mockReturnValue(notFound());
    renderWithProviders(<TenantOnboardingPage />);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "¿Cómo se llama tu negocio?",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Paso 1 de 2")).toBeInTheDocument();
  });
});

describe("D9 — validación del nombre", () => {
  it("con nombre vacío el CTA queda deshabilitado", async () => {
    await renderWizard();
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("el input limita el nombre a 120 caracteres", async () => {
    await renderWizard();
    expect(screen.getByTestId("field-step-input")).toHaveAttribute(
      "maxLength",
      "120",
    );
  });

  it("muestra error inline con aria-live cuando el nombre es inválido", async () => {
    await renderWizard();
    const input = screen.getByTestId("field-step-input");
    fireEvent.change(input, { target: { value: "   " } });
    const error = screen.getByTestId("field-step-error");
    expect(error).toHaveTextContent("Ingresá el nombre de tu negocio.");
    expect(error).toHaveAttribute("aria-live", "polite");
    expect(error).toHaveAttribute("role", "alert");
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("con nombre válido habilita el CTA y avanza al paso 2", async () => {
    await renderWizard();
    fireEvent.change(screen.getByTestId("field-step-input"), {
      target: { value: "Repostería La Flor" },
    });
    const cta = screen.getByRole("button", { name: "Continuar" });
    expect(cta).toBeEnabled();
    fireEvent.click(cta);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "¿En qué ciudad está tu local?",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText("Paso 2 de 2")).toBeInTheDocument();
  });
});

describe("D10 — paso 2 (ciudad opcional)", () => {
  it("'Saltar este paso' completa con city=null", async () => {
    await goToStep2();
    fireEvent.click(screen.getByTestId("tenant-skip-step"));
    await waitFor(() =>
      expect(h.createTenant).toHaveBeenCalledWith({
        name: "Repostería La Flor",
        city: null,
      }),
    );
  });

  it("'Listo, empezar' con ciudad vacía crea con city=null", async () => {
    await goToStep2();
    fireEvent.click(screen.getByRole("button", { name: "Listo, empezar" }));
    await waitFor(() =>
      expect(h.createTenant).toHaveBeenCalledWith({
        name: "Repostería La Flor",
        city: null,
      }),
    );
  });

  it("'Listo, empezar' con ciudad carga la ciudad", async () => {
    await goToStep2();
    const inputs = screen.getAllByTestId("field-step-input");
    fireEvent.change(inputs[inputs.length - 1], {
      target: { value: "Río Tercero" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Listo, empezar" }));
    await waitFor(() =>
      expect(h.createTenant).toHaveBeenCalledWith({
        name: "Repostería La Flor",
        city: "Río Tercero",
      }),
    );
  });
});

describe("D11 — completar y skip global", () => {
  it("POST exitoso muestra toast y redirige a /", async () => {
    await goToStep2();
    fireEvent.click(screen.getByTestId("tenant-skip-step"));
    await waitFor(() =>
      expect(h.toastSuccess).toHaveBeenCalledWith("¡Todo listo!", {
        description: "Tu negocio quedó configurado.",
      }),
    );
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
  });

  it("POST 409 redirige a / sin toast de error", async () => {
    h.createTenant.mockRejectedValue(new ApiError(409, "Already exists"));
    await goToStep2();
    fireEvent.click(screen.getByTestId("tenant-skip-step"));
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
    expect(h.toastError).not.toHaveBeenCalled();
  });

  it("POST con error muestra toast de error y sigue en el wizard", async () => {
    h.createTenant.mockRejectedValue(new ApiError(500, "Boom"));
    await goToStep2();
    fireEvent.click(screen.getByTestId("tenant-skip-step"));
    await waitFor(() =>
      expect(h.toastError).toHaveBeenCalledWith(
        "No pudimos guardar tu negocio. Probá de nuevo.",
      ),
    );
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("'Configurar más tarde' redirige a / sin crear tenant", async () => {
    await goToStep2();
    fireEvent.click(screen.getByTestId("onboarding-skip"));
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
    expect(h.createTenant).not.toHaveBeenCalled();
  });
});

describe("D13 — 375px", () => {
  function renderAt375() {
    h.getTenant.mockReturnValue(notFound());
    return renderWithProviders(
      <div style={{ width: 375, overflowX: "hidden" }} data-testid="viewport-375">
        <TenantOnboardingPage />
      </div>,
    );
  }

  it("paso 1: sin overflow horizontal y CTA/footer >= 44px", async () => {
    renderAt375();
    await screen.findByRole("heading", { level: 1 });
    const viewport = screen.getByTestId("viewport-375");
    expect(viewport.scrollWidth).toBeLessThanOrEqual(375);
    expect(screen.getByRole("button", { name: "Continuar" })).toHaveStyle({
      minHeight: "44px",
    });
    expect(screen.getByTestId("onboarding-skip")).toHaveStyle({
      minHeight: "44px",
    });
  });

  it("paso 2: sin overflow horizontal y botones >= 44px", async () => {
    h.getTenant.mockReturnValue(notFound());
    renderWithProviders(
      <div style={{ width: 375, overflowX: "hidden" }} data-testid="viewport-375">
        <TenantOnboardingPage />
      </div>,
    );
    await screen.findByRole("heading", { level: 1 });
    fireEvent.change(screen.getByTestId("field-step-input"), {
      target: { value: "Repostería La Flor" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
    await screen.findByRole("heading", {
      level: 1,
      name: "¿En qué ciudad está tu local?",
    });
    const viewport = screen.getByTestId("viewport-375");
    expect(viewport.scrollWidth).toBeLessThanOrEqual(375);
    for (const name of ["Saltar este paso", "Listo, empezar", "Atrás"]) {
      expect(screen.getByRole("button", { name })).toHaveStyle({
        minHeight: "44px",
      });
    }
    expect(screen.getByTestId("onboarding-skip")).toHaveStyle({
      minHeight: "44px",
    });
  });
});