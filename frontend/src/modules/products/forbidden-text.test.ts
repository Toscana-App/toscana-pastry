import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api";
import {
  FORBIDDEN_CATEGORY_MESSAGE,
  FORBIDDEN_DESCRIPTION_MESSAGE,
  FORBIDDEN_NAME_MESSAGE,
  FORBIDDEN_TAG_MESSAGE,
  FORBIDDEN_VARIANT_NAME_MESSAGE,
  forbiddenClaimField,
} from "./forbidden-text";

describe("forbiddenClaimField", () => {
  it.each([
    [FORBIDDEN_NAME_MESSAGE, "name"],
    [FORBIDDEN_DESCRIPTION_MESSAGE, "description"],
    [FORBIDDEN_TAG_MESSAGE, "tags"],
    [FORBIDDEN_CATEGORY_MESSAGE, "category"],
    [FORBIDDEN_VARIANT_NAME_MESSAGE, "variants"],
  ])("maps the 422 %s", (message, field) => {
    expect(forbiddenClaimField(new ApiError(422, message, { detail: message }))).toBe(field);
  });

  it("ignores any other error", () => {
    expect(forbiddenClaimField(new ApiError(422, "otra cosa", { detail: "otra cosa" }))).toBeNull();
    expect(forbiddenClaimField(new ApiError(500, FORBIDDEN_TAG_MESSAGE))).toBeNull();
    expect(forbiddenClaimField(new Error(FORBIDDEN_TAG_MESSAGE))).toBeNull();
  });
});
