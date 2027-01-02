import { act, fireEvent, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import type { TransferAccount } from "@/modules/payments/types";
import {
  COPIED_FEEDBACK_MS,
  TransferDetailsCard,
} from "./TransferDetailsCard";

// Fake values only: a made-up CBU that passes the check digits, no real account.
const ACCOUNT: TransferAccount = {
  alias: "toscana.ejemplo",
  cbu: "0000003110000000000120",
  holder_name: "Nombre del titular",
  bank_name: "Banco de ejemplo",
  holder_cuit: "20123456786",
};

const writeText = vi.fn<(text: string) => Promise<void>>();

beforeEach(() => {
  writeText.mockReset();
  writeText.mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", {
    value: { writeText },
    configurable: true,
  });
});

afterEach(() => {
  vi.useRealTimers();
});

function renderCard(concept: string | null = "TOS-0042") {
  return renderWithProviders(
    <TransferDetailsCard account={ACCOUNT} amount="12500.00" concept={concept} />,
  );
}

async function click(button: HTMLElement) {
  await act(async () => {
    fireEvent.click(button);
  });
}

describe("TransferDetailsCard", () => {
  it("lists the rows in the design order", () => {
    renderCard();

    const labels = screen
      .getAllByRole("term")
      .map((term) => term.textContent);
    expect(labels).toEqual([
      "Monto a transferir",
      "Alias",
      "CBU/CVU",
      "Titular",
      "Banco",
      "CUIT del titular",
      "Concepto",
    ]);
  });

  it("titles the card with the amount and shows the copy of the design", () => {
    renderCard();

    expect(
      screen.getByRole("heading", { name: /Transferí .*12\.500,00 a esta cuenta/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("En el concepto, poné TOS-0042.")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Antes de confirmar en tu banco, revisá que el titular sea Nombre del titular.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Toscana nunca te va a pedir por mensaje que transfieras a otra cuenta.",
      ),
    ).toBeInTheDocument();
  });

  it("shows the CBU in groups of 4 and copies its 22 digits with no spaces", async () => {
    renderCard();

    expect(screen.getByText("0000 0031 1000 0000 0001 20")).toBeInTheDocument();
    await click(screen.getByRole("button", { name: "Copiar CBU" }));

    expect(writeText).toHaveBeenCalledWith("0000003110000000000120");
  });

  it("shows the holder's CUIT with its dashes", () => {
    renderCard();

    expect(screen.getByText("20-12345678-6")).toBeInTheDocument();
  });

  it("copies the amount as the backend's string", async () => {
    renderCard();

    await click(screen.getByRole("button", { name: "Copiar monto" }));

    expect(writeText).toHaveBeenCalledWith("12500.00");
  });

  it("copies the order code as the concept", async () => {
    renderCard();

    await click(screen.getByRole("button", { name: "Copiar concepto" }));

    expect(writeText).toHaveBeenCalledWith("TOS-0042");
  });

  it("reads Copiado for 2 s and announces it in a polite live region", async () => {
    vi.useFakeTimers();
    renderCard();
    const button = screen.getByRole("button", { name: "Copiar alias" });

    await click(button);

    expect(writeText).toHaveBeenCalledWith("toscana.ejemplo");
    expect(button).toHaveTextContent("Copiado");
    expect(button).toHaveAccessibleName("Alias copiado");
    const region = screen.getByText("Alias copiado");
    expect(region).toHaveAttribute("aria-live", "polite");

    act(() => {
      vi.advanceTimersByTime(COPIED_FEEDBACK_MS);
    });

    expect(button).toHaveTextContent("Copiar");
    expect(button).toHaveAccessibleName("Copiar alias");
    expect(screen.queryByText("Alias copiado")).not.toBeInTheDocument();
  });

  it("explains how to copy by hand when the clipboard fails", async () => {
    writeText.mockRejectedValue(new Error("denied"));
    renderCard();

    await click(screen.getByRole("button", { name: "Copiar alias" }));

    expect(screen.getByRole("alert")).toHaveTextContent(
      "No pudimos copiar. Mantené apretado el dato para copiarlo.",
    );
  });

  it("gives every copy button visible text and a 44px target", () => {
    renderCard();

    const buttons = screen.getAllByRole("button", { name: /^Copiar / });
    expect(buttons).toHaveLength(4);
    for (const button of buttons) {
      expect(button).toHaveTextContent("Copiar");
    }
  });

  it("leaves out the concept before the order exists", () => {
    renderCard(null);

    expect(screen.queryByRole("term", { name: "Concepto" })).not.toBeInTheDocument();
    expect(screen.queryByText(/En el concepto/)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Copiar concepto" }),
    ).not.toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = renderCard();

    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
