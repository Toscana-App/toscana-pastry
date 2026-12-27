import { describe, expect, it } from "vitest";
import nextConfig from "../next.config";

// security.md §18: the edge (Caddy) is the main authority; next.config adds
// the same headers as defense in depth. CSP lives in its own story (D8).
const EXPECTED_SECURITY_HEADERS: Record<string, string> = {
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
};

async function headersForAllRoutes(): Promise<Record<string, string>> {
  expect(nextConfig.headers).toBeTypeOf("function");
  const rules = await nextConfig.headers!();
  const catchAll = rules.find((rule) => rule.source === "/:path*");
  expect(catchAll).toBeDefined();
  return Object.fromEntries(
    catchAll!.headers.map(({ key, value }) => [key, value]),
  );
}

describe("next.config security headers", () => {
  it("sends the five baseline security headers on every route", async () => {
    const headers = await headersForAllRoutes();

    expect(headers).toEqual(EXPECTED_SECURITY_HEADERS);
  });

  it("does not set a Content-Security-Policy yet", async () => {
    const headers = await headersForAllRoutes();
    const keys = Object.keys(headers).map((key) => key.toLowerCase());

    expect(keys).not.toContain("content-security-policy");
  });
});
