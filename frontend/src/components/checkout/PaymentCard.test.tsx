import { describe, expect, it } from "vitest";
import { toTrustedCheckoutUrl } from "./PaymentCard";

const PROD_CHECKOUT =
  "https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=123-abc";
const SANDBOX_CHECKOUT =
  "https://sandbox.mercadopago.com.ar/checkout/v1/redirect?pref_id=123-abc";

describe("toTrustedCheckoutUrl", () => {
  it.each([
    ["production checkout (www.mercadopago.com.ar)", PROD_CHECKOUT],
    ["sandbox checkout (sandbox.mercadopago.com.ar)", SANDBOX_CHECKOUT],
    [
      "checkout with a fragment",
      "https://www.mercadopago.com.ar/checkout/v1/redirect?pref_id=1#step",
    ],
  ])("keeps the %s URL intact", (_label, raw) => {
    expect(toTrustedCheckoutUrl(raw)).toBe(raw);
  });

  it.each([
    ["protocol-relative URL", "//evil.com/checkout"],
    ["protocol-relative URL to an allowed host", "//www.mercadopago.com.ar/x"],
    ["user and password", "https://user:pass@www.mercadopago.com.ar/checkout"],
    ["user only", "https://user@www.mercadopago.com.ar/checkout"],
    ["host not listed", "https://evil.com/checkout"],
    ["look-alike suffix", "https://www.mercadopago.com.ar.evil.com/checkout"],
    ["look-alike prefix", "https://evilmercadopago.com.ar/checkout"],
    ["unlisted Mercado Pago subdomain", "https://api.mercadopago.com/checkout"],
    ["plain http", "http://www.mercadopago.com.ar/checkout"],
    ["non-default port", "https://www.mercadopago.com.ar:8443/checkout"],
    ["javascript scheme", "javascript:alert(1)"],
    ["relative path", "/checkout/v1/redirect"],
    ["empty string", ""],
  ])("returns null for %s", (_label, raw) => {
    expect(toTrustedCheckoutUrl(raw)).toBeNull();
  });
});
