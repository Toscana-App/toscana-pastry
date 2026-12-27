// @vitest-environment node
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// `npm test` runs vitest from the frontend directory.
const MANIFEST_PATH = join(process.cwd(), "public", "manifest.json");

describe("web app manifest", () => {
  it("does not claim the products are gluten-free, since Toscana is not certified", () => {
    const manifest = JSON.parse(readFileSync(MANIFEST_PATH, "utf8")) as { description: string };

    expect(manifest.description).not.toMatch(/sin gluten|sin tacc|gluten[ -]?free/i);
    expect(manifest.description).toMatch(/harina de almendras/i);
  });
});
