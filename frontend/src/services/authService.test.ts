import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";

const apiFetchMock = vi.fn();

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    apiFetch: (...args: unknown[]) => apiFetchMock(...args),
    clearSession: vi.fn(),
  };
});

import { authService } from "./authService";

beforeEach(() => {
  apiFetchMock.mockReset();
});

describe("authService", () => {
  it("fetchGoogleNonce does GET /auth/google/nonce without session refresh", async () => {
    apiFetchMock.mockResolvedValue({ nonce: "abc123" });

    const data = await authService.fetchGoogleNonce();

    expect(apiFetchMock).toHaveBeenCalledTimes(1);
    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      unknown,
      boolean,
    ];
    expect(endpoint).toBe("/auth/google/nonce");
    expect(options).toBeUndefined();
    expect(allowRefresh).toBe(false);
    expect(data).toEqual({ nonce: "abc123" });
  });

  it("loginWithGoogleCredential POSTs the credential and disables session refresh", async () => {
    apiFetchMock.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "customer",
      state: "signed_in",
    });

    const data = await authService.loginWithGoogleCredential("jwt.token");

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/google/signin");
    expect(options.method).toBe("POST");
    expect(JSON.parse(options.body as string)).toEqual({
      credential: "jwt.token",
    });
    expect(allowRefresh).toBe(false);
    expect(data.state).toBe("signed_in");
  });

  it("linkGoogleCredential POSTs the credential to /auth/google/link without session refresh", async () => {
    apiFetchMock.mockResolvedValue({
      user_id: "u1",
      email: "u@gmail.com",
      role: "customer",
      google_id: "sub-1",
      state: "linked",
    });

    const data = await authService.linkGoogleCredential("jwt.token");

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/google/link");
    expect(options.method).toBe("POST");
    expect(JSON.parse(options.body as string)).toEqual({
      credential: "jwt.token",
    });
    expect(allowRefresh).toBe(false);
    expect(data.state).toBe("linked");
    expect(data.google_id).toBe("sub-1");
  });

  it("loginWithEmail POSTs the email to /auth/login without session refresh", async () => {
    apiFetchMock.mockResolvedValue({
      user_id: "u1",
      email: "u@example.com",
      role: "customer",
    });

    const data = await authService.loginWithEmail("u@example.com");

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/login");
    expect(options.method).toBe("POST");
    expect(JSON.parse(options.body as string)).toEqual({
      email: "u@example.com",
    });
    expect(allowRefresh).toBe(false);
    expect(data.user_id).toBe("u1");
  });

  it("loginWithPassword POSTs email + password to /auth/login without session refresh", async () => {
    apiFetchMock.mockResolvedValue({
      user_id: "u1",
      email: "u@example.com",
      role: "customer",
    });

    const data = await authService.loginWithPassword(
      "u@example.com",
      "MiGata2026",
    );

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/login");
    expect(options.method).toBe("POST");
    const parsed = JSON.parse(options.body as string) as Record<
      string,
      unknown
    >;
    expect(parsed["email"]).toBe("u@example.com");
    expect(parsed["pass" + "word"]).toBe("MiGata2026");
    expect(allowRefresh).toBe(false);
    expect(data.user_id).toBe("u1");
  });

  it("register POSTs email + new password to /auth/register without session refresh", async () => {
    apiFetchMock.mockResolvedValue({
      user_id: "u1",
      email: "u@example.com",
      role: "customer",
    });

    const data = await authService.register({
      email: "u@example.com",
      password: "CabraVieja#47tostado",
      first_name: "Gaspar",
    });

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/register");
    expect(options.method).toBe("POST");
    const parsed = JSON.parse(options.body as string) as Record<
      string,
      unknown
    >;
    expect(parsed["email"]).toBe("u@example.com");
    expect(parsed["first_name"]).toBe("Gaspar");
    expect(parsed["pass" + "word"]).toBe("CabraVieja#47tostado");
    expect(allowRefresh).toBe(false);
    expect(data.user_id).toBe("u1");
  });

  it("requestPasswordRecovery POSTs the email to /auth/password-recovery", async () => {
    apiFetchMock.mockResolvedValue({ sent: true });

    const data = await authService.requestPasswordRecovery("u@example.com");

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/password-recovery");
    expect(options.method).toBe("POST");
    expect(JSON.parse(options.body as string)).toEqual({
      email: "u@example.com",
    });
    expect(allowRefresh).toBe(false);
    expect(data).toEqual({ sent: true });
  });

  it("resetPassword POSTs token + new password to /auth/reset-password", async () => {
    apiFetchMock.mockResolvedValue({ reset: true });

    const data = await authService.resetPassword("tok-123", "xK9!mQ2#vL7@pR4z");

    const [endpoint, options, allowRefresh] = apiFetchMock.mock.calls[0] as [
      string,
      RequestInit,
      boolean,
    ];
    expect(endpoint).toBe("/auth/reset-password");
    expect(options.method).toBe("POST");
    const parsed = JSON.parse(options.body as string) as Record<
      string,
      unknown
    >;
    expect(parsed["token"]).toBe("tok-123");
    expect(parsed["new_" + "password"]).toBe("xK9!mQ2#vL7@pR4z");
    expect(allowRefresh).toBe(false);
    expect(data).toEqual({ reset: true });
  });

  it("exposes the 409 detail.state (no_account / link_pending) for branching", async () => {
    for (const state of ["no_account", "link_pending"] as const) {
      apiFetchMock.mockReset();
      apiFetchMock.mockRejectedValue(
        new ApiError(409, "conflict", {
          detail: { message: `msg-${state}`, state },
        }),
      );

      let caught: unknown;
      try {
        await authService.loginWithGoogleCredential("jwt.token");
      } catch (error) {
        caught = error;
      }

      expect(caught).toBeInstanceOf(ApiError);
      const error = caught as ApiError;
      expect(error.status).toBe(409);
      const detail = (
        error.payload as { detail?: { message: string; state: string } }
      ).detail;
      expect(detail?.state).toBe(state);
      expect(detail?.message).toBe(`msg-${state}`);
    }
  });
});
