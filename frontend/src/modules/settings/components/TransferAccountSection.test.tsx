import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { renderWithProviders } from "@/test-utils";
import { transferAccountService } from "../service";
import type { TransferAccountSettings } from "../types";
import {
  changedRecently,
  parseTransferAccountErrors,
  RECENT_CHANGE_DAYS,
  TransferAccountSection,
} from "./TransferAccountSection";

vi.mock("../service", () => ({
  transferAccountService: { get: vi.fn(), update: vi.fn() },
}));
vi.mock("@/lib/toaster", () => ({ toaster: { create: vi.fn() } }));

const service = vi.mocked(transferAccountService);
const DAY_MS = 24 * 60 * 60 * 1000;

// Fake values only.
const SAVED: TransferAccountSettings = {
  alias: "toscana.ejemplo",
  cbu: "0000003110000000000120",
  holder_name: "Nombre del titular",
  bank_name: "Banco de ejemplo",
  holder_cuit: "20123456786",
  updated_at: "2020-01-01T12:00:00Z",
  updated_by: "admin@ejemplo.com",
};

beforeEach(() => {
  service.get.mockReset();
  service.update.mockReset();
});

describe("TransferAccountSection", () => {
  it("loads the account into the form", async () => {
    service.get.mockResolvedValue(SAVED);
    renderWithProviders(<TransferAccountSection />);

    expect(await screen.findByLabelText("Alias")).toHaveValue("toscana.ejemplo");
    expect(screen.getByLabelText("CBU/CVU")).toHaveValue("0000003110000000000120");
    expect(screen.getByLabelText("CUIT del titular")).toHaveValue("20123456786");
  });

  it("saves the normalized values", async () => {
    service.get.mockResolvedValue(null);
    service.update.mockResolvedValue({ ...SAVED, updated_at: new Date().toISOString() });
    const user = userEvent.setup();
    renderWithProviders(<TransferAccountSection />);

    await user.type(await screen.findByLabelText("Alias"), "Toscana.Ejemplo");
    await user.type(screen.getByLabelText("CBU/CVU"), "0000 0031 1000 0000 0001 20");
    await user.type(screen.getByLabelText("Titular"), "Nombre del titular");
    await user.type(screen.getByLabelText("Banco"), "Banco de ejemplo");
    await user.type(screen.getByLabelText("CUIT del titular"), "20-12345678-6");
    await user.click(screen.getByRole("button", { name: "Guardar datos para transferencias" }));

    await waitFor(() =>
      expect(service.update).toHaveBeenCalledWith({
        alias: "toscana.ejemplo",
        cbu: "0000003110000000000120",
        holder_name: "Nombre del titular",
        bank_name: "Banco de ejemplo",
        holder_cuit: "20123456786",
      }),
    );
  });

  it("rejects a CBU with a wrong check digit before sending", async () => {
    service.get.mockResolvedValue(SAVED);
    const user = userEvent.setup();
    renderWithProviders(<TransferAccountSection />);

    const cbu = await screen.findByLabelText("CBU/CVU");
    await user.clear(cbu);
    await user.type(cbu, "0000003110000000000129");
    await user.click(screen.getByRole("button", { name: "Guardar datos para transferencias" }));

    expect(
      await screen.findByText("Revisá el CBU/CVU: son 22 dígitos y no coincide el verificador."),
    ).toBeInTheDocument();
    expect(service.update).not.toHaveBeenCalled();
  });

  it("shows the backend's 422 on its field", async () => {
    service.get.mockResolvedValue(SAVED);
    service.update.mockRejectedValue(
      new ApiError(422, "CBU inválido", {
        detail: [{ loc: ["body", "cbu"], msg: "CBU inválido" }],
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<TransferAccountSection />);

    await screen.findByLabelText("CBU/CVU");
    await user.click(screen.getByRole("button", { name: "Guardar datos para transferencias" }));

    expect(await screen.findByText("CBU inválido")).toBeInTheDocument();
  });

  it("clears the backend's error once the field is edited", async () => {
    service.get.mockResolvedValue(SAVED);
    service.update.mockRejectedValue(
      new ApiError(422, "CBU inválido", {
        detail: [{ loc: ["body", "cbu"], msg: "CBU inválido" }],
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<TransferAccountSection />);

    await screen.findByLabelText("CBU/CVU");
    await user.click(screen.getByRole("button", { name: "Guardar datos para transferencias" }));
    await screen.findByText("CBU inválido");
    await user.type(screen.getByLabelText("CBU/CVU"), " ");

    expect(screen.queryByText("CBU inválido")).not.toBeInTheDocument();
  });

  it("rejects a CUIT with a wrong check digit before sending", async () => {
    service.get.mockResolvedValue(SAVED);
    const user = userEvent.setup();
    renderWithProviders(<TransferAccountSection />);

    const cuit = await screen.findByLabelText("CUIT del titular");
    await user.clear(cuit);
    await user.type(cuit, "20123456785");
    await user.click(screen.getByRole("button", { name: "Guardar datos para transferencias" }));

    expect(
      await screen.findByText("Revisá el CUIT: no coincide el dígito verificador."),
    ).toBeInTheDocument();
    expect(service.update).not.toHaveBeenCalled();
  });

  it("warns about a change made in the last 7 days", async () => {
    const recent = new Date(Date.now() - DAY_MS).toISOString();
    service.get.mockResolvedValue({ ...SAVED, updated_at: recent });
    renderWithProviders(<TransferAccountSection />);

    expect(
      await screen.findByText(/Los datos para transferencias cambiaron el .* \(admin@ejemplo\.com\)\./),
    ).toBeInTheDocument();
  });

  it("does not warn about an old change", async () => {
    service.get.mockResolvedValue(SAVED);
    renderWithProviders(<TransferAccountSection />);

    await screen.findByLabelText("Alias");
    expect(screen.queryByText(/cambiaron el/)).not.toBeInTheDocument();
  });

  it("offers Reintentar when loading fails", async () => {
    service.get.mockRejectedValueOnce(new Error("boom"));
    service.get.mockResolvedValueOnce(SAVED);
    const user = userEvent.setup();
    renderWithProviders(<TransferAccountSection />);

    await user.click(await screen.findByRole("button", { name: "Reintentar" }));

    expect(await screen.findByLabelText("Alias")).toHaveValue("toscana.ejemplo");
  });

  it("has no axe violations", async () => {
    service.get.mockResolvedValue(SAVED);
    const { container } = renderWithProviders(<TransferAccountSection />);
    await screen.findByLabelText("Alias");

    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});

describe("changedRecently", () => {
  const now = Date.parse("2027-01-10T12:00:00Z");

  it("is true inside the window and false after it", () => {
    expect(changedRecently("2027-01-09T12:00:00Z", now)).toBe(true);
    expect(
      changedRecently(new Date(now - RECENT_CHANGE_DAYS * DAY_MS).toISOString(), now),
    ).toBe(false);
  });

  it("is false for a date it cannot read", () => {
    expect(changedRecently("not a date", now)).toBe(false);
  });
});

describe("parseTransferAccountErrors", () => {
  it("keeps only the form's fields", () => {
    expect(
      parseTransferAccountErrors({
        detail: [
          { loc: ["body", "alias"], msg: "Alias inválido" },
          { loc: ["body", "extra"], msg: "Extra" },
        ],
      }),
    ).toEqual({ alias: "Alias inválido" });
  });

  it("says Pydantic's generic checks in Spanish", () => {
    expect(
      parseTransferAccountErrors({
        detail: [
          { loc: ["body", "holder_name"], type: "string_too_long", msg: "String should have at most 80 characters", ctx: { max_length: 80 } },
          { loc: ["body", "bank_name"], type: "missing", msg: "Field required" },
          { loc: ["body", "cbu"], type: "value_error", msg: "Value error, El CBU no es válido" },
        ],
      }),
    ).toEqual({
      holder_name: "Máximo 80 caracteres.",
      bank_name: "Completá este dato.",
      cbu: "El CBU no es válido",
    });
  });

  it("returns nothing for a plain string detail", () => {
    expect(parseTransferAccountErrors({ detail: "transfer_not_available" })).toEqual({});
  });
});
