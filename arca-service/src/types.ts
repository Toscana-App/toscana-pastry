import type {
  WsfeAuthorizationOutcome,
  WsfeVoucherInput,
  WsfeVoucherLookupResult,
} from "facturas";

/**
 * Structural subset of the SDK's `WsfeService` used by this service.
 * Declared explicitly so handlers can be tested with injected fakes.
 */
export interface WsfeLike {
  issue(input: {
    data: WsfeVoucherInput;
    voucherNumber: number;
    representedTaxId?: number | string;
  }): Promise<WsfeAuthorizationOutcome>;
  getNextVoucherNumber(input: {
    salesPoint: number;
    voucherType: number;
    representedTaxId?: number | string;
  }): Promise<number>;
  lookupVoucher(input: {
    salesPoint: number;
    voucherType: number;
    number: number;
    representedTaxId?: number | string;
  }): Promise<WsfeVoucherLookupResult>;
}

export interface Logger {
  info(message: string): void;
  warn(message: string): void;
  error(message: string): void;
}

export interface ServiceContext {
  wsfe: WsfeLike;
  /** Issuer CUIT configured for this deployment (`ARCA_TAX_ID`). */
  taxId: string;
  logger: Logger;
}

export interface LastAuthorizedRequest {
  cuit: string;
  punto_venta: number;
  tipo_cbte: number;
}

export interface LastAuthorizedResponse {
  last_authorized: number;
}

export interface RequestCaeRequest {
  cuit: string;
  /** WSFEv1 `FeCAEReq` payload built by the backend domain (`build_fe_cae_request`). */
  fe_cae_req: unknown;
}

export interface RequestCaeResponse {
  resultado: "A" | "R";
  cae: string;
  cae_vto: string | null;
  observaciones: string[];
}

export interface ConsultRequest {
  cuit: string;
  punto_venta: number;
  tipo_cbte: number;
  numero: number;
}

export interface ConsultResponse {
  resultado: string;
  cae: string | null;
  cae_vto: string | null;
  observaciones: string[];
}