// @vitest-environment node
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Vite inlines every `VITE_*` variable into the browser bundle, so
 * each one is public by definition (security.md §1). Only the names below may
 * exist; a new one needs a reviewed entry here.
 */
const ALLOWED_PUBLIC_ENV = new Set([
  // Base URL of the API the browser calls.
  "VITE_API_URL",
  // GA4 measurement id, sent to Google by the browser anyway.
  "VITE_GA4_MEASUREMENT_ID",
  // Public site origin used by robots.txt and sitemap.xml.
  "VITE_SITE_URL",
  // OAuth client id: Google publishes it in the sign-in button; not a secret.
  "VITE_GOOGLE_CLIENT_ID",
]);

// `npm test` runs vitest from the frontend directory.
const FRONTEND_ROOT = process.cwd();
const SCANNED_DIRS = ["src"];
// Config files at the frontend root can also inject env into the bundle.
const SCANNED_ROOT_FILES = ["vite.config.ts"];
const SOURCE_FILE = /\.(?:[cm]?[jt]sx?)$/;
const TEST_FILE = /\.test\.[cm]?[jt]sx?$/;
const PUBLIC_ENV_NAME = /\bVITE_[A-Z0-9_]+\b/g;

function findPublicEnvNames(source: string): string[] {
  return [...new Set(source.match(PUBLIC_ENV_NAME) ?? [])];
}

function listSourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return listSourceFiles(path);
    return SOURCE_FILE.test(entry.name) && !TEST_FILE.test(entry.name)
      ? [path]
      : [];
  });
}

function scannedFiles(): string[] {
  return [
    ...SCANNED_DIRS.flatMap((dir) => listSourceFiles(join(FRONTEND_ROOT, dir))),
    ...SCANNED_ROOT_FILES.map((file) => join(FRONTEND_ROOT, file)),
  ];
}

describe("public env allow-list", () => {
  it("finds every VITE_* name, once, in any access form", () => {
    const source = [
      "const a = import.meta.env.VITE_API_URL;",
      'const b = import.meta.env["VITE_STRIPE_SECRET"];',
      "const c = import.meta.env.VITE_API_URL ?? '';",
      "const d = import.meta.env.API_SECRET;",
    ].join("\n");

    expect(findPublicEnvNames(source).sort()).toEqual([
      "VITE_API_URL",
      "VITE_STRIPE_SECRET",
    ]);
  });

  it("flags a name outside the allow-list", () => {
    const names = findPublicEnvNames(
      "fetch(url, { headers: { key: import.meta.env.VITE_MP_ACCESS_TOKEN } });",
    );

    expect(names.filter((name) => !ALLOWED_PUBLIC_ENV.has(name))).toEqual([
      "VITE_MP_ACCESS_TOKEN",
    ]);
  });

  it("the frontend only reads allowed VITE_* variables", () => {
    const files = scannedFiles();
    expect(files.length).toBeGreaterThan(0);

    const offenders = files.flatMap((file) =>
      findPublicEnvNames(readFileSync(file, "utf8"))
        .filter((name) => !ALLOWED_PUBLIC_ENV.has(name))
        .map((name) => `${relative(FRONTEND_ROOT, file)}: ${name}`),
    );

    expect(offenders).toEqual([]);
  });
});
