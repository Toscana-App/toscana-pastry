import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { isForbiddenTag, visibleTags } from "./forbidden-tags";

// Shared with backend/tests/unit/domain/test_tags.py, so both rules match.
const CASES = JSON.parse(
  readFileSync(join(process.cwd(), "..", "backend", "tests", "fixtures", "forbidden_tags.json"), "utf8"),
) as { forbidden: string[]; allowed: string[] };

describe("isForbiddenTag", () => {
  it.each(CASES.forbidden)("hides %s", (tag) => {
    expect(isForbiddenTag(tag)).toBe(true);
  });

  it.each(CASES.allowed)("keeps %s", (tag) => {
    expect(isForbiddenTag(tag)).toBe(false);
  });

  it("keeps the order of the other tags", () => {
    expect(visibleTags(["vegano", "Sin TACC.", "Sin azúcar"])).toEqual(["vegano", "Sin azúcar"]);
    expect(visibleTags(undefined)).toEqual([]);
  });
});
