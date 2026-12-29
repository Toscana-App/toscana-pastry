import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Provider } from "@/providers/ChakraProvider";
import { BudgetDetailPage } from "./BudgetDetailPage";

const mocks = vi.hoisted(() => ({
  getDetail: vi.fn(),
  send: vi.fn(),
  convertToOrder: vi.fn(),
  remove: vi.fn(),
  recalculate: vi.fn(),
  pdfUrl: vi.fn(),
  sharePdf: vi.fn(),
  whatsappLink: vi.fn(),
  push: vi.fn(),
}));

vi.mock("../service", () => ({
  budgetsService: {
    getDetail: mocks.getDetail,
    send: mocks.send,
    convertToOrder: mocks.convertToOrder,
    remove: mocks.remove,
    recalculate: mocks.recalculate,
    pdfUrl: mocks.pdfUrl,
    sharePdf: mocks.sharePdf,
    whatsappLink: mocks.whatsappLink,
  },
}));
vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: "u1", role: "admin", email: "admin@toscana.local" } }),
}));

function detailBody(over: Record<string, unknown> = {}) {
  return {
    id: "b1",
    seq: "#00001",
    customer: { id: "c1", name: "María", phone: "11 2233 4455" },
    status: "borrador",
    calculation_mode: "cost_plus",
    margin_pct: 30,
    version: 1,
    items: [
      {
        product_id: "p1",
        product_name: "Torta de Limón",
        display_name: "Torta de Limón",
        qty: 1,
        unit_cost: 10000,
        unit_selling: 15000,
        line_cost: 10000,
        line_selling: 15000,
        price_overridden: false,
      },
    ],
    summary: { subtotal: 15000, total_costos: 10000, ganancia: 5000, total_venta: 15000, iva: 3150 },
    delivery_address: null,
    created_at: "2026-11-01T12:00:00Z",
    updated_at: "2026-11-01T12:00:00Z",
    sent_at: null,
    ...over,
  };
}

const writeText = vi.hoisted(() => vi.fn());

function renderDetail() {
  return render(
    <Provider>
      <BudgetDetailPage budgetId="b1" />
    </Provider>,
  );
}

async function loadDetail() {
  await screen.findByRole("heading", { name: /Presupuesto/ });
}

beforeEach(() => {
  vi.clearAllMocks();
  mocks.getDetail.mockResolvedValue(detailBody());
  writeText.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText },
    configurable: true,
  });
});

afterEach(() => {
  cleanup();
});

describe("BudgetDetailPage — PDF (Fase 8, P9)", () => {
  it("Ver PDF: pide el binario y abre el preview con el objectURL", async () => {
    mocks.pdfUrl.mockResolvedValue("blob:obj-1");
    renderDetail();
    await loadDetail();

    await userEvent.click(screen.getByRole("button", { name: "Ver PDF" }));

    expect(mocks.pdfUrl).toHaveBeenCalledWith("b1");
    const frame = await screen.findByTitle("PDF presupuesto #00001");
    expect(frame).toHaveAttribute("src", "blob:obj-1");
  });

  it("Ver PDF: el error de generación se muestra", async () => {
    mocks.pdfUrl.mockRejectedValue(new Error("No se pudo generar el PDF"));
    renderDetail();
    await loadDetail();

    await userEvent.click(screen.getByRole("button", { name: "Ver PDF" }));

    expect(await screen.findByText("No se pudo generar el PDF")).toBeInTheDocument();
  });
});

describe("BudgetDetailPage — WhatsApp (Fase 8, P10)", () => {
  it("Enviar por WhatsApp: abre wa.me y muestra el registro", async () => {
    const openSpy = vi.spyOn(window, "open").mockImplementation(() => null);
    mocks.whatsappLink.mockResolvedValue({
      url: "https://wa.me/5491155550100?text=hola",
      sent_at: "2026-11-04T12:00:00Z",
    });
    renderDetail();
    await loadDetail();

    await userEvent.click(screen.getByRole("button", { name: "Enviar por WhatsApp" }));

    expect(openSpy).toHaveBeenCalledWith(
      "https://wa.me/5491155550100?text=hola",
      "_blank",
      "noopener",
    );
    expect(await screen.findByText(/WhatsApp abierto/)).toBeInTheDocument();
    expect(screen.getByText(/enviado 2026-11-04T12:00:00Z/)).toBeInTheDocument();
  });

  it("Enviar por WhatsApp: 429 muestra el mensaje de límite (RNF-P10-06)", async () => {
    mocks.whatsappLink.mockRejectedValue(
      new Error("Límite diario de links de WhatsApp alcanzado (30/día)"),
    );
    renderDetail();
    await loadDetail();

    await userEvent.click(screen.getByRole("button", { name: "Enviar por WhatsApp" }));

    expect(await screen.findByText(/Límite diario de links de WhatsApp/)).toBeInTheDocument();
  });
});

