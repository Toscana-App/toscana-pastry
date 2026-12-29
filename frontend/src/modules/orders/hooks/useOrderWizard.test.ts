import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
vi.mock("@/router/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/contexts/AuthContext", () => ({ useAuth: () => ({ user: { role: "staff" } }) }));
vi.mock("@/modules/shared/useDebounce", () => ({ useDebounce: <T,>(v: T) => v }));
vi.mock("@/modules/products/service", () => ({
  productsService: { list: vi.fn() },
}));
vi.mock("../service", () => ({
  customersService: { list: vi.fn(), create: vi.fn() },
  ordersService: { getDetail: vi.fn(), create: vi.fn(), update: vi.fn(), preview: vi.fn() },
  insufficientStockOf: vi.fn(() => null),
}));

import { productsService } from "@/modules/products/service";
import { customersService, ordersService } from "../service";
import { useOrderWizard } from "./useOrderWizard";

const CUSTOMER_ID = "11111111-1111-4111-8111-111111111111";
const PRODUCT_ID = "22222222-2222-4222-8222-222222222222";

beforeEach(() => {
  push.mockReset();
  vi.mocked(productsService.list).mockResolvedValue({ items: [] } as never);
  vi.mocked(customersService.list).mockResolvedValue({ items: [] } as never);
  vi.mocked(ordersService.create).mockReset().mockResolvedValue({ id: "new-1" } as never);
  vi.mocked(ordersService.update).mockReset().mockResolvedValue({} as never);
  vi.mocked(ordersService.getDetail).mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useOrderWizard — submit payload", () => {
  it("sends portions null when empty and margin_pct null when empty", async () => {
    const { result } = renderHook(() => useOrderWizard());
    act(() => {
      result.current.setCustomerId(CUSTOMER_ID);
      result.current.updateItem(1, { product_id: PRODUCT_ID, qty: "2" });
    });
    await act(async () => {
      await result.current.submit();
    });
    expect(ordersService.create).toHaveBeenCalledWith({
      customer_id: CUSTOMER_ID,
      date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/),
      margin_pct: null,
      items: [{ product_id: PRODUCT_ID, qty: 2, portions: null, note: "" }],
    });
    expect(push).toHaveBeenCalledWith("/pedidos/new-1");
  });

  it("sends margin_pct as a string and numeric portions when filled", async () => {
    const { result } = renderHook(() => useOrderWizard());
    act(() => {
      result.current.setCustomerId(CUSTOMER_ID);
      result.current.setMargin("35");
      result.current.updateItem(1, { product_id: PRODUCT_ID, portions: "12", note: "sin nueces" });
    });
    await act(async () => {
      await result.current.submit();
    });
    expect(ordersService.create).toHaveBeenCalledWith(
      expect.objectContaining({
        margin_pct: "35",
        items: [{ product_id: PRODUCT_ID, qty: 1, portions: 12, note: "sin nueces" }],
      }),
    );
  });
});

describe("useOrderWizard — edit mode", () => {
  it("injects the order's customer into the options and prefills the form", async () => {
    vi.mocked(ordersService.getDetail).mockResolvedValue({
      customer: { id: CUSTOMER_ID, name: "Ana", phone: "1" },
      date: "2026-01-15",
      margin_pct: null,
      items: [{ product_id: PRODUCT_ID, qty: 3, portions: 8, note: "n" }],
    } as never);
    const { result } = renderHook(() => useOrderWizard("order-9"));
    expect(result.current.loadingDetail).toBe(true);
    await waitFor(() => expect(result.current.loadingDetail).toBe(false));
    expect(result.current.customerOptions).toEqual([{ value: CUSTOMER_ID, label: "Ana" }]);
    expect(result.current.customerId).toBe(CUSTOMER_ID);
    expect(result.current.date).toBe("2026-01-15");
    expect(result.current.margin).toBe("");

    await act(async () => {
      await result.current.submit();
    });
    expect(ordersService.update).toHaveBeenCalledWith(
      "order-9",
      expect.objectContaining({ items: [{ product_id: PRODUCT_ID, qty: 3, portions: 8, note: "n" }] }),
    );
    expect(push).toHaveBeenCalledWith("/pedidos/order-9");
  });
});

describe("useOrderWizard — default date", () => {
  it("uses the local date, not UTC", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 0, 10, 23, 30));
    const { result } = renderHook(() => useOrderWizard());
    expect(result.current.date).toBe("2026-01-10");
  });
});

describe("useOrderWizard — sabor por ítem (US-SAB-05)", () => {
  const FLAVORED_ID = "33333333-3333-4333-8333-333333333333";

  beforeEach(() => {
    vi.mocked(productsService.list).mockResolvedValue({
      items: [
        { id: PRODUCT_ID, name: "Alfajor", variant_count: 0 },
        { id: FLAVORED_ID, name: "Budín mediano", variant_count: 2 },
      ],
    } as never);
  });

  async function renderLoaded(orderId?: string) {
    const hook = renderHook(() => useOrderWizard(orderId));
    await waitFor(() => expect(hook.result.current.variantProductIds.has(FLAVORED_ID)).toBe(true));
    return hook;
  }

  it("un producto con sabores pide elegir sabor antes de crear", async () => {
    const { result } = await renderLoaded();
    act(() => {
      result.current.setCustomerId(CUSTOMER_ID);
      result.current.updateItem(1, { product_id: FLAVORED_ID });
    });
    await act(async () => {
      await result.current.submit();
    });
    expect(result.current.submitError).toBe("Elegí un sabor en la línea 1");
    expect(ordersService.create).not.toHaveBeenCalled();
  });

  it("dos ítems del mismo producto con sabores distintos y uno sin sabores", async () => {
    const { result } = await renderLoaded();
    act(() => {
      result.current.setCustomerId(CUSTOMER_ID);
      result.current.updateItem(1, { product_id: FLAVORED_ID, variant_id: "v-choco", qty: "2" });
      result.current.addItem();
    });
    act(() => {
      result.current.updateItem(2, { product_id: FLAVORED_ID, variant_id: "v-vaini" });
      result.current.addItem();
    });
    act(() => {
      result.current.updateItem(3, { product_id: PRODUCT_ID });
    });
    await act(async () => {
      await result.current.submit();
    });
    expect(ordersService.create).toHaveBeenCalledWith(
      expect.objectContaining({
        items: [
          { product_id: FLAVORED_ID, variant_id: "v-choco", qty: 2, portions: null, note: "" },
          { product_id: FLAVORED_ID, variant_id: "v-vaini", qty: 1, portions: null, note: "" },
          { product_id: PRODUCT_ID, qty: 1, portions: null, note: "" },
        ],
      }),
    );
  });

  it("cambiar el producto de la línea borra el sabor elegido", async () => {
    const { result } = await renderLoaded();
    act(() => {
      result.current.updateItem(1, { product_id: FLAVORED_ID, variant_id: "v-choco" });
    });
    expect(result.current.items[0].variant_id).toBe("v-choco");
    act(() => {
      result.current.updateItem(1, { product_id: PRODUCT_ID });
    });
    expect(result.current.items[0].variant_id).toBe("");
    act(() => {
      result.current.updateItem(1, { qty: "3" });
    });
    expect(result.current.items[0].product_id).toBe(PRODUCT_ID);
  });

  it("en edición precarga el sabor de cada ítem y lo vuelve a mandar", async () => {
    vi.mocked(ordersService.getDetail).mockResolvedValue({
      customer: { id: CUSTOMER_ID, name: "Ana", phone: "1" },
      date: "2026-01-15",
      margin_pct: null,
      items: [
        { product_id: FLAVORED_ID, variant_id: "v-choco", qty: 2, portions: 8, note: "" },
      ],
    } as never);
    const { result } = await renderLoaded("order-9");
    await waitFor(() => expect(result.current.loadingDetail).toBe(false));
    expect(result.current.items[0].variant_id).toBe("v-choco");

    await act(async () => {
      await result.current.submit();
    });
    expect(ordersService.update).toHaveBeenCalledWith(
      "order-9",
      expect.objectContaining({
        items: [{ product_id: FLAVORED_ID, variant_id: "v-choco", qty: 2, portions: 8, note: "" }],
      }),
    );
  });
});
