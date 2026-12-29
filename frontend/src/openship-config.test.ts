// @vitest-environment node
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

// security.md §18: the app is static, so OpenShip's edge is the only place that
// sends these headers. CSP lives in its own story (US-SEC-18).
const EXPECTED_HEADERS: Record<string, string> = {
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
  // Without it browsers may keep an old index.html that points to deleted chunks.
  "Cache-Control": "no-cache",
};

interface OpenshipConfig {
  outputDirectory: string;
  routes: {
    spaFallback: boolean;
    headers: { source: string; headers: { key: string; value: string }[] }[];
  };
}

// `npm test` runs vitest from the frontend directory.
const config = JSON.parse(readFileSync("openship.json", "utf8")) as OpenshipConfig;

describe("openship.json", () => {
  it("sends the baseline headers on every path", () => {
    const everyPath = config.routes.headers.find((rule) => rule.source === "/(.*)");
    const headers = Object.fromEntries((everyPath?.headers ?? []).map(({ key, value }) => [key, value]));

    expect(headers).toEqual(EXPECTED_HEADERS);
  });

  it("serves index.html for deep links from the Vite output", () => {
    expect(config.routes.spaFallback).toBe(true);
    expect(config.outputDirectory).toBe("dist");
  });
});