describe("BudgetDetailPage — link temporal (Fase 8, P9)", () => {
  it("genera el link, muestra el vencimiento y lo copia al portapapeles", async () => {
    const future = new Date(Date.now() + 72 * 3600 * 1000).toISOString();
    mocks.sharePdf.mockResolvedValue({
      url: "https://public.example/api/v1/pdf/tok",
      expires_at: future,
    });
    renderDetail();
    await loadDetail();

    await userEvent.click(screen.getByRole("button", { name: "Link temporal (72 h)" }));

    expect(await screen.findByText("https://public.example/api/v1/pdf/tok")).toBeInTheDocument();
    expect(screen.getByText(/Vence/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Copiar" }));
    expect(writeText).toHaveBeenCalledWith("https://public.example/api/v1/pdf/tok");
    expect(await screen.findByText("Copiado")).toBeInTheDocument();
  });

  it("link vencido: ofrece regenerar y el nuevo reemplaza al viejo", async () => {
    const future = new Date(Date.now() + 72 * 3600 * 1000).toISOString();
    mocks.sharePdf
      .mockResolvedValueOnce({
        url: "https://public.example/api/v1/pdf/old",
        expires_at: "2020-01-01T00:00:00Z",
      })
      .mockResolvedValueOnce({
        url: "https://public.example/api/v1/pdf/new",
        expires_at: future,
      });
    renderDetail();
    await loadDetail();

    await userEvent.click(screen.getByRole("button", { name: "Link temporal (72 h)" }));
    expect(await screen.findByText(/El link venció/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Generar nuevo" }));
    expect(mocks.sharePdf).toHaveBeenCalledTimes(2);
    expect(await screen.findByText("https://public.example/api/v1/pdf/new")).toBeInTheDocument();
  });
});

describe("BudgetDetailPage — tags de restricción", () => {
  it("muestra los chips de tags del ítem (máx. 2 + +n) y ninguno para el ítem sin tags", async () => {
    mocks.getDetail.mockResolvedValue(
      detailBody({
        items: [
          {
            product_id: "p1",
            product_name: "Torta de Limón",
            display_name: "Torta de Limón",
            qty: 1,
            unit_cost: 10000,
            unit_selling: 15000,
            line_cost: 10000,
            line_selling: 15000,
            price_overridden: false,
            tags: ["sin gluten", "sin lactosa", "vegetariano"],
          },
          {
            product_id: "p2",
            product_name: "Cheesecake de Frutillas",
            display_name: "Cheesecake de Frutillas",
            qty: 2,
            unit_cost: 8000,
            unit_selling: 12000,
            line_cost: 16000,
            line_selling: 24000,
            price_overridden: false,
            tags: [],
          },
        ],
      }),
    );
    renderDetail();
    await loadDetail();

    expect(screen.getByText("sin gluten")).toBeInTheDocument();
    expect(screen.getByText("sin lactosa")).toBeInTheDocument();
    expect(screen.queryByText("vegetariano")).not.toBeInTheDocument();
    expect(screen.getByText("+1")).toBeInTheDocument();
  });

  it("un ítem sin tags no muestra chips ni +n", async () => {
    mocks.getDetail.mockResolvedValue(
      detailBody({
        items: [
          {
            product_id: "p1",
            product_name: "Torta de Limón",
            display_name: "Torta de Limón",
            qty: 1,
            unit_cost: 10000,
            unit_selling: 15000,
            line_cost: 10000,
            line_selling: 15000,
            price_overridden: false,
            tags: [],
          },
        ],
      }),
    );
    renderDetail();
    await loadDetail();

    expect(screen.getByText("Torta de Limón")).toBeInTheDocument();
    expect(screen.queryByText(/\+\d/)).not.toBeInTheDocument();
  });
});

describe("BudgetDetailPage — sabor por ítem (US-SAB-07)", () => {
  it("el detalle dice el producto y su sabor, con dos sabores del mismo producto", async () => {
    const line = (variant_id: string, variant_name: string) => ({
      product_id: "p1",
      product_name: "Budín mediano",
      variant_id,
      variant_name,
      display_name: `Budín mediano · ${variant_name}`,
      qty: 1,
      unit_cost: 10000,
      unit_selling: 15000,
      line_cost: 10000,
      line_selling: 15000,
      price_overridden: false,
      tags: [],
    });
    mocks.getDetail.mockResolvedValue(
      detailBody({ items: [line("v1", "Chocolate"), line("v2", "Vainilla")] }),
    );
    renderDetail();

    expect(await screen.findByText("Budín mediano · Chocolate")).toBeInTheDocument();
    expect(screen.getByText("Budín mediano · Vainilla")).toBeInTheDocument();
  });
});
