import type { UpdateProfileInput, UserProfile } from "@/types/auth";

export const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";

export const AUTH_SESSION_CLEARED_EVENT = "auth:session-cleared";

/** Shown for a 5xx with no usable detail. */
export const GENERIC_SERVER_ERROR_MESSAGE = "Ocurrió un error. Intentá de nuevo.";

const SERVER_ERROR_MIN_STATUS = 500;
// The API sends a uuid4; anything else is ignored rather than shown.
const ERROR_ID_PATTERN = /^[A-Za-z0-9-]{1,64}$/;

/** Message for an unhandled server error that carries a support code. */
export function serverErrorMessage(errorId: string): string {
  return `Ocurrió un error. Código: ${errorId}`;
}

function errorIdFrom(payload: unknown): string | null {
  const candidate = (payload as { error_id?: unknown } | null)?.error_id;
  return typeof candidate === "string" && ERROR_ID_PATTERN.test(candidate)
    ? candidate
    : null;
}

/**
 * The stable `code` the backend sends with some errors (409 of a cancellation,
 * for example). Branch on it, never on the message (react.md).
 */
export function apiErrorCode(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null;
  const code = (error.payload as { code?: unknown } | null)?.code;
  return typeof code === "string" ? code : null;
}

export class ApiError extends Error {
  /** Support code of an unhandled server error (`error_id`), if any. */
  public readonly errorId: string | null;

  constructor(
    public readonly status: number,
    message: string,
    public readonly payload: unknown = null,
    /** Segundos restantes hasta que se levante el bloqueo (429, RF-P1-21). */
    public readonly retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
    this.errorId = errorIdFrom(payload);
  }
}

function errorMessageFrom(status: number, body: unknown): string {
  if (status >= SERVER_ERROR_MIN_STATUS) {
    const errorId = errorIdFrom(body);
    if (errorId) return serverErrorMessage(errorId);
    const detail = (body as { detail?: unknown } | null)?.detail;
    return typeof detail === "string" && detail
      ? detail
      : GENERIC_SERVER_ERROR_MESSAGE;
  }

  const candidate =
    (body as { detail?: unknown } | null)?.detail ??
    (body as { message?: unknown } | null)?.message ??
    "An error occurred";
  if (typeof candidate === "string") return candidate;
  if (Array.isArray(candidate)) {
    const firstMsg = (candidate as Array<{ msg?: unknown }>)
      .map((issue) => issue?.msg)
      .find((m): m is string => typeof m === "string");
    return firstMsg ?? "Solicitud inválida";
  }
  return JSON.stringify(candidate);
}

export type ApiPathValue = string | number;

/**
 * Tagged template for API paths: every interpolated value goes through
 * `encodeURIComponent`, so an id cannot add segments (`../`, `/`), a query
 * (`?`) or a fragment (`#`). The literal parts are kept as written. A value of
 * `.` or `..` throws, because the URL parser treats it (even encoded) as a dot
 * segment. Use it for the path and literal query keys; append query strings
 * built with `URLSearchParams` after it.
 *
 * @example apiPath`/orders/${orderId}/payment`
 */
export function apiPath(
  strings: TemplateStringsArray,
  ...values: ApiPathValue[]
): string {
  return strings.reduce((path, literal, index) => {
    if (index >= values.length) return path + literal;
    const value = String(values[index]);
    if (value === "." || value === "..") {
      throw new Error(`Invalid API path value: ${JSON.stringify(value)}`);
    }
    return path + literal + encodeURIComponent(value);
  }, "");
}

/** RF-P1-21: el backend emite Retry-After en TODOS los 429 de /auth — la FE
 *  lo usa como fuente de verdad del countdown de lockout (RNF-P1-14). */
function parseRetryAfter(response: Response): number | undefined {
  const raw = response.headers?.get("Retry-After");
  if (!raw) return undefined;
  const value = Number(raw);
  return Number.isFinite(value) && value > 0 ? value : undefined;
}

let refreshInFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
          method: "POST",
          credentials: "include",
        });
        return response.ok;
      } catch {
        return false;
      } finally {
        refreshInFlight = null;
      }
    })();
  }

  return refreshInFlight;
}

