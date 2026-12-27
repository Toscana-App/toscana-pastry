import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import {
  postLoginTarget,
  resolvePostLoginRoute,
  TENANT_ONBOARDING_HREF,
  BUSINESS_CHOICE_HREF,
  BUSINESS_STATUS_HREF,
  safeRedirectTarget,
} from "./portalRoutes";

const deps = {
  getTenant: vi.fn(),
  getMyProfile: vi.fn(),
  getMyBusinessApplication: vi.fn(),
};

beforeEach(() => {
  vi.clearAllMocks();
  deps.getMyBusinessApplication.mockResolvedValue(null);
});

const FALLBACK = "/products";

describe("safeRedirectTarget", () => {
  it.each([
    ["/a", "/a"],
    ["/my-orders", "/my-orders"],
    ["/products?category=tortas#top", "/products?category=tortas#top"],
    ["/admin/orders/123", "/admin/orders/123"],
  ])("keeps the same-origin path %j", (raw, expected) => {
    expect(safeRedirectTarget(raw, FALLBACK)).toBe(expected);
  });

  it.each([
    ["protocol-relative", "//evil.com"],
    ["backslash", "/\\evil.com"],
    ["tab", "/\t/evil.com"],
    ["line feed", "/\n/evil.com"],
    ["carriage return", "/\r/evil.com"],
    ["control character inside the path", "/a\nb"],
    ["absolute https URL", "https://evil.com"],
    ["absolute http URL", "http://evil.com/products"],
    ["javascript scheme", "javascript:alert(1)"],
    ["data scheme", "data:text/html,hi"],
    ["dot segments that collapse to //", "/..//evil.com"],
    ["dot segment that collapses to //", "/.//evil.com"],
    ["relative path without a leading slash", "products"],
    ["empty string", ""],
  ])("falls back on %s", (_label, raw) => {
    expect(safeRedirectTarget(raw, FALLBACK)).toBe(FALLBACK);
  });

  it.each([null, undefined])("falls back on %s", (raw) => {
    expect(safeRedirectTarget(raw, FALLBACK)).toBe(FALLBACK);
  });
});

describe("postLoginTarget", () => {
  it("admin va a /admin", () => {
    expect(postLoginTarget("admin")).toBe("/admin");
  });

  it("el resto va a /products", () => {
    expect(postLoginTarget("customer")).toBe("/products");
    expect(postLoginTarget("negocio")).toBe("/products");
  });
});

describe("resolvePostLoginRoute", () => {
  it("admin: destino directo sin llamadas extra", async () => {
    const route = await resolvePostLoginRoute("admin", "/admin", deps);
    expect(route).toBe("/admin");
    expect(deps.getTenant).not.toHaveBeenCalled();
    expect(deps.getMyProfile).not.toHaveBeenCalled();
    expect(deps.getMyBusinessApplication).not.toHaveBeenCalled();
  });

  it("negocio con tenant existente: destino directo", async () => {
    deps.getTenant.mockResolvedValue({ tenant: {} });
    const route = await resolvePostLoginRoute("negocio", "/products", deps);
    expect(route).toBe("/products");
    expect(deps.getMyProfile).not.toHaveBeenCalled();
    expect(deps.getMyBusinessApplication).not.toHaveBeenCalled();
  });

  it("D20: negocio sin tenant (404) va a /onboarding/tenant", async () => {
    deps.getTenant.mockRejectedValue(new ApiError(404, "Not found"));
    const route = await resolvePostLoginRoute("negocio", "/products", deps);
    expect(route).toBe(TENANT_ONBOARDING_HREF);
  });

  it("negocio con otro error de tenant: destino directo", async () => {
    deps.getTenant.mockRejectedValue(new ApiError(500, "Boom"));
    const route = await resolvePostLoginRoute("negocio", "/products", deps);
    expect(route).toBe("/products");
  });

  it("F1: customer con solicitud pending va a /onboarding/business/status", async () => {
    deps.getMyBusinessApplication.mockResolvedValue({ status: "pending" });
    const route = await resolvePostLoginRoute("customer", "/products", deps);
    expect(route).toBe(BUSINESS_STATUS_HREF);
    expect(deps.getMyProfile).not.toHaveBeenCalled();
  });

  it("customer con solicitud rejected va a /onboarding/business/status", async () => {
    deps.getMyBusinessApplication.mockResolvedValue({ status: "rejected" });
    const route = await resolvePostLoginRoute("customer", "/products", deps);
    expect(route).toBe(BUSINESS_STATUS_HREF);
    expect(deps.getMyProfile).not.toHaveBeenCalled();
  });

  it("customer con solicitud approved va al destino directo", async () => {
    deps.getMyBusinessApplication.mockResolvedValue({ status: "approved" });
    const route = await resolvePostLoginRoute("customer", "/products", deps);
    expect(route).toBe("/products");
    expect(deps.getMyProfile).not.toHaveBeenCalled();
  });

  it("F2: customer sin solicitud y perfil incompleto va a /onboarding/choice", async () => {
    deps.getMyBusinessApplication.mockResolvedValue(null);
    deps.getMyProfile.mockResolvedValue({ onboarding_complete: false });
    const route = await resolvePostLoginRoute("customer", "/products", deps);
    expect(route).toBe(BUSINESS_CHOICE_HREF);
    expect(deps.getTenant).not.toHaveBeenCalled();
  });

  it("customer sin solicitud y perfil completo: destino directo", async () => {
    deps.getMyBusinessApplication.mockResolvedValue(null);
    deps.getMyProfile.mockResolvedValue({ onboarding_complete: true });
    const route = await resolvePostLoginRoute("customer", "/products", deps);
    expect(route).toBe("/products");
    expect(deps.getTenant).not.toHaveBeenCalled();
  });

  it("customer con error de solicitud: destino directo", async () => {
    deps.getMyBusinessApplication.mockRejectedValue(
      new ApiError(500, "Boom"),
    );
    const route = await resolvePostLoginRoute("customer", "/products", deps);
    expect(route).toBe("/products");
  });

  it("role undefined: destino directo sin llamadas", async () => {
    const route = await resolvePostLoginRoute(undefined, "/products", deps);
    expect(route).toBe("/products");
    expect(deps.getTenant).not.toHaveBeenCalled();
    expect(deps.getMyProfile).not.toHaveBeenCalled();
    expect(deps.getMyBusinessApplication).not.toHaveBeenCalled();
  });
});