// @vitest-environment node
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Next.js inlines every `NEXT_PUBLIC_*` variable into the browser bundle, so
 * each one is public by definition (security.md §1). Only the names below may
 * exist; a new one needs a reviewed entry here.
 */
const ALLOWED_PUBLIC_ENV = new Set([
  // Base URL of the API the browser calls.
  "NEXT_PUBLIC_API_URL",
  // GA4 measurement id, sent to Google by the browser anyway.
  "NEXT_PUBLIC_GA4_MEASUREMENT_ID",
  // Public site origin used by robots.txt and sitemap.xml.
  "NEXT_PUBLIC_SITE_URL",
  // Public origin of product images (Garage bucket); next/image needs it in
  // the browser. A URL, never a credential: imageConfig.ts rejects user:pass.
  "NEXT_PUBLIC_MEDIA_BASE_URL",
]);

// `npm test` runs vitest from the frontend directory.
const FRONTEND_ROOT = process.cwd();
const SCANNED_DIRS = ["src"];
// Config files at the frontend root can also inject env into the bundle.
const SCANNED_ROOT_FILES = ["next.config.ts"];
const SOURCE_FILE = /\.(?:[cm]?[jt]sx?)$/;
const TEST_FILE = /\.test\.[cm]?[jt]sx?$/;
const PUBLIC_ENV_NAME = /\bNEXT_PUBLIC_[A-Z0-9_]+\b/g;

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
  it("finds every NEXT_PUBLIC_* name, once, in any access form", () => {
    const source = [
      "const a = process.env.NEXT_PUBLIC_API_URL;",
      'const b = process.env["NEXT_PUBLIC_STRIPE_SECRET"];',
      "const c = process.env.NEXT_PUBLIC_API_URL ?? '';",
      "const d = process.env.API_SECRET;",
    ].join("\n");

    expect(findPublicEnvNames(source).sort()).toEqual([
      "NEXT_PUBLIC_API_URL",
      "NEXT_PUBLIC_STRIPE_SECRET",
    ]);
  });

  it("flags a name outside the allow-list", () => {
    const names = findPublicEnvNames(
      "fetch(url, { headers: { key: process.env.NEXT_PUBLIC_MP_ACCESS_TOKEN } });",
    );

    expect(names.filter((name) => !ALLOWED_PUBLIC_ENV.has(name))).toEqual([
      "NEXT_PUBLIC_MP_ACCESS_TOKEN",
    ]);
  });

  it("the frontend only reads allowed NEXT_PUBLIC_* variables", () => {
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
