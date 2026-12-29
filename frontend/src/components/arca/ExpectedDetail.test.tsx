import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { ExpectedDetail } from "./ExpectedDetail";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaExpectedInvoice } from "@/modules/arca/types-extension";

const h = vi.hoisted(() => ({
  get: vi.fn(),
  patch: vi.fn(),
  files: vi.fn(),
  match: vi.fn(),
  group: vi.fn(),
  addMember: vi.fn(),
  setPrincipal: vi.fn(),
  removeMember: vi.fn(),
  dissolve: vi.fn(),
  search: vi.fn(),
  breakdown: vi.fn(),
  categories: vi.fn(),
  toastCreate: vi.fn(),
  routerPush: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    getExpectedInvoice: h.get,
    updateExpectedInvoice: h.patch,
    listFiles: h.files,
    matchFromExpected: h.match,
    getBalanceGroup: h.group,
    addBalanceMember: h.addMember,
    setBalancePrincipal: h.setPrincipal,
    removeBalanceMember: h.removeMember,
    dissolveBalanceGroup: h.dissolve,
    searchExpectedInvoices: h.search,
    getArcaBreakdown: h.breakdown,
    listCategories: h.categories,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),

  useRouter: () => ({ push: h.routerPush }),
}));

const expected: ArcaExpectedInvoice = {
  id: 5,
  cuit: "30-12345678-9",
  emitterName: "Supermercado El Trébol",
  issueDate: "2026-11-28",
  invoiceType: 601,
  pointOfSale: 1,
  invoiceNumber: 42,
  total: 150000,
  status: "pending",
  batchId: 3,
};

const candidate = {
  id: 6,
  cuit: "30-98765432-1",
  emitterName: "Distribuidora Sur",
  issueDate: "2026-11-30",
  invoiceType: 501,
  pointOfSale: 2,
  invoiceNumber: 7,
  total: 8000,
  categoryId: null,
  matchScore: 90,
  matchedFields: ["cuit"],
};

const group = {
  principalId: 5,
  members: [
    {
      id: 5,
      cuit: "30-12345678-9",
      emitterName: "Supermercado El Trébol",
      invoiceType: 601,
      pointOfSale: 1,
      invoiceNumber: 42,
      total: 150000,
      issueDate: "2026-11-28",
      isPrincipal: true,
    },
    {
      id: 6,
      cuit: "30-98765432-1",
      emitterName: "Distribuidora Sur",
      invoiceType: 501,
      pointOfSale: 2,
      invoiceNumber: 7,
      total: 8000,
      issueDate: "2026-11-30",
      isPrincipal: false,
    },
  ],
  total: 158000,
  isBalanced: false,
};

const breakdown = {
  expectedId: 5,
  total: 150000,
  invoiceType: 601,
  currency: "ARS",
  fixed: [{ concept: "NET_TAXED", rate: null, amount: 129752 }],
  others: [{ concept: "IVA 21%", rate: 21, amount: 20248 }],
  arcaOtherTaxes: 0,
};

function setup(over: {
  invoice?: Partial<ArcaExpectedInvoice>;
  down?: boolean;
  notFound?: boolean;
  withGroup?: boolean;
} = {}) {
  h.get.mockResolvedValue({ ...expected, ...over.invoice });
  h.patch.mockImplementation(async (_id: number, input: Record<string, unknown>) => ({
    ...expected,
    ...input,
  }));
  h.files.mockResolvedValue({
    success: true,
    files: [
      {
        id: 7,
        fileName: "factura-1.pdf",
        exists: true,
        processed: true,
        uploadedAt: "2026-12-01T12:00:00Z",
        fileSize: 1024,
      },
    ],
  });
  h.group.mockResolvedValue(over.withGroup ? group : null);
  h.addMember.mockResolvedValue({ success: true, group, warnings: [] });
  h.setPrincipal.mockResolvedValue({ success: true, group });
  h.removeMember.mockResolvedValue({ success: true, message: "Invoice 6 removido del grupo de balance." });
  h.dissolve.mockResolvedValue({ success: true, message: "Grupo disuelto. 2 invoice(s) liberados." });
  h.search.mockResolvedValue({ success: true, candidates: [candidate] });
  h.breakdown.mockResolvedValue(breakdown);
  h.categories.mockResolvedValue({
    items: [{ id: 1, key: "insumos", description: "Insumos", active: true }],
  });
  if (over.down) {
    h.get.mockRejectedValue(new ArcaApiError("offline", 0, true));
    h.files.mockRejectedValue(new ArcaApiError("offline", 0, true));
    h.group.mockRejectedValue(new ArcaApiError("offline", 0, true));
    h.breakdown.mockRejectedValue(new ArcaApiError("offline", 0, true));
  }
  if (over.notFound) {
    h.get.mockRejectedValue(new ArcaApiError("Expected invoice no encontrada", 404));
  }
  renderWithProviders(<ExpectedDetail expectedId={5} />);
}

