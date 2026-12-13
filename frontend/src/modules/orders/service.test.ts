import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  customersService,
  insufficientStockOf,
  ordersService,
} from "./service";

const API_BASE = "http://localhost:8000/api/v1";

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function lastCall(fetchMock: ReturnType<typeof mockFetch>) {
  const [url, init] = fetchMock.mock.calls.at(-1) as [string, RequestInit];
  return { url, init };
}

beforeEach(() => {
  document.cookie = "auth_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("ordersService — GET /orders", () => {
  it("list arma el querystring solo con los filtros presentes", async () => {
    const fetchMock = mockFetch(200, {
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
    });

    await ordersService.list({
      status: "new",
      q: "maria",
      date_from: "2026-10-01",
      page: 2,
      page_size: 20,
    });
    expect(lastCall(fetchMock).url).toBe(
      `${API_BASE}/orders?status=new&q=maria&date_from=2026-10-01&page=2&page_size=20`,
    );

    await ordersService.list();
    expect(lastCall(fetchMock).url).toBe(`${API_BASE}/orders`);
  });

  it("list respeta el total en centavos que emite la API", async () => {
    mockFetch(200, {
      items: [
        {
          id: "o1",
          customer_id: "c1",
          customer_name: "María",
          customer_phone: "11-2233-4455",
          date: "2026-10-01",
          status: "new",
          item_count: 2,
          total: 310000,
          created_at: "2026-10-01T12:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    });

    const res = await ordersService.list();
    expect(res.items[0].total).toBe(310000);
    expect(res.total).toBe(1);
  });
});

describe("ordersService — GET /orders/{id}", () => {
  it("getDetail arma montos, margen y líneas del snapshot", async () => {
    const fetchMock = mockFetch(200, {
      id: "o1",
      customer: { id: "c1", name: "María", phone: "11-2233-4455" },
      date: "2026-10-01",
      status: "confirmed",
      margin_pct: "100",
      items: [
        {
          product_id: "p1",
          product_name: "Torta de Limón",
          qty: 2,
          portions: 6,
          note: "sin azúcar",
          complete: true,
          missing_ingredients: [],
          price: {
            materials: 70000,
            waste: 5000,
            materials_con_merma: 75000,
            labor: 5500,
            gas: 0,
            base: 77500,
            margin_pct: "100",
            final: 155000,
            rounded: 155000,
          },
          lines: [
            {
              ingredient_id: "i1",
              ingredient_name: "Harina 000",
              qty: "0.25",
              unit: "kg",
              cost: 28000,
            },
          ],
          rounded: 310000,
        },
      ],
      total: 310000,
      whatsapp_sent_at: null,
      created_at: "2026-10-01T12:00:00Z",
      updated_at: "2026-10-01T12:05:00Z",
    });

    const detail = await ordersService.getDetail("o1");
    expect(lastCall(fetchMock).url).toBe(`${API_BASE}/orders/o1`);
    expect(detail.total).toBe(310000);
    expect(detail.margin_pct).toBe(100);
    expect(detail.items[0].price.base).toBe(77500);
    expect(detail.items[0].price.margin_pct).toBe(100);
    expect(detail.items[0].price.final).toBe(155000);
    expect(detail.items[0].rounded).toBe(310000);
    expect(detail.items[0].lines[0].cost).toBe(28000);
    expect(detail.items[0].lines[0].is_missing).toBe(false);
  });

  it("getDetail: margin_pct null queda null (margen del tenant)", async () => {
    mockFetch(200, {
      id: "o2",
      customer: { id: "c1", name: "María", phone: "11" },
      date: "2026-10-01",
      status: "new",
      margin_pct: null,
      items: [],
      total: 0,
      whatsapp_sent_at: null,
      created_at: "2026-10-01T12:00:00Z",
      updated_at: "2026-10-01T12:00:00Z",
    });

    const detail = await ordersService.getDetail("o2");
    expect(detail.margin_pct).toBeNull();
  });
});

describe("ordersService — POST /orders", () => {
  it("create manda el payload con margin_pct string y respeta los centavos", async () => {
    const fetchMock = mockFetch(201, {
      id: "o9",
      customer: { id: "c1", name: "María", phone: "11" },
      date: "2026-10-02",
      status: "new",
      margin_pct: null,
      items: [],
      total: 155000,
      whatsapp_sent_at: null,
      created_at: "2026-10-02T09:00:00Z",
      updated_at: "2026-10-02T09:00:00Z",
    });

    const detail = await ordersService.create({
      customer_id: "c1",
      date: "2026-10-02",
      margin_pct: null,
      items: [
        { product_id: "p1", qty: 2, portions: null, note: "" },
        { product_id: "p2", qty: 1, portions: 4, note: "con chocolate" },
      ],
    });

    const { url, init } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/orders`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      customer_id: "c1",
      date: "2026-10-02",
      margin_pct: null,
      items: [
        { product_id: "p1", qty: 2, note: "" },
        { product_id: "p2", qty: 1, portions: 4, note: "con chocolate" },
      ],
    });
    expect(detail.total).toBe(155000);
  });

  it("create con margin_pct lo pasa como string numérico", async () => {
    const fetchMock = mockFetch(201, {
      id: "o9",
      customer: { id: "c1", name: "María", phone: "11" },
      date: "2026-10-02",
      status: "new",
      margin_pct: "175",
      items: [],
      total: 175000,
      whatsapp_sent_at: null,
      created_at: "2026-10-02T09:00:00Z",
      updated_at: "2026-10-02T09:00:00Z",
    });

    await ordersService.create({
      customer_id: "c1",
      date: "2026-10-02",
      margin_pct: "175",
      items: [{ product_id: "p1", qty: 1, portions: null, note: "" }],
    });
    expect(JSON.parse(lastCall(fetchMock).init.body as string).margin_pct).toBe("175");
  });
});

describe("ordersService — PATCH", () => {
  it("update manda solo los campos presentes (PATCH parcial)", async () => {
    const fetchMock = mockFetch(200, {
      id: "o1",
      customer: { id: "c1", name: "María", phone: "11" },
      date: "2026-10-03",
      status: "new",
      margin_pct: null,
      items: [],
      total: 0,
      whatsapp_sent_at: null,
      created_at: "2026-10-01T12:00:00Z",
      updated_at: "2026-10-03T09:00:00Z",
    });

    await ordersService.update("o1", {
      date: "2026-10-03",
      items: [{ product_id: "p2", qty: 3, portions: null, note: "" }],
    });

    const { url, init } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/orders/o1`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({
      date: "2026-10-03",
      items: [{ product_id: "p2", qty: 3, note: "" }],
    });
  });

  it("update con margin_pct null lo envía (limpia el override)", async () => {
    const fetchMock = mockFetch(200, {
      id: "o1",
      customer: { id: "c1", name: "María", phone: "11" },
      date: "2026-10-03",
      status: "new",
      margin_pct: null,
      items: [],
      total: 0,
      whatsapp_sent_at: null,
      created_at: "2026-10-01T12:00:00Z",
      updated_at: "2026-10-03T09:00:00Z",
    });

    await ordersService.update("o1", { margin_pct: null });

    expect(JSON.parse(lastCall(fetchMock).init.body as string)).toEqual({ margin_pct: null });
  });

  it("changeStatus manda el nuevo estado a /status", async () => {
    const fetchMock = mockFetch(200, {
      id: "o1",
      customer: { id: "c1", name: "María", phone: "11" },
      date: "2026-10-01",
      status: "confirmed",
      margin_pct: null,
      items: [],
      total: 0,
      whatsapp_sent_at: null,
      created_at: "2026-10-01T12:00:00Z",
      updated_at: "2026-10-01T12:30:00Z",
    });

    await ordersService.changeStatus("o1", "confirmed");
    const { url, init } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/orders/o1/status`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({ status: "confirmed" });
  });
});

describe("ordersService — sabor por ítem (US-SAB-05)", () => {
  const EMPTY_DETAIL = {
    id: "o1",
    customer: { id: "c1", name: "María", phone: "11" },
    date: "2026-10-03",
    status: "new",
    margin_pct: null,
    items: [],
    total: 0,
    whatsapp_sent_at: null,
    created_at: "2026-10-01T12:00:00Z",
    updated_at: "2026-10-03T09:00:00Z",
  };

  it("create, update y preview mandan variant_id solo en las líneas con sabor", async () => {
    const items = [
      { product_id: "p1", variant_id: "v1", qty: 2, portions: null, note: "" },
      { product_id: "p2", variant_id: null, qty: 1, portions: null, note: "" },
    ];
    const expected = [
      { product_id: "p1", variant_id: "v1", qty: 2, note: "" },
      { product_id: "p2", qty: 1, note: "" },
    ];

    let fetchMock = mockFetch(200, EMPTY_DETAIL);
    await ordersService.create({ customer_id: "c1", date: "2026-10-03", margin_pct: null, items });
    expect(JSON.parse(lastCall(fetchMock).init.body as string).items).toEqual(expected);

    fetchMock = mockFetch(200, EMPTY_DETAIL);
    await ordersService.update("o1", { items });
    expect(JSON.parse(lastCall(fetchMock).init.body as string).items).toEqual(expected);

    fetchMock = mockFetch(200, { margin_pct: "100", tenant_margin_pct: "100", items: [], total: 0 });
    await ordersService.preview(items, null);
    expect(JSON.parse(lastCall(fetchMock).init.body as string).items).toEqual(expected);
  });

  it("getDetail trae sabor y display_name; un ítem viejo sin sabor usa el nombre del producto", async () => {
    const price = {
      materials: 0, waste: 0, materials_con_merma: 0, labor: 0, gas: 0,
      base: 0, margin_pct: "100", final: 0, rounded: 0,
    };
    const raw = (extra: Record<string, unknown>) => ({
      product_id: "p1",
      product_name: "Budín mediano",
      qty: 1,
      portions: 8,
      note: "",
      complete: true,
      missing_ingredients: [],
      price,
      lines: [],
      rounded: 0,
      ...extra,
    });
    mockFetch(200, {
      ...EMPTY_DETAIL,
      items: [
        raw({ variant_id: "v1", variant_name: "Chocolate", display_name: "Budín mediano · Chocolate" }),
        raw({}),
      ],
    });

    const detail = await ordersService.getDetail("o1");
    expect(detail.items[0]).toMatchObject({
      variant_id: "v1",
      variant_name: "Chocolate",
      display_name: "Budín mediano · Chocolate",
    });
    expect(detail.items[1]).toMatchObject({
      variant_id: null,
      variant_name: null,
      display_name: "Budín mediano",
    });
  });
});

describe("ordersService — preview y whatsapp", () => {
  it("preview manda items y margen, respeta los centavos", async () => {
    const fetchMock = mockFetch(200, {
      margin_pct: "100",
      tenant_margin_pct: "100",
      items: [
        {
          product_id: "p1",
          product_name: "Torta de Limón",
          qty: 2,
          portions: 6,
          complete: true,
          missing_ingredients: [],
          price: {
            materials: 70000,
            waste: 5000,
            materials_con_merma: 75000,
            labor: 5500,
            gas: 0,
            base: 77500,
            margin_pct: "100",
            final: 155000,
            rounded: 155000,
          },
          lines: [],
          rounded: 310000,
        },
      ],
      total: 310000,
    });

    const res = await ordersService.preview(
      [{ product_id: "p1", qty: 2, portions: null, note: "" }],
      null,
    );

    const { url, init } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/orders/preview`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      margin_pct: null,
      items: [{ product_id: "p1", qty: 2, note: "" }],
    });
    expect(res.margin_pct).toBe(100);
    expect(res.tenant_margin_pct).toBe(100);
    expect(res.total).toBe(310000);
    expect(res.items[0].price.base).toBe(77500);
  });

  it("whatsapp hace POST a /whatsapp-link (contrato del backend) y devuelve url+message", async () => {
    const fetchMock = mockFetch(200, {
      url: "https://wa.me/5491122334455?text=hola",
      message: "Hola María, tu pedido...",
    });

    const res = await ordersService.whatsapp("o1");
    expect(lastCall(fetchMock).url).toBe(
      `${API_BASE}/orders/o1/whatsapp-link`,
    );
    expect(res.url).toContain("wa.me");
  });
});

describe("customersService", () => {
  it("list arma el query con q, page y page_size", async () => {
    const fetchMock = mockFetch(200, { items: [], total: 0, page: 1, page_size: 50 });

    await customersService.list("maria", 1, 50);
    expect(lastCall(fetchMock).url).toBe(
      `${API_BASE}/customers?q=maria&page=1&page_size=50`,
    );

    await customersService.list(undefined, 2, 20);
    expect(lastCall(fetchMock).url).toBe(`${API_BASE}/customers?page=2&page_size=20`);
  });

  it("create: 201 devuelve el cliente creado", async () => {
    const fetchMock = mockFetch(201, {
      id: "c2",
      name: "Nueva",
      phone: "22",
      created_at: "2026-10-01T12:00:00Z",
    });

    const created = await customersService.create({ name: "Nueva", phone: "22" });
    expect(created.id).toBe("c2");
    expect(JSON.parse(lastCall(fetchMock).init.body as string)).toEqual({
      name: "Nueva",
      phone: "22",
    });
  });

  it("create: 409 (dedupe) adopta el cliente existente sin lanzar", async () => {
    mockFetch(409, {
      existing: {
        id: "c1",
        name: "María",
        phone: "11",
        created_at: "2026-09-01T12:00:00Z",
      },
    });

    const adopted = await customersService.create({ name: "María", phone: "11" });
    expect(adopted.id).toBe("c1");
  });

  it("create: 409 sin payload utilizable vuelve a lanzar", async () => {
    mockFetch(409, null);

    await expect(
      customersService.create({ name: "X", phone: "1" }),
    ).rejects.toThrow();
  });
});

describe("insufficientStockOf", () => {
  it("extrae el 409 de stock insuficiente como cantidad (Qty)", async () => {
    mockFetch(409, {
      insufficient_stock: [
        {
          ingredient_id: "i1",
          ingredient_name: "Harina 000",
          available: "1.50",
          required: "2.25",
        },
      ],
    });

    let caught: unknown;
    try {
      await ordersService.changeStatus("o1", "confirmed");
    } catch (e) {
      caught = e;
    }

    const stock = insufficientStockOf(caught);
    expect(stock).not.toBeNull();
    expect(stock?.insufficient_stock[0]).toEqual({
      ingredient_id: "i1",
      ingredient_name: "Harina 000",
      available: 1.5,
      required: 2.25,
    });
  });

  it("devuelve null para errores distintos de stock", async () => {
    mockFetch(500, { detail: "boom" });

    let caught: unknown;
    try {
      await ordersService.changeStatus("o1", "confirmed");
    } catch (e) {
      caught = e;
    }

    expect(insufficientStockOf(caught)).toBeNull();
  });
});

describe("ordersService — estado de pago (RF-P6-10)", () => {
  it("list incluye el filtro paid=false (sin pagar)", async () => {
    const fetchMock = mockFetch(200, {
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
    });

    await ordersService.list({ paid: false, page: 1, page_size: 20 });
    expect(lastCall(fetchMock).url).toBe(
      `${API_BASE}/orders?paid=false&page=1&page_size=20`,
    );
  });

  it("markPaid hace PATCH /orders/{id}/paid y devuelve el estado", async () => {
    const fetchMock = mockFetch(200, { id: "o1", paid: true });

    const res = await ordersService.markPaid("o1");
    const { url, init } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/orders/o1/paid`);
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body as string)).toEqual({});
    expect(res.paid).toBe(true);
  });
});

describe("ordersService — GET /orders/export (UC-08)", () => {
  function mockBlobFetch(
    status: number,
    headers: Record<string, string> = {},
  ) {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: status >= 200 && status < 300,
      status,
      headers: new Headers(headers),
      json: async () => null,
      blob: async () => new Blob(["%PDF-1.4 fake"]),
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  beforeEach(() => {
    URL.createObjectURL = vi.fn().mockReturnValue("blob:mock");
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  });

  it("exportReport csv arma la URL con los filtros y format=csv", async () => {
    const fetchMock = mockBlobFetch(200, {
      "Content-Disposition": 'attachment; filename="pedidos.csv"',
    });

    await ordersService.exportReport(
      { status: "confirmed", paid: false, from: "2026-11-02", to: "2026-11-08" },
      "csv",
    );

    expect(lastCall(fetchMock).url).toBe(
      `${API_BASE}/orders/export?status=confirmed&paid=false&from=2026-11-02&to=2026-11-08&format=csv`,
    );
  });

  it("exportReport pdf usa format=pdf y sin filtros no manda query extra", async () => {
    const fetchMock = mockBlobFetch(200, {
      "Content-Disposition": 'attachment; filename="pedidos.pdf"',
    });

    await ordersService.exportReport({}, "pdf");

    expect(lastCall(fetchMock).url).toBe(
      `${API_BASE}/orders/export?format=pdf`,
    );
  });
});
