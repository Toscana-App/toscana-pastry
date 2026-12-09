import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import PersonalOnboardingPage from "./page";

// E.164 con código de país (mismo formato que el checkout).
const PHONE_E164 = "+54" + "3571499595";

const h = vi.hoisted(() => ({
  getMyProfile: vi.fn(),
  updateMyProfile: vi.fn(),
  createMyAddress: vi.fn(),
  routerReplace: vi.fn(),
  toastSuccess: vi.fn(),
  toastError: vi.fn(),
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    getMyProfile: h.getMyProfile,
    updateMyProfile: h.updateMyProfile,
  };
});

vi.mock("@/services/ordersService", () => ({
  createMyAddress: h.createMyAddress,
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: h.routerReplace }),
}));

vi.mock("goey-toast", () => ({
  gooeyToast: { success: h.toastSuccess, error: h.toastError },
}));

const INCOMPLETE = {
  first_name: null,
  last_name: null,
  birthdate: null,
  phone: null,
  onboarding_complete: false,
};

const COMPLETE = {
  first_name: "Gaspar",
  last_name: "Spalla",
  birthdate: "1990-04-12",
  phone: PHONE_E164,
  onboarding_complete: true,
};

function unauthorized() {
  return Promise.reject(new ApiError(401, "Unauthorized"));
}

async function renderWizard() {
  h.getMyProfile.mockResolvedValue(INCOMPLETE);
  renderWithProviders(<PersonalOnboardingPage />);
  await screen.findByRole("heading", { level: 1 });
}

async function goToStep2() {
  await renderWizard();
  const [first, last] = screen.getAllByTestId("field-step-input");
  await userEvent.type(first, "Gaspar");
  await userEvent.type(last, "Spalla");
  await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
  await screen.findByRole("heading", {
    level: 1,
    name: "Fecha de nacimiento",
  });
}

async function selectWheel(label: string, optionName: string) {
  const wheel = screen.getByRole("listbox", { name: label });
  await userEvent.click(within(wheel).getByRole("option", { name: optionName }));
}

async function goToStep3() {
  await goToStep2();
  await selectWheel("Día", "12");
  await selectWheel("Mes", "abril");
  await selectWheel("Año", "1990");
  await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
  await screen.findByRole("heading", { level: 1, name: "Teléfono" });
}

