import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { Emitters } from "./Emitters";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaEmitter } from "@/modules/arca/types-extension";

const h = vi.hoisted(() => ({
  list: vi.fn(),
  categories: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
  del: vi.fn(),
  toastCreate: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    listEmitters: h.list,
    listCategories: h.categories,
    createEmitter: h.create,
    updateEmitter: h.update,
    deleteEmitter: h.del,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

const em1: ArcaEmitter = {
  cuit: "30-12345678-9",
  name: "Coca-Cola",
  displayName: "Coca",
  aliases: ["Coca", "Ferro"],
  personType: "JURIDICA",
  active: true,
  totalInvoices: 12,
};

const em2: ArcaEmitter = {
  cuit: "30-98765432-1",
  name: "Juan P. Pérez",
  displayName: "Juan",
  legalName: "Juan Pedro Pérez",
  aliases: [],
  personType: "FISICA",
  active: false,
  totalInvoices: 3,
};

beforeEach(() => {
  vi.clearAllMocks();
  h.list.mockResolvedValue({ success: true as never, count: 2, emitters: [em1, em2] });
  h.categories.mockResolvedValue({ items: [{ id: 1, key: "input", description: "Insumos", active: true }] });
  h.create.mockResolvedValue({ emitter: em1 });
  h.update.mockResolvedValue({ success: true, message: "ok", emitter: em1 });
  h.del.mockResolvedValue(undefined);
});

describe("Emitters", () => {
  it("carga la lista de emisores con stats", async () => {
    renderWithProviders(<Emitters />);
    expect(await screen.findByText("30-12345678-9")).toBeInTheDocument();
    expect(screen.getByText("Coca-Cola")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText(/2 emisores/)).toBeInTheDocument();
    expect(screen.getByText("Inactiva")).toBeInTheDocument();
  });

  it("carga las categorías de abajo", async () => {
    renderWithProviders(<Emitters />);
    expect(await screen.findByText("Insumos")).toBeInTheDocument();
    expect(screen.getByText("input")).toBeInTheDocument();
  });

  it("degrada cuando el servicio no está disponible", async () => {
    h.list.mockRejectedValue(new ArcaApiError("offline", 0, true));
    renderWithProviders(<Emitters />);
    expect(
      await screen.findByText("Servicio de documentos ARCA no disponible")
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(h.list).toHaveBeenCalledTimes(2));
  });

  it("muestra el estado vacío", async () => {
    h.list.mockResolvedValue({ success: true as never, count: 0, emitters: [] });
    renderWithProviders(<Emitters />);
    expect(await screen.findByText(/Todavía no hay emisores/i)).toBeInTheDocument();
  });

  it("busca en el servidor por CUIT o nombre", async () => {
    renderWithProviders(<Emitters />);
    await screen.findByText("30-12345678-9");
    fireEvent.change(screen.getByRole("searchbox", { name: /Buscar/i }), {
      target: { value: "coca" },
    });
    await waitFor(() => expect(h.list).toHaveBeenCalledWith({ q: "coca" }));
  });

  it("crea un emisor con CUIT, nombre y aliases coma-separados", async () => {
    renderWithProviders(<Emitters />);
    await screen.findByText("30-12345678-9");
    fireEvent.click(screen.getByRole("button", { name: "Nuevo emisor" }));
    fireEvent.change(screen.getByLabelText("CUIT"), {
      target: { value: "30-55555555-0" },
    });
    fireEvent.change(screen.getByLabelText("Nombre"), { target: { value: "Acme" } });
    fireEvent.change(screen.getByLabelText("Alias"), { target: { value: "Acme, A" } });
    fireEvent.change(screen.getByLabelText("Tipo de persona"), {
      target: { value: "JURIDICA" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Crear" }));
    await waitFor(() =>
      expect(h.create).toHaveBeenCalledWith({
        cuit: "30-55555555-0",
        nombre: "Acme",
        aliases: "Acme, A",
        tipoPersona: "JURIDICA",
      })
    );
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Emisor creado" })
      )
    );
  });

  it("edita un emisor con el shape real (name/aliases[]/active)", async () => {
    renderWithProviders(<Emitters />);
    await screen.findByText("30-12345678-9");
    fireEvent.click(screen.getByRole("button", { name: "Editar emisor 30-12345678-9" }));
    fireEvent.change(screen.getByLabelText("Nombre"), {
      target: { value: "Coca-Cola FEMSA" },
    });
    fireEvent.change(screen.getByLabelText("Alias"), { target: { value: "Coca" } });
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() =>
      expect(h.update).toHaveBeenCalledWith("30-12345678-9", {
        name: "Coca-Cola FEMSA",
        legalName: undefined,
        aliases: ["Coca"],
        personType: "JURIDICA",
        active: true,
      })
    );
  });

  it("elimina un emisor", async () => {
    renderWithProviders(<Emitters />);
    await screen.findByText("30-12345678-9");
    fireEvent.click(screen.getByRole("button", { name: "Eliminar emisor 30-12345678-9" }));
    await waitFor(() => expect(h.del).toHaveBeenCalledWith("30-12345678-9"));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Emisor eliminado" })
      )
    );
  });
});
