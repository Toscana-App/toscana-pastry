import {
  ArcaAuthenticationError,
  ArcaConfigurationError,
  ArcaError,
  ArcaInputError,
} from "facturas";

/** HTTP error carrying the exact wire body this service must return. */
export class HttpError extends Error {
  readonly status: number;
  readonly body: Record<string, unknown>;

  constructor(status: number, body: Record<string, unknown>) {
    super(typeof body["message"] === "string" ? body["message"] : `HTTP ${String(status)}`);
    this.name = "HttpError";
    this.status = status;
    this.body = body;
  }
}

export interface ErrorHttpResponse {
  status: number;
  body: Record<string, unknown>;
}

/**
 * Maps SDK errors to the HTTP contract between core-api and arca-service.
 *
 * Contract (mirrors the backend `AfipClient` error domain):
 * - 503 `afip_credential_missing`: credentials absent or rejected by ARCA.
 * - 502 `afip_unavailable`: transport/soap/service failure — safe for the
 *   backend to reconcile via consult or surface as unavailable.
 * - 400 `bad_request`: malformed input (payload shape, SDK input codes).
 * - 500 `internal_error`: anything unknown; details stay in server logs.
 *
 * Never leaks PEM material, keys or stack traces.
 */
export function errorHttpResponse(error: unknown): ErrorHttpResponse {
  if (error instanceof HttpError) {
    return { status: error.status, body: error.body };
  }
  if (error instanceof ArcaConfigurationError) {
    return {
      status: 503,
      body: { error: "afip_credential_missing", detail: "arca_configuration_missing" },
    };
  }
  if (error instanceof ArcaAuthenticationError) {
    return {
      status: 503,
      body: { error: "afip_credential_missing", detail: "arca_authentication_rejected" },
    };
  }
  if (error instanceof ArcaInputError) {
    return { status: 400, body: { error: "bad_request", code: error.code } };
  }
  if (error instanceof ArcaError) {
    // ArcaTransportError, ArcaSoapFaultError, ArcaServiceError,
    // ArcaLockTimeoutError, ArcaInvalidSoapResponseError and any other ArcaError.
    return { status: 502, body: { error: "afip_unavailable", detail: error.name } };
  }
  return { status: 500, body: { error: "internal_error" } };
}