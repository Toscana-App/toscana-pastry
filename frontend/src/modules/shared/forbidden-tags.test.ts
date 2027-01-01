import { describe, expect, it } from "vitest";
import { isForbiddenTag, visibleTags } from "./forbidden-tags";

describe("isForbiddenTag", () => {
  it.each(["Sin TACC", "sin tacc", "Sin gluten", "sin-gluten", "SIN GLUTEN", "Sín Glutén", "sin_tacc"])(
    "hides %s",
    (tag) => {
      expect(isForbiddenTag(tag)).toBe(true);
    },
  );

  it("keeps other tags", () => {
    expect(isForbiddenTag("Sin azúcar")).toBe(false);
    expect(visibleTags(["vegano", "Sin TACC", "Sin azúcar"])).toEqual(["vegano", "Sin azúcar"]);
    expect(visibleTags(undefined)).toEqual([]);
  });
});
