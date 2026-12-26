/**
 * Error de red/API del módulo ARCA.
 */
export class ArcaApiError extends Error {
  readonly status: number;
  /** true = el servicio no respondió (fuera de alcance / caído). */
  readonly unavailable: boolean;

  constructor(message: string, status: number, unavailable = false) {
    super(message);
    this.name = "ArcaApiError";
    this.status = status;
    this.unavailable = unavailable;
  }
}
