import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { FORBIDDEN_TAG_MESSAGE, TagsInput } from "./TagsInput";

describe("TagsInput", () => {
  it("refuses Sin TACC and Sin gluten", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<TagsInput value={["vegano"]} onChange={onChange} />);

    await user.type(screen.getByRole("textbox", { name: "Nuevo tag" }), "Sin gluten{Enter}");

    expect(onChange).not.toHaveBeenCalled();
    expect(screen.getByText(FORBIDDEN_TAG_MESSAGE)).toBeInTheDocument();
  });

  it("adds any other tag", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<TagsInput value={[]} onChange={onChange} />);

    await user.type(screen.getByRole("textbox", { name: "Nuevo tag" }), "cumpleaños{Enter}");

    expect(onChange).toHaveBeenCalledWith(["cumpleaños"]);
  });
});
