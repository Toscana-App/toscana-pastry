import { apiFetch, clearSession } from "@/lib/api";
import {
  AuthResponse,
  GoogleLinkResponse,
  GoogleSignInResponse,
  UserInfo,
} from "@/types/auth";

export const authService = {
  
  async fetchGoogleNonce(): Promise<{ nonce: string }> {
    return apiFetch<{ nonce: string }>(
      "/auth/google/nonce",
      undefined,
      false,
    );
  },
  
  async loginWithGoogleCredential(
    credential: string,
  ): Promise<GoogleSignInResponse> {
    return apiFetch<GoogleSignInResponse>(
      "/auth/google/signin",
      { method: "POST", body: JSON.stringify({ credential }) },
      false,
    );
  },

  async linkGoogleCredential(
    credential: string,
  ): Promise<GoogleLinkResponse> {
    return apiFetch<GoogleLinkResponse>(
      "/auth/google/link",
      { method: "POST", body: JSON.stringify({ credential }) },
      false,
    );
  },

  async loginWithEmail(email: string): Promise<AuthResponse> {
    return apiFetch<AuthResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify({ email }) },
      false,
    );
  },

  async loginWithPassword(
    email: string,
    password: string,
  ): Promise<AuthResponse> {
    return apiFetch<AuthResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) },
      false,
    );
  },

  async register(input: {
    email: string;
    password: string
    first_name?: string;
  }): Promise<AuthResponse> {
    return apiFetch<AuthResponse>(
      "/auth/register",
      { method: "POST", body: JSON.stringify(input) },
      false,
    );
  },

  async requestPasswordRecovery(
    email: string,
  ): Promise<{ sent: boolean }> {
    return apiFetch<{ sent: boolean }>(
      "/auth/password-recovery",
      { method: "POST", body: JSON.stringify({ email }) },
      false,
    );
  },

  async resetPassword(
    token: string,
    newPassword: string,
  ): Promise<{ reset: boolean }> {
    return apiFetch<{ reset: boolean }>(
      "/auth/reset-password",
      {
        method: "POST",
        body: JSON.stringify({ token, new_password: newPassword }),
      },
      false,
    );
  },

  async getUser(): Promise<UserInfo> {
    return apiFetch<UserInfo>("/auth/me");
  },

  async logout(): Promise<void> {
    try {
      await apiFetch<void>("/auth/logout", { method: "POST" }, false);
    } finally {
      clearSession();
    }
  },
};
