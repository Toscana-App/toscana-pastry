import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { renderWithProviders } from "@/test-utils";
import { storefrontSettingsService } from "../service";
import { StorefrontSection } from "./StorefrontSection";

vi.mock("../service", () => ({
  storefrontSettingsService: { get: vi.fn(), update: vi.fn() },
}));
vi.mock("@/lib/toaster", () => ({ toaster: { create: vi.fn() } }));

const service = vi.mocked(storefrontSettingsService);
const INFO = { pickup_address: "Calle de ejemplo 123", pickup_hours: "de lunes a viernes de 9 a 18" };
const SAVE = { name: "Guardar datos del local" };

beforeEach(() => {
  service.get.mockReset();
  service.update.mockReset();
});

describe("StorefrontSection", () => {
  it("loads and saves the address and hours", async () => {
    service.get.mockResolvedValue(null);
    service.update.mockResolvedValue(INFO);
    const user = userEvent.setup();
    renderWithProviders(<StorefrontSection />);

    await user.type(await screen.findByRole("textbox", { name: /Dirección de retiro/ }), INFO.pickup_address);
    await user.type(screen.getByRole("textbox", { name: /Horario de retiro/ }), INFO.pickup_hours);
    await user.click(screen.getByRole("button", SAVE));

    await waitFor(() => expect(service.update).toHaveBeenCalledWith(INFO));
  });

  it("saves again after loading data that carries updated_at and updated_by", async () => {
    service.get.mockResolvedValue({ ...INFO, updated_at: "2027-01-01T12:00:00Z", updated_by: "admin" } as typeof INFO);
    service.update.mockResolvedValue(INFO);
    const user = userEvent.setup();
    renderWithProviders(<StorefrontSection />);

    await screen.findByDisplayValue(INFO.pickup_address);
    await user.click(screen.getByRole("button", SAVE));

    await waitFor(() => expect(service.update).toHaveBeenCalledWith(INFO));
  });

  it("requires both fields", async () => {
    service.get.mockResolvedValue(null);
    const user = userEvent.setup();
    renderWithProviders(<StorefrontSection />);

    await user.click(await screen.findByRole("button", SAVE));

    expect(await screen.findByText("Ingresá la dirección del local.")).toBeInTheDocument();
    expect(screen.getByText("Ingresá el horario de retiro.")).toBeInTheDocument();
    expect(service.update).not.toHaveBeenCalled();
  });

  it("shows the backend's 422 on its field", async () => {
    service.get.mockResolvedValue(INFO);
    service.update.mockRejectedValue(
      new ApiError(422, "Demasiado largo", {
        detail: [{ loc: ["body", "pickup_hours"], msg: "Demasiado largo" }],
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<StorefrontSection />);

    await screen.findByDisplayValue(INFO.pickup_address);
    await user.click(screen.getByRole("button", SAVE));

    expect(await screen.findByText("Demasiado largo")).toBeInTheDocument();
  });

  it("clears the backend's error once the field is edited", async () => {
    service.get.mockResolvedValue(INFO);
    service.update.mockRejectedValue(
      new ApiError(422, "Demasiado largo", {
        detail: [{ loc: ["body", "pickup_hours"], msg: "Demasiado largo" }],
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<StorefrontSection />);

    const hours = await screen.findByDisplayValue(INFO.pickup_hours);
    await user.click(screen.getByRole("button", SAVE));
    await screen.findByText("Demasiado largo");
    await user.type(hours, "x");

    expect(screen.queryByText("Demasiado largo")).not.toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    service.get.mockResolvedValue(INFO);
    const { container } = renderWithProviders(<StorefrontSection />);
    await screen.findByDisplayValue(INFO.pickup_address);

    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
