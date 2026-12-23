import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import type { Server } from "node:http";
import { ArcaConfigurationError } from "facturas";
import { createAppServer, resolveStartupEnvironment } from "../src/server.js";
import type { ServerDeps } from "../src/server.js";
import type { WsfeLike } from "../src/types.js";

const TOKEN = "***";

function fakeWsfe(): WsfeLike {
  return {
    issue: vi.fn(),
    getNextVoucherNumber: vi.fn().mockResolvedValue(7),
    lookupVoucher: vi.fn(),
  };
}

function deps(overrides: Partial<ServerDeps> = {}): ServerDeps {
  return {
    wsfe: fakeWsfe(),
    token: TOKEN,
    taxId: "27399672975",
    logger: { info: () => undefined, warn: () => undefined, error: () => undefined },
    ...overrides,
  };
}

let server: Server | undefined;
let baseUrl: string;

async function start(overrides: Partial<ServerDeps> = {}): Promise<void> {
  const current = server;
  if (current !== undefined) {
    await new Promise<void>((resolve) => current.close(() => resolve()));
  }
  const next = createAppServer(deps(overrides));
  server = next;
  await new Promise<void>((resolve) => next.listen(0, "127.0.0.1", resolve));
  const address = next.address();
  if (address === null || typeof address === "string") throw new Error("no address");
  baseUrl = `http://127.0.0.1:${address.port}`;
}

beforeAll(async () => {
  await start();
});

afterAll(async () => {
  const current = server;
  if (current === undefined) return;
  await new Promise<void>((resolve, reject) => current.close((error) => (error ? reject(error) : resolve())));
});

function authHeaders(token = TOKEN): Record<string, string> {
  return { authorization: `Bearer ${token}`, "content-type": "application/json" };
}

describe("GET /health", () => {
  it("returns 200 ok without authentication even when the service token is unset", async () => {
    await start({ token: "" });
    const response = await fetch(`${baseUrl}/health`);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ ok: true });
    await start();
  });
});

describe("bearer fail-closed", () => {
  it("returns 503 service_disabled on business routes when no token is configured", async () => {
    await start({ token: "" });
    const response = await fetch(`${baseUrl}/arca/last-authorized`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ cuit: "27399672975", punto_venta: 3, tipo_cbte: 11 }),
    });
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "service_disabled" });
    await start();
  });

  it("returns 401 without or with a wrong bearer token", async () => {
    const missing = await fetch(`${baseUrl}/arca/last-authorized`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({}),
    });
    expect(missing.status).toBe(401);
    const wrong = await fetch(`${baseUrl}/arca/last-authorized`, {
      method: "POST",
      headers: authHeaders("wrong-token"),
      body: JSON.stringify({}),
    });
    expect(wrong.status).toBe(401);
  });
});

describe("business routes", () => {
  it("serves last-authorized with a valid token", async () => {
    const response = await fetch(`${baseUrl}/arca/last-authorized`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ cuit: "27399672975", punto_venta: 3, tipo_cbte: 11 }),
    });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ last_authorized: 6 });
  });

  it("rejects malformed JSON with 400", async () => {
    const response = await fetch(`${baseUrl}/arca/consult`, {
      method: "POST",
      headers: authHeaders(),
      body: "{not json",
    });
    expect(response.status).toBe(400);
  });

  it("returns 404 for unknown paths", async () => {
    const response = await fetch(`${baseUrl}/arca/whatever`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    });
    expect(response.status).toBe(404);
  });
});

describe("error mapping at the HTTP layer", () => {
  it("maps ArcaConfigurationError to 503 afip_credential_missing without echoing the message", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.getNextVoucherNumber).mockRejectedValue(
      new ArcaConfigurationError("ARCA_CERTIFICATE_PEM missing at /home/runner/.facturas/cert.pem"),
    );
    await start({ wsfe });
    const response = await fetch(`${baseUrl}/arca/last-authorized`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ cuit: "27399672975", punto_venta: 3, tipo_cbte: 11 }),
    });
    expect(response.status).toBe(503);
    const body = (await response.json()) as Record<string, unknown>;
    expect(body["error"]).toBe("afip_credential_missing");
    expect(body["detail"]).toBe("arca_configuration_missing");
    expect(body["message"]).toBeUndefined();
    await start();
  });

  it("maps unknown errors to 500 internal_error without leaking details", async () => {
    const wsfe = fakeWsfe();
    vi.mocked(wsfe.getNextVoucherNumber).mockRejectedValue(new Error("PEM material leaked? never"));
    await start({ wsfe });
    const response = await fetch(`${baseUrl}/arca/last-authorized`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ cuit: "27399672975", punto_venta: 3, tipo_cbte: 11 }),
    });
    expect(response.status).toBe(500);
    expect(await response.json()).toEqual({ error: "internal_error" });
    await start();
  });
});

describe("resolveStartupEnvironment", () => {
  it("defaults to test and refuses production", () => {
    expect(resolveStartupEnvironment(undefined)).toBe("test");
    expect(resolveStartupEnvironment("test")).toBe("test");
    expect(() => resolveStartupEnvironment("production")).toThrow();
  });
});