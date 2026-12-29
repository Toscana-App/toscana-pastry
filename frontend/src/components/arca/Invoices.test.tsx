import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { Invoices } from "./Invoices";
import { ArcaApiError } from "@/modules/arca/errors";
import type { ArcaInvoice } from "@/modules/arca/types";

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}))


const h = vi.hoisted(() => ({
  list: vi.fn(),
  search: vi.fn(),
  del: vi.fn(),
  toastCreate: vi.fn(),
}));

vi.mock("@/modules/arca/service", () => ({
  arcaService: {
    listInvoices: h.list,
    searchInvoices: h.search,
    deleteInvoice: h.del,
  },
}));

vi.mock("@/lib/toaster", () => ({
  toaster: { create: h.toastCreate },
}));

const inv1: ArcaInvoice = {
  id: 11,
  emitterCuit: "30-12345678-9",
  issueDate: "2026-11-28",
  invoiceType: 601,
  pointOfSale: 1,
  invoiceNumber: 42,
  fullInvoiceNumber: "1-00000042",
  total: 150000,
  currency: "ARS",
  fileId: 7,
  createdAt: "2026-12-01T12:00:00Z",
};

const inv2: ArcaInvoice = {
  id: 12,
  emitterCuit: "30-98765432-1",
  issueDate: "2026-11-30",
  invoiceType: 101,
  pointOfSale: 3,
  invoiceNumber: 8,
  fullInvoiceNumber: "3-00000008",
  total: 98000,
  currency: "USD",
  createdAt: "2026-12-02T12:00:00Z",
};

beforeEach(() => {
  vi.clearAllMocks();
  h.list.mockResolvedValue({ success: true, invoices: [inv1, inv2] });
  h.search.mockResolvedValue({ success: true, invoices: [inv1] });
  h.del.mockResolvedValue(undefined);
});

describe("Invoices", () => {
  it("carga la lista de facturas creadas", async () => {
    renderWithProviders(<Invoices />);
    expect(await screen.findByText("1-00000042")).toBeInTheDocument();
    expect(screen.getByText("30-12345678-9")).toBeInTheDocument();
    expect(screen.getByText("150.000,00")).toBeInTheDocument();
    expect(screen.getByText("3-00000008")).toBeInTheDocument();
    expect(screen.getByText("USD")).toBeInTheDocument();
    expect(screen.getByText(/2 facturas/)).toBeInTheDocument();
  });

  it("degrada cuando el servicio no está disponible", async () => {
    h.list.mockRejectedValue(new ArcaApiError("offline", 0, true));
    renderWithProviders(<Invoices />);
    expect(await screen.findByText("Servicio de documentos ARCA no disponible")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    await waitFor(() => expect(h.list).toHaveBeenCalledTimes(2));
  });

  it("muestra el estado vacío", async () => {
    h.list.mockResolvedValue({ success: true, invoices: [] });
    renderWithProviders(<Invoices />);
    expect(
      await screen.findByText(/Todavía no hay facturas/i)
    ).toBeInTheDocument();
  });

  it("busca en el servidor", async () => {
    renderWithProviders(<Invoices />);
    await screen.findByText("1-00000042");
    fireEvent.change(screen.getByRole("searchbox", { name: /Buscar/i }), {
      target: { value: "30-12345678-9" },
    });
    await waitFor(() => expect(h.search).toHaveBeenCalledWith("30-12345678-9", 50));
  });

  it("elimina una factura", async () => {
    renderWithProviders(<Invoices />);
    await screen.findByText("1-00000042");
    fireEvent.click(screen.getByRole("button", { name: "Eliminar factura 11" }));
    await waitFor(() => expect(h.del).toHaveBeenCalledWith(11));
    await waitFor(() =>
      expect(h.toastCreate).toHaveBeenCalledWith(
        expect.objectContaining({ type: "success", title: "Factura eliminada" })
      )
    );
  });
});
