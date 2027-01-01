import { describe, expect, it } from "vitest";
import {
  containsLine,
  HIDE_PARAM_MAX,
  isForbiddenTag,
  parseHideParam,
  toHideParam,
  visibleTags,
} from "./allergens";

describe("parseHideParam", () => {
  it("maps URL slugs to allergens in list order", () => {
    expect(parseHideParam("huevo,frutos-secos")).toEqual(["tree_nuts", "egg"]);
  });

  it("ignores unknown values and repeats", () => {
    expect(parseHideParam("xyz,leche,leche,sin-gluten")).toEqual(["milk"]);
  });

  it("returns nothing for an empty param", () => {
    expect(parseHideParam(null)).toEqual([]);
    expect(parseHideParam("")).toEqual([]);
  });
});

describe("toHideParam", () => {
  it("writes the slugs in list order", () => {
    expect(toHideParam(["soy", "tree_nuts"])).toBe("frutos-secos,soja");
    expect(toHideParam([])).toBe("");
  });

  it("fits in HIDE_PARAM_MAX with every allergen", () => {
    expect(toHideParam(["tree_nuts", "egg", "milk", "gluten", "soy"]).length).toBe(HIDE_PARAM_MAX);
  });
});

describe("containsLine", () => {
  it("lists the allergens in words", () => {
    expect(containsLine(["egg", "tree_nuts"])).toBe("Contiene: frutos secos, huevo");
  });

  it("is null without known allergens", () => {
    expect(containsLine([])).toBeNull();
    expect(containsLine(undefined)).toBeNull();
    expect(containsLine(["unknown"])).toBeNull();
  });
});

describe("isForbiddenTag", () => {
  it.each(["Sin TACC", "sin tacc", "Sin gluten", "sin-gluten", "SIN GLUTEN", "Sín Glutén"])(
    "hides %s",
    (tag) => {
      expect(isForbiddenTag(tag)).toBe(true);
    },
  );

  it("keeps other tags", () => {
    expect(isForbiddenTag("Sin azúcar")).toBe(false);
    expect(visibleTags(["vegano", "Sin TACC", "Sin azúcar"])).toEqual(["vegano", "Sin azúcar"]);
  });
});
