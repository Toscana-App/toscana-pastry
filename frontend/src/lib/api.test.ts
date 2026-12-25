import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch, ApiError, apiPath, AUTH_SESSION_CLEARED_EVENT } from "./api";

const API_BASE = "http://localhost:8000/api/v1";

function jsonResponse(
  status: number,
  body: unknown = {},
  headers: Record<string, string> = {},
) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: {
      get: (name: string) =>
        headers[name.toLowerCase()] ?? headers[name] ?? null,
    },
    json: async () => body,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("apiFetch session handling", () => {
  it("sends the HttpOnly session cookies and no Authorization header", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { ok: 1 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiFetch("/auth/me");

    const [, init] = fetchMock.mock.calls[0];
    expect(init.credentials).toBe("include");
    expect(init.headers).not.toHaveProperty("Authorization");
  });

  it("on 401 refreshes the session once and retries the request", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(401))
      .mockResolvedValueOnce(jsonResponse(204))
      .mockResolvedValueOnce(jsonResponse(200, { email: "a@b.c" }));
    vi.stubGlobal("fetch", fetchMock);

    const data = await apiFetch<{ email: string }>("/auth/me");

    expect(data.email).toBe("a@b.c");
    expect(fetchMock.mock.calls[1]).toEqual([
      `${API_BASE}/auth/refresh`,
      { method: "POST", credentials: "include" },
    ]);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("concurrent 401s share a single refresh call", async () => {
    const fetchMock = vi.fn(async (url: string) =>
      url.endsWith("/auth/refresh") ? jsonResponse(204) : jsonResponse(401),
    );
    vi.stubGlobal("fetch", fetchMock);

    await Promise.allSettled([apiFetch("/a"), apiFetch("/b")]);

    const refreshCalls = fetchMock.mock.calls.filter(([url]) =>
      url.endsWith("/auth/refresh"),
    );
    expect(refreshCalls).toHaveLength(1);
  });

  it("clears the session when the refresh fails", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(401))
      .mockResolvedValueOnce(jsonResponse(401));
    vi.stubGlobal("fetch", fetchMock);
    const onCleared = vi.fn();
    window.addEventListener(AUTH_SESSION_CLEARED_EVENT, onCleared);

    await expect(apiFetch("/auth/me")).rejects.toMatchObject({ status: 401 });

    expect(onCleared).toHaveBeenCalledTimes(1);
    window.removeEventListener(AUTH_SESSION_CLEARED_EVENT, onCleared);
  });
});

describe("apiFetch Retry-After (RF-P1-21/22)", () => {
  it("exposes the 429 Retry-After header as a number on ApiError", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        jsonResponse(429, { detail: "bloqueada" }, { "Retry-After": "3600" }),
      );
    vi.stubGlobal("fetch", fetchMock);

    let caught: unknown;
    try {
      await apiFetch("/auth/login");
    } catch (error) {
      caught = error;
    }

    expect(caught).toBeInstanceOf(ApiError);
    const error = caught as ApiError;
    expect(error.status).toBe(429);
    expect(error.retryAfter).toBe(3600);
  });

  it("leaves retryAfter undefined when the header is absent", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        jsonResponse(401, { detail: "Email o contrase\u00f1a incorrectos" }),
      );
    vi.stubGlobal("fetch", fetchMock);

    let caught: unknown;
    try {
      await apiFetch("/auth/login");
    } catch (error) {
      caught = error;
    }

    expect(caught).toBeInstanceOf(ApiError);
    expect((caught as ApiError).retryAfter).toBeUndefined();
  });
});

describe("apiPath", () => {
  it.each([
    ["parent segment", "../admin", "/orders/..%2Fadmin/payment"],
    ["slash", "a/b", "/orders/a%2Fb/payment"],
    ["query", "1?role=admin", "/orders/1%3Frole%3Dadmin/payment"],
    ["fragment", "1#x", "/orders/1%23x/payment"],
    ["backslash", "..\\admin", "/orders/..%5Cadmin/payment"],
    ["percent", "50%", "/orders/50%25/payment"],
    ["space and accent", "año 1", "/orders/a%C3%B1o%201/payment"],
  ])("encodes a %s in an interpolated id", (_label, id, expected) => {
    expect(apiPath`/orders/${id}/payment`).toBe(expected);
  });

  it("keeps plain ids and the literal parts as written", () => {
    const id = "6f1c2a9e-1b2c-4d5e-8f90-123456789abc";
    expect(apiPath`/orders/${id}/receipt/confirm`).toBe(
      `/orders/${id}/receipt/confirm`,
    );
  });

  it("encodes every interpolated value, query values included", () => {
    expect(apiPath`/products/${"a&b"}?audience=${"cliente&x=1"}`).toBe(
      "/products/a%26b?audience=cliente%26x%3D1",
    );
  });

  it("accepts numbers", () => {
    expect(apiPath`/coupons?page=${2}&page_size=${50}`).toBe(
      "/coupons?page=2&page_size=50",
    );
  });

  it.each([".", ".."])("rejects the dot segment %j as a value", (id) => {
    expect(() => apiPath`/orders/${id}`).toThrow();
  });
});