beforeEach(() => {
  vi.clearAllMocks();
  h.match.mockResolvedValue({
    success: true,
    invoice: {
      id: 11,
      emitterCuit: "30-12345678-9",
      issueDate: "2026-11-28",
      invoiceType: 601,
      pointOfSale: 1,
      invoiceNumber: 42,
      fullInvoiceNumber: "1-00000042",
      total: 150000,
      currency: "ARS",
      createdAt: "2026-12-01T12:00:00Z",
    },
  });
});

describe("ExpectedDetail", () => {
  it("carga la esperada con datos fijos, lote y breakdown", async () => {
    setup();
    await screen.findByText("30-12345678-9");
    expect(screen.getByText(/1-00000042/)).toBeInTheDocument();
    expect(screen.getByText("Pendiente")).toBeInTheDocument();
    expect(screen.getByText(/lote N°3/)).toBeInTheDocument();
    expect(screen.getByText("NET_TAXED")).toBeInTheDocument();
    expect(screen.getByText("21%")).toBeInTheDocument();
  });

  it("degrada cuando el servicio no está disponible", async () => {
    setup({ down: true });
    expect(await screen.findByText("Servicio de documentos ARCA no disponible")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(h.get).toHaveBeenCalledTimes(2));
  });

  it("muestra el error cuando la esperada no existe", async () => {
    setup({ notFound: true });
    expect(await screen.findByText(/no fue encontrada/i)).toBeInTheDocument();
  });

  it("guarda los cambios editables (emisor, total, categoría, notas)", async () => {
    setup();
    await screen.findByText("30-12345678-9");
    fireEvent.change(screen.getByRole("textbox", { name: /Emisor/i }), {
      target: { value: "Supermercado El Trébol SA" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
    await waitFor(() =>
      expect(h.patch).toHaveBeenCalledWith(
        5,
        expect.objectContaining({ emitterName: "Supermercado El Trébol SA" })
      )
    );
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Esperada actualizada" })
      )
    );
  });

  it("confirma el match contra un documento procesado", async () => {
    setup();
    await screen.findByText("30-12345678-9");
    fireEvent.change(screen.getByRole("combobox", { name: /Documento procesado/i }), {
      target: { value: "7" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirmar match" }));
    await waitFor(() => expect(h.match).toHaveBeenCalledWith(5, { fileId: 7 }));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Match confirmado" })
      )
    );
  });

  it("muestra el conflicto 409 si el documento ya tiene factura", async () => {
    h.match.mockRejectedValue(new ArcaApiError("El archivo ya tiene factura vinculada", 409));
    setup();
    await screen.findByText("30-12345678-9");
    fireEvent.change(screen.getByRole("combobox", { name: /Documento procesado/i }), {
      target: { value: "7" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirmar match" }));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "error" })
      )
    );
  });

  it("busca candidatos y agrega un miembro al grupo de balance", async () => {
    setup();
    await screen.findByText("30-12345678-9");
    fireEvent.change(screen.getByRole("searchbox", { name: /Buscar miembro/i }), {
      target: { value: "30-98765432-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }));
    await screen.findByText("Distribuidora Sur");
    fireEvent.click(screen.getByRole("button", { name: /Agregar/ }));
    await waitFor(() => expect(h.addMember).toHaveBeenCalledWith(5, 6));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Miembro agregado" })
      )
    );
  });

  it("cambia el principal del grupo", async () => {
    setup({ withGroup: true });
    await screen.findByText("Grupo de balance");
    fireEvent.change(screen.getByRole("combobox", { name: /Nuevo principal/i }), {
      target: { value: "6" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cambiar principal" }));
    await waitFor(() => expect(h.setPrincipal).toHaveBeenCalledWith(5, 6));
  });

  it("disuelve el grupo y libera las esperadas", async () => {
    setup({ withGroup: true });
    await screen.findByText("Grupo de balance");
    fireEvent.click(screen.getByRole("button", { name: "Disolver grupo" }));
    await waitFor(() => expect(h.dissolve).toHaveBeenCalledWith(5));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ description: expect.stringContaining("disuelto") })
      )
    );
  });

  it("elimina un miembro del grupo", async () => {
    setup({ withGroup: true });
    await screen.findByText("Grupo de balance");
    fireEvent.click(screen.getByRole("button", { name: "Quitar miembro 6" }));
    await waitFor(() => expect(h.removeMember).toHaveBeenCalledWith(5, 6));
  });
});