export async function authorizedFetch(
  endpoint: string,
  options: RequestInit = {},
  allowRefresh = true,
): Promise<Response> {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    credentials: "include",
  });

  if (response.status === 401 && allowRefresh) {
    if (await refreshSession()) {
      return authorizedFetch(endpoint, options, false);
    }
    clearSession();
  }

  return response;
}

function bodyIsFormData(body: unknown): boolean {
  return typeof FormData !== "undefined" && body instanceof FormData;
}

export async function apiFetch<T>(
  endpoint: string,
  options: RequestInit = {},
  allowRefresh = true
): Promise<T> {
  const response = await authorizedFetch(
    endpoint,
    {
      ...options,
      headers: {
        ...(bodyIsFormData(options.body)
          ? {}
          : { "Content-Type": "application/json" }),
        ...options.headers,
      },
    },
    allowRefresh,
  );

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      errorMessageFrom(response.status, body),
      body,
      parseRetryAfter(response),
    );
  }

  if (response.status === 204) return undefined as T;

  return response.json() as Promise<T>;
}

export async function apiFetchText(
  endpoint: string,
  options: RequestInit = {},
  allowRefresh = true,
): Promise<string> {
  const response = await authorizedFetch(endpoint, options, allowRefresh);

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      errorMessageFrom(response.status, body),
      body,
      parseRetryAfter(response),
    );
  }

  return response.text();
}

export interface Tenant {
  id: string;
  user_id: string;
  name: string;
  currency: string;
  city: string | null;
}

export interface TenantResponse {
  tenant: Tenant;
}

export interface CreateTenantInput {
  name: string;
  city?: string | null;
}

export async function getTenant(): Promise<TenantResponse> {
  return apiFetch<TenantResponse>("/tenant");
}

export async function createTenant(
  input: CreateTenantInput,
): Promise<TenantResponse> {
  return apiFetch<TenantResponse>("/tenant", {
    method: "POST",
    body: JSON.stringify({ name: input.name, city: input.city ?? null }),
  });
}

export async function getMyProfile(): Promise<UserProfile> {
  return apiFetch<UserProfile>("/profile");
}

export async function updateMyProfile(
  input: UpdateProfileInput,
): Promise<UserProfile> {
  return apiFetch<UserProfile>("/profile", {
    method: "PATCH",
    body: JSON.stringify(input),
  });
}

export interface BusinessApplication {
  id: string;
  user_id: string;
  status: "pending" | "approved" | "rejected";
  first_name: string;
  last_name: string;
  dni: string;
  street_line_1: string;
  city: string;
  created_at: string;
  decided_at: string | null;
}

export interface BusinessApplicationItem {
  id: string;
  user_id: string;
  email: string;
  first_name: string;
  last_name: string;
  dni: string;
  street_line_1: string;
  city: string;
  status: "pending" | "approved" | "rejected";
  created_at: string;
}

export interface BusinessApplicationListResponse {
  total: number;
  applications: BusinessApplicationItem[];
}

export interface ApplyBusinessInput {
  first_name: string;
  last_name: string;
  dni: string;
  street_line_1: string;
  city: string;
}

export async function getMyBusinessApplication(): Promise<
  BusinessApplication | null
> {
  try {
    return await apiFetch<BusinessApplication>("/business-applications/mine");
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

export async function applyForBusiness(
  input: ApplyBusinessInput,
): Promise<BusinessApplication> {
  return apiFetch<BusinessApplication>("/business-applications", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export async function getAdminBusinessApplications(
  status = "pending",
): Promise<BusinessApplicationListResponse> {
  return apiFetch<BusinessApplicationListResponse>(
    apiPath`/admin/business-applications?status=${status}`,
  );
}

export async function approveBusinessApplication(
  id: string,
): Promise<{ id: string; status: string }> {
  return apiFetch<{ id: string; status: string }>(
    apiPath`/admin/business-applications/${id}/approve`,
    { method: "POST" },
  );
}

export async function rejectBusinessApplication(
  id: string,
): Promise<{ id: string; status: string }> {
  return apiFetch<{ id: string; status: string }>(
    apiPath`/admin/business-applications/${id}/reject`,
    { method: "POST" },
  );
}

export function clearSession() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(AUTH_SESSION_CLEARED_EVENT));
  }
}
