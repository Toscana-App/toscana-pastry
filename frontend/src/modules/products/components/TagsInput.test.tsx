import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { FORBIDDEN_TAG_MESSAGE } from "../forbidden-text";
import { TagsInput } from "./TagsInput";

describe("TagsInput", () => {
  it("refuses Sin TACC and Sin gluten", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<TagsInput value={["vegano"]} onChange={onChange} />);

    await user.type(screen.getByRole("textbox", { name: "Nuevo tag" }), "Sin gluten{Enter}");

    expect(onChange).not.toHaveBeenCalled();
    expect(screen.getByText(FORBIDDEN_TAG_MESSAGE)).toBeInTheDocument();
  });

  it("refuses the other spellings too", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<TagsInput value={[]} onChange={onChange} />);

    await user.type(screen.getByRole("textbox", { name: "Nuevo tag" }), "Apto celíacos{Enter}");

    expect(onChange).not.toHaveBeenCalled();
    expect(screen.getByText(FORBIDDEN_TAG_MESSAGE)).toBeInTheDocument();
  });

  it("gives no Sin gluten example", () => {
    renderWithProviders(<TagsInput value={[]} onChange={vi.fn()} />);

    expect(screen.getByText(/ej: vegano, cumpleaños/)).toBeInTheDocument();
    expect(screen.queryByText(/sin gluten/i)).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Nuevo tag" })).toHaveAttribute("placeholder", "Ej: cumpleaños");
  });

  it("adds any other tag", async () => {
    const onChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<TagsInput value={[]} onChange={onChange} />);

    await user.type(screen.getByRole("textbox", { name: "Nuevo tag" }), "cumpleaños{Enter}");

    expect(onChange).toHaveBeenCalledWith(["cumpleaños"]);
  });
});
