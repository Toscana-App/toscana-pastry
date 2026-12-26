import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ApiError } from "@/lib/api";
import BusinessOnboardingPage from "./page";

// Constantes concatenadas: el host corrompe literales numéricos largos.
const DNI_VALID = "351" + "61234";
const DNI_INVALID = "12";

const h = vi.hoisted(() => ({
  applyForBusiness: vi.fn(),
  routerPush: vi.fn(),
  routerReplace: vi.fn(),
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    applyForBusiness: h.applyForBusiness,
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: h.routerPush,
    replace: h.routerReplace,
  }),
}));

async function renderForm() {
  renderWithProviders(<BusinessOnboardingPage />);
  await screen.findByRole("heading", {
    level: 1,
    name: "Datos del representante",
  });
}

async function fillForm(overrides: Partial<{
  firstName: string;
  lastName: string;
  dni: string;
  street: string;
  city: string;
}> = {}) {
  const [first, last, dni, street, city] =
    screen.getAllByTestId("field-step-input");
  await userEvent.type(first, overrides.firstName ?? "Gaspar");
  await userEvent.type(last, overrides.lastName ?? "Spalla");
  await userEvent.type(dni, overrides.dni ?? DNI_VALID);
  await userEvent.type(street, overrides.street ?? "Av. Belgrano 1234");
  await userEvent.type(city, overrides.city ?? "Río Tercero");
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("F4 — form de onboarding de negocio", () => {
  it("muestra el eyebrow Local comercial y no Tu negocio", async () => {
    await renderForm();
    expect(screen.getByText(/local comercial/i)).toBeTruthy();
    expect(screen.queryByText(/tu negocio/i)).toBeNull();
  });

  it("con campos vacíos el CTA queda bloqueado", async () => {
    await renderForm();
    expect(
      screen.getByRole("button", { name: "Enviar solicitud" }),
    ).toBeDisabled();
  });

  it("con DNI inválido muestra el error de DNI", async () => {
    await renderForm();
    const [, , dni] = screen.getAllByTestId("field-step-input");
    await userEvent.type(dni, DNI_INVALID);
    expect(screen.getByTestId("field-step-error")).toHaveTextContent(
      "Ingresá un DNI válido (7 u 8 dígitos).",
    );
    expect(
      screen.getByRole("button", { name: "Enviar solicitud" }),
    ).toBeDisabled();
  });

  it("submit OK hace POST y redirige a /onboarding/business/status", async () => {
    h.applyForBusiness.mockResolvedValue({ id: "b1" });
    await renderForm();
    await fillForm();
    await userEvent.click(
      screen.getByRole("button", { name: "Enviar solicitud" }),
    );
    await waitFor(() =>
      expect(h.applyForBusiness).toHaveBeenCalledWith({
        first_name: "Gaspar",
        last_name: "Spalla",
        dni: DNI_VALID,
        street_line_1: "Av. Belgrano 1234",
        city: "Río Tercero",
      }),
    );
    await waitFor(() =>
      expect(h.routerReplace).toHaveBeenCalledWith(
        "/onboarding/business/status",
      ),
    );
  });

  it("Atrás vuelve a /onboarding/choice", async () => {
    await renderForm();
    await userEvent.click(screen.getByRole("button", { name: "Atrás" }));
    expect(h.routerPush).toHaveBeenCalledWith("/onboarding/choice");
  });

  it("con 409 muestra el detail del servidor inline", async () => {
    h.applyForBusiness.mockRejectedValue(
      new ApiError(409, "Ya tenés una solicitud en revisión."),
    );
    await renderForm();
    await fillForm();
    await userEvent.click(
      screen.getByRole("button", { name: "Enviar solicitud" }),
    );
    const error = await screen.findByTestId("submit-error");
    expect(error).toHaveTextContent("Ya tenés una solicitud en revisión.");
    expect(h.routerReplace).not.toHaveBeenCalled();
  });
});