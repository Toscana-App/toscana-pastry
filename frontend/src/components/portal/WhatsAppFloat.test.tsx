import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { WhatsAppFloat } from "./WhatsAppFloat";

const nav = vi.hoisted(() => ({ pathname: "/" }));
vi.mock("@/router/navigation", () => ({ usePathname: () => nav.pathname }));

function bottomOf(): string {
  return getComputedStyle(screen.getByRole("link", { name: "Contactar por WhatsApp" })).bottom;
}

describe("WhatsAppFloat", () => {
  it("sits higher on /checkout so it does not cover Continuar on phones", () => {
    nav.pathname = "/";
    const { unmount } = renderWithProviders(<WhatsAppFloat />);
    const normal = bottomOf();
    unmount();

    nav.pathname = "/checkout";
    renderWithProviders(<WhatsAppFloat />);

    expect(bottomOf()).not.toBe(normal);
  });
});
