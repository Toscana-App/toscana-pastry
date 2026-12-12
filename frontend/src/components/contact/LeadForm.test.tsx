import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import LeadForm from "./LeadForm";

const h = vi.hoisted(() => ({
  createLead: vi.fn(),
}));

vi.mock("@/services/leadsService", () => ({
  createLead: (...a: unknown[]) => h.createLead(...a),
}));

function getHoneypot(container: HTMLElement): HTMLInputElement {
  const input = container.querySelector<HTMLInputElement>(
    'input[name="website"]'
  );
  if (!input) throw new Error("honeypot input not found");
  return input;
}

async function fillRequiredFields(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole("textbox", { name: "Nombre" }), "Ana");
  await user.type(
    screen.getByRole("textbox", { name: "Email" }),
    "ana@example.com"
  );
  await user.type(
    screen.getByRole("textbox", { name: "Mensaje" }),
    "Quiero una torta"
  );
}

describe("LeadForm honeypot", () => {
  beforeEach(() => {
    h.createLead.mockReset();
    h.createLead.mockResolvedValue({ id: "lead-1" });
  });

  it("renders a website field that stays in the DOM (not display:none)", () => {
    const { container } = renderWithProviders(<LeadForm />);
    const honeypot = getHoneypot(container);

    expect(honeypot).toBeVisible();
    expect(honeypot).toHaveValue("");
  });

  it("hides the website field from screen readers", () => {
    const { container } = renderWithProviders(<LeadForm />);
    const honeypot = getHoneypot(container);

    expect(honeypot.closest('[aria-hidden="true"]')).not.toBeNull();
    expect(
      screen.queryByRole("textbox", { name: /sitio web|website/i })
    ).toBeNull();
  });

  it("keeps the website field out of the tab order and autofill", async () => {
    const user = userEvent.setup();
    const { container } = renderWithProviders(<LeadForm />);
    const honeypot = getHoneypot(container);

    expect(honeypot).toHaveAttribute("tabindex", "-1");
    expect(honeypot).toHaveAttribute("autocomplete", "off");

    for (let i = 0; i < 20; i += 1) {
      await user.tab();
      expect(document.activeElement).not.toBe(honeypot);
    }
  });

  it("sends the website field empty when a person submits the form", async () => {
    const user = userEvent.setup();
    renderWithProviders(<LeadForm />);

    await fillRequiredFields(user);
    await user.click(screen.getByRole("button", { name: "Enviar mensaje" }));

    await waitFor(() => expect(h.createLead).toHaveBeenCalledTimes(1));
    expect(h.createLead).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Ana",
        email: "ana@example.com",
        message: "Quiero una torta",
        website: "",
      })
    );
  });

  it("sends whatever a bot types into the website field", async () => {
    const user = userEvent.setup();
    const { container } = renderWithProviders(<LeadForm />);

    await fillRequiredFields(user);
    await user.type(getHoneypot(container), "https://spam.example");
    await user.click(screen.getByRole("button", { name: "Enviar mensaje" }));

    await waitFor(() => expect(h.createLead).toHaveBeenCalledTimes(1));
    expect(h.createLead).toHaveBeenCalledWith(
      expect.objectContaining({ website: "https://spam.example" })
    );
  });
});