async function goToStep4() {
  await goToStep3();
  await userEvent.type(
    screen.getByTestId("field-step-input"),
    "3571 499595",
  );
  await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
  await screen.findByRole("heading", {
    level: 1,
    name: "Dirección de entrega",
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  h.updateMyProfile.mockResolvedValue(COMPLETE);
  h.createMyAddress.mockResolvedValue({ address: { id: "a1" } });
});

describe("D12/D13 — mount guard", () => {
  it("con 401 redirige a /login", async () => {
    h.getMyProfile.mockReturnValue(unauthorized());
    renderWithProviders(<PersonalOnboardingPage />);
    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith("/login"),
    );
  });

  it("con perfil completo redirige a /", async () => {
    h.getMyProfile.mockResolvedValue(COMPLETE);
    renderWithProviders(<PersonalOnboardingPage />);
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
  });

  it("con perfil incompleto renderiza el wizard paso 1 de 4", async () => {
    await renderWizard();
    expect(
      screen.getByRole("heading", { level: 1, name: "Nombre y apellido" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Paso 1 de 4")).toBeInTheDocument();
  });

  it("no tiene footer de skip", async () => {
    await renderWizard();
    expect(screen.queryByText("Configurar más tarde")).toBeNull();
    expect(screen.queryByTestId("onboarding-skip")).toBeNull();
  });
});

describe("D14 — paso 1 nombre y apellido", () => {
  it("con campos vacíos el CTA queda deshabilitado", async () => {
    await renderWizard();
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("muestra errores inline al escribir espacios en blanco", async () => {
    await renderWizard();
    const [first] = screen.getAllByTestId("field-step-input");
    await userEvent.type(first, "   ");
    expect(screen.getByTestId("field-step-error")).toHaveTextContent(
      "Ingresá tu nombre.",
    );
  });

  it("con ambos válidos habilita el CTA y avanza al paso 2", async () => {
    await goToStep2();
    expect(screen.getByText("Paso 2 de 4")).toBeInTheDocument();
  });
});

describe("D15 — paso 2 fecha de nacimiento", () => {
  it("renderiza 3 wheels (día, mes, año) sin selección inicial", async () => {
    await goToStep2();
    expect(screen.getAllByRole("listbox")).toHaveLength(3);
    expect(
      screen.getByRole("button", { name: "Continuar" }),
    ).toBeDisabled();
  });

  it("el rango de años termina en el año actual", async () => {
    await goToStep2();
    const year = new Date().getFullYear();
    const wheel = screen.getByRole("listbox", { name: "Año" });
    const options = within(wheel).getAllByRole("option");
    expect(options[0]).toHaveTextContent(String(year));
    expect(options[options.length - 1]).toHaveTextContent("1920");
  });

  it("con selección parcial muestra 'Ingresá tu fecha de nacimiento.'", async () => {
    await goToStep2();
    await selectWheel("Día", "12");
    const error = await screen.findByTestId("wheel-error");
    expect(error).toHaveTextContent("Ingresá tu fecha de nacimiento.");
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("con selección completa pero inválida (30 feb) muestra error de fecha válida", async () => {
    await goToStep2();
    await selectWheel("Día", "30");
    await selectWheel("Mes", "febrero");
    await selectWheel("Año", "1990");
    const error = await screen.findByTestId("wheel-error");
    expect(error).toHaveTextContent("Ingresá una fecha válida.");
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("con día/mes/año válidos habilita el CTA y avanza al paso 3", async () => {
    await goToStep3();
    expect(screen.getByText("Paso 3 de 4")).toBeInTheDocument();
  });
});

describe("D16 — paso 3 teléfono", () => {
  it("con '123' muestra error inline y CTA deshabilitado", async () => {
    await goToStep3();
    await userEvent.type(screen.getByTestId("field-step-input"), "123");
    expect(screen.getByTestId("field-step-error")).toHaveTextContent(
      "Ingresá un teléfono válido.",
    );
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("con teléfono válido avanza al paso 4", async () => {
    await goToStep4();
    expect(screen.getByText("Paso 4 de 4")).toBeInTheDocument();
  });
});

describe("D17/D18 — paso 4 dirección y completar", () => {
  it("sin dirección hace solo PATCH, toast y replace(/)", async () => {
    await goToStep4();
    await userEvent.click(screen.getByRole("button", { name: "Listo, empezar" }));
    await waitFor(() =>
      expect(h.updateMyProfile).toHaveBeenCalledWith({
        first_name: "Gaspar",
        last_name: "Spalla",
        birthdate: "1990-04-12",
        phone: PHONE_E164,
      }),
    );
    expect(h.createMyAddress).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(h.toastSuccess).toHaveBeenCalledWith(
        "¡Todo listo!",
        expect.objectContaining({}),
      ),
    );
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
  });

  it("con dirección hace PATCH + POST de address", async () => {
    await goToStep4();
    const [street, city] = screen.getAllByTestId("field-step-input");
    await userEvent.type(street, "Av. Belgrano 1234");
    await userEvent.type(city, "Río Tercero");
    await userEvent.click(screen.getByRole("button", { name: "Listo, empezar" }));
    await waitFor(() =>
      expect(h.createMyAddress).toHaveBeenCalledWith({
        street_line_1: "Av. Belgrano 1234",
        city: "Río Tercero",
      }),
    );
    await waitFor(() => expect(h.routerReplace).toHaveBeenCalledWith("/"));
  });

  it("si solo se completa la calle, muestra error y bloquea el CTA", async () => {
    await goToStep4();
    const [street] = screen.getAllByTestId("field-step-input");
    await userEvent.type(street, "Av. Belgrano 1234");
    expect(screen.getAllByTestId("field-step-error")).toHaveLength(1);
    expect(
      screen.getByRole("button", { name: "Listo, empezar" }),
    ).toBeDisabled();
  });

  it("PATCH 422 muestra el error del backend y sigue en el wizard", async () => {
    h.updateMyProfile.mockRejectedValue(
      new ApiError(422, "La fecha de nacimiento no puede estar en el futuro."),
    );
    await goToStep4();
    await userEvent.click(screen.getByRole("button", { name: "Listo, empezar" }));
    await screen.findByTestId("submit-error");
    expect(h.toastError).not.toHaveBeenCalled();
    expect(h.routerReplace).not.toHaveBeenCalled();
  });

  it("error 500 muestra toast de error", async () => {
    h.updateMyProfile.mockRejectedValue(new ApiError(500, "Boom"));
    await goToStep4();
    await userEvent.click(screen.getByRole("button", { name: "Listo, empezar" }));
    await waitFor(() =>
      expect(h.toastError).toHaveBeenCalledWith(
        "No pudimos guardar tu perfil. Probá de nuevo.",
      ),
    );
    expect(h.routerReplace).not.toHaveBeenCalled();
  });
});

describe("navegación Atrás", () => {
  it("el paso 2 tiene botón Atrás que vuelve al paso 1", async () => {
    await goToStep2();
    await userEvent.click(screen.getByRole("button", { name: "Atrás" }));
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Nombre y apellido",
      }),
    ).toBeInTheDocument();
  });

  it("el paso 1 no tiene botón Atrás", async () => {
    await renderWizard();
    expect(screen.queryByRole("button", { name: "Atrás" })).toBeNull();
  });
});