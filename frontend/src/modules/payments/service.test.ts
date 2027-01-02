import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "@/lib/api";
import { fetchPaymentMethods, toPaymentMethods } from "./service";

vi.mock("@/lib/api", () => ({ apiFetch: vi.fn() }));

const ACCOUNT = {
  alias: "toscana.ejemplo",
  cbu: "0000003110000000000120",
  holder_name: "Nombre del titular",
  bank_name: "Banco de ejemplo",
  holder_cuit: "20123456786",
};

describe("toPaymentMethods", () => {
  it("keeps transfer with its account", () => {
    expect(
      toPaymentMethods({ methods: ["mercadopago", "cash", "transfer"], transfer_account: ACCOUNT }),
    ).toEqual({ methods: ["mercadopago", "cash", "transfer"], transfer_account: ACCOUNT });
  });

  it("drops transfer when the account did not come", () => {
    expect(
      toPaymentMethods({ methods: ["cash", "transfer"], transfer_account: null }),
    ).toEqual({ methods: ["cash"], transfer_account: null });
  });

  it("drops an account with a missing field and unknown methods", () => {
    const { alias: _alias, ...partial } = ACCOUNT;
    expect(
      toPaymentMethods({ methods: ["cash", "bitcoin", "transfer"], transfer_account: partial }),
    ).toEqual({ methods: ["cash"], transfer_account: null });
  });

  it("ignores the account when transfer is not listed", () => {
    expect(toPaymentMethods({ methods: ["cash"], transfer_account: ACCOUNT })).toEqual({
      methods: ["cash"],
      transfer_account: null,
    });
  });

  it("returns no methods for a malformed body", () => {
    expect(toPaymentMethods(null)).toEqual({ methods: [], transfer_account: null });
  });
});

describe("fetchPaymentMethods", () => {
  beforeEach(() => {
    vi.mocked(apiFetch).mockReset();
  });

  it("calls GET /payment-methods", async () => {
    vi.mocked(apiFetch).mockResolvedValue({ methods: ["cash"], transfer_account: null });

    await expect(fetchPaymentMethods()).resolves.toEqual({
      methods: ["cash"],
      transfer_account: null,
    });
    expect(apiFetch).toHaveBeenCalledWith("/payment-methods");
  });
});
