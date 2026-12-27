import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import BusinessApplicationsAdmin from "./BusinessApplicationsAdmin";

const h = vi.hoisted(() => ({
  getAdminBusinessApplications: vi.fn(),
  approveBusinessApplication: vi.fn(),
  rejectBusinessApplication: vi.fn(),
  toastCreate: vi.fn(),
}));

vi.mock("@/lib/api", async (importActual) => {
  const actual = await importActual<typeof import("@/lib/api")>();
  return {
    ...actual,
    getAdminBusinessApplications: h.getAdminBusinessApplications,
    approveBusinessApplication: h.approveBusinessApplication,
    rejectBusinessApplication: h.rejectBusinessApplication,
  };
});

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

const ITEM = {
  id: "b1",
  user_id: "u1",
  email: "gaspar@example.com",
  first_name: "Gaspar",
  last_name: "Spalla",
  dni: "35161234",
  street_line_1: "Av. Belgrano 1234",
  city: "Río Tercero",
  status: "pending",
  created_at: "2026-12-01T10:00:00Z",
};

const LIST = { total: 1, applications: [ITEM] };

beforeEach(() => {
  vi.clearAllMocks();
});

describe("F6 — BusinessApplicationsAdmin", () => {
  it("renderiza los items pendientes con sus datos", async () => {
    h.getAdminBusinessApplications.mockResolvedValue(LIST);
    renderWithProviders(<BusinessApplicationsAdmin />);
    expect(
      await screen.findByText("Gaspar Spalla"),
    ).toBeInTheDocument();
    expect(screen.getByText("gaspar@example.com")).toBeInTheDocument();
    expect(screen.getByText("Av. Belgrano 1234")).toBeInTheDocument();
    expect(screen.getByText("Río Tercero")).toBeInTheDocument();
    expect(screen.getByText("01/12/2026")).toBeInTheDocument();
  });

  it("cada dato recortado expone el valor completo en title", async () => {
    h.getAdminBusinessApplications.mockResolvedValue(LIST);
    renderWithProviders(<BusinessApplicationsAdmin />);
    await screen.findByText("Gaspar Spalla");
    for (const value of [
      "Gaspar Spalla",
      "gaspar@example.com",
      "Av. Belgrano 1234",
      "Río Tercero",
    ]) {
      expect(screen.getByTitle(value)).toHaveTextContent(value);
    }
  });

  it("Autorizar hace POST approve y recarga la lista", async () => {
    h.getAdminBusinessApplications.mockResolvedValue(LIST);
    h.approveBusinessApplication.mockResolvedValue({ id: "b1", status: "approved" });
    renderWithProviders(<BusinessApplicationsAdmin />);
    await screen.findByText("Gaspar Spalla");
    await userEvent.click(
      screen.getByRole("button", { name: "Autorizar" }),
    );
    await waitFor(() =>
      expect(h.approveBusinessApplication).toHaveBeenCalledWith("b1"),
    );
    await waitFor(() =>
      expect(h.getAdminBusinessApplications).toHaveBeenCalledTimes(2),
    );
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success" }),
      ),
    );
  });

  it("Rechazar abre el AlertDialog y al confirmar hace POST reject", async () => {
    h.getAdminBusinessApplications.mockResolvedValue(LIST);
    h.rejectBusinessApplication.mockResolvedValue({ id: "b1", status: "rejected" });
    renderWithProviders(<BusinessApplicationsAdmin />);
    await screen.findByText("Gaspar Spalla");
    await userEvent.click(
      screen.getByRole("button", { name: "Rechazar" }),
    );
    const dialog = await screen.findByRole("alertdialog");
    expect(
      within(dialog).getByText("¿Rechazar la solicitud de Gaspar?"),
    ).toBeInTheDocument();
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Rechazar" }),
    );
    await waitFor(() =>
      expect(h.rejectBusinessApplication).toHaveBeenCalledWith("b1"),
    );
    await waitFor(() =>
      expect(h.getAdminBusinessApplications).toHaveBeenCalledTimes(2),
    );
  });

  it("cancelar el AlertDialog cierra sin hacer POST", async () => {
    h.getAdminBusinessApplications.mockResolvedValue(LIST);
    renderWithProviders(<BusinessApplicationsAdmin />);
    await screen.findByText("Gaspar Spalla");
    await userEvent.click(
      screen.getByRole("button", { name: "Rechazar" }),
    );
    const dialog = await screen.findByRole("alertdialog");
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Cancelar" }),
    );
    await waitFor(() =>
      expect(
        screen.queryByRole("alertdialog"),
      ).not.toBeInTheDocument(),
    );
    expect(h.rejectBusinessApplication).not.toHaveBeenCalled();
  });

  it("sin pendientes muestra el estado vacío", async () => {
    h.getAdminBusinessApplications.mockResolvedValue({
      total: 0,
      applications: [],
    });
    renderWithProviders(<BusinessApplicationsAdmin />);
    expect(
      await screen.findByText("No hay solicitudes pendientes."),
    ).toBeInTheDocument();
  });
});