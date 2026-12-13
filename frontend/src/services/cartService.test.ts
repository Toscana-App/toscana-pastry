import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import {
  addCartItems,
  cartLineErrorOf,
  CART_CHANGED_EVENT,
  removeCartLine,
  setCartItemQty,
} from "./cartService";

const API_BASE = "http://localhost:8000/api/v1";
const CART = {
  audience: "consumidor_final",
  items: [],
  subtotal: "0",
  total: "0",
  discount_amount: "0",
  coupon: null,
};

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
  return { url, init, body: JSON.parse(String(init.body)) as unknown };
}

beforeEach(() => {
  document.cookie = "auth_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("cartService con sabores (US-SAB-03)", () => {
  it("addCartItems manda el batch con product_id y líneas, sin campos de más", async () => {
    const fetchMock = mockFetch(200, CART);
    const lines = [
      { variant_id: "v1", qty: 2, name: "Chocolate" },
      { variant_id: "v2", qty: 3 },
    ];

    await addCartItems("p1", lines);

    const { url, init, body } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/cart/items/batch`);
    expect(init.method).toBe("POST");
    expect(body).toEqual({
      product_id: "p1",
      lines: [
        { variant_id: "v1", qty: 2 },
        { variant_id: "v2", qty: 3 },
      ],
    });
  });

  it("addCartItems avisa que el carrito cambió", async () => {
    mockFetch(200, CART);
    const listener = vi.fn();
    window.addEventListener(CART_CHANGED_EVENT, listener);

    await addCartItems("p1", [{ variant_id: "v1", qty: 1 }]);

    window.removeEventListener(CART_CHANGED_EVENT, listener);
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it("setCartItemQty fija la cantidad de la línea con su variant_id", async () => {
    const fetchMock = mockFetch(200, CART);

    await setCartItemQty("p1", "v1", 4);

    const { url, body } = lastCall(fetchMock);
    expect(url).toBe(`${API_BASE}/cart/items`);
    expect(body).toEqual({ product_id: "p1", variant_id: "v1", qty: 4 });
  });

  it("setCartItemQty de un producto sin sabores manda variant_id null", async () => {
    const fetchMock = mockFetch(200, CART);

    await setCartItemQty("p1", null, 2);

    expect(lastCall(fetchMock).body).toEqual({
      product_id: "p1",
      variant_id: null,
      qty: 2,
    });
  });

  it("cartLineErrorOf lee el {code, variant_id} de un 422 de línea", async () => {
    mockFetch(422, { detail: { code: "variant_not_available", variant_id: "v2" } });

    const error = await addCartItems("p1", [{ variant_id: "v2", qty: 1 }]).catch(
      (caught: unknown) => caught,
    );

    expect(cartLineErrorOf(error)).toEqual({
      code: "variant_not_available",
      variant_id: "v2",
    });
  });

  it("cartLineErrorOf devuelve null para otros errores", () => {
    expect(cartLineErrorOf(new Error("x"))).toBeNull();
    expect(
      cartLineErrorOf(new ApiError(422, "Maximo 50 lineas en el carrito", {
        detail: "Maximo 50 lineas en el carrito",
      })),
    ).toBeNull();
    expect(
      cartLineErrorOf(new ApiError(422, "x", { detail: { code: "otro", variant_id: "v1" } })),
    ).toBeNull();
    expect(
      cartLineErrorOf(new ApiError(500, "x", { detail: { code: "variant_not_found" } })),
    ).toBeNull();
  });

  it("removeCartLine borra por line_id (US-SAB-04)", async () => {
    const fetchMock = mockFetch(200, CART);

    await removeCartLine("line-1");

    const [url, init] = fetchMock.mock.calls.at(-1) as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/cart/items/line-1`);
    expect(init.method).toBe("DELETE");
  });
});
