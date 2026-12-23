import { timingSafeEqual } from "node:crypto";
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import { pathToFileURL } from "node:url";
import { createArcaClient } from "facturas";
import { HttpError, errorHttpResponse } from "./errors.js";
import { handleConsult, handleLastAuthorized, handleRequestCae } from "./handlers.js";
import type { Logger, ServiceContext, WsfeLike } from "./types.js";

/** Request bodies are small WSFEv1 payloads; cap them defensively. */
const MAX_BODY_BYTES = 256 * 1024;

export interface ServerDeps {
  wsfe: WsfeLike;
  /** Bearer token expected from core-api. Empty string = fail closed. */
  token: string;
  /** Issuer CUIT (`ARCA_TAX_ID`) this deployment is allowed to invoice under. */
  taxId: string;
  logger: Logger;
}

function sendJson(res: ServerResponse, status: number, body: unknown): void {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "content-length": String(Buffer.byteLength(payload)),
    "cache-control": "no-store",
  });
  res.end(payload);
}

function readJsonBody(req: IncomingMessage): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = [];
    let size = 0;
    req.on("data", (chunk: Buffer) => {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) {
        reject(new HttpError(413, { error: "payload_too_large" }));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => {
      if (chunks.length === 0) {
        resolve({});
        return;
      }
      try {
        resolve(JSON.parse(Buffer.concat(chunks).toString("utf8")));
      } catch {
        reject(new HttpError(400, { error: "bad_request", message: "invalid JSON body" }));
      }
    });
    req.on("error", reject);
  });
}

/** Constant-time bearer comparison; wrong length is an instant mismatch. */
function tokenMatches(provided: string, expected: string): boolean {
  const a = Buffer.from(provided);
  const b = Buffer.from(expected);
  if (a.length !== b.length || a.length === 0) {
    return false;
  }
  return timingSafeEqual(a, b);
}

export function createAppServer(deps: ServerDeps): Server {
  return createServer((req, res) => {
    void (async () => {
      try {
        if (req.method === "GET" && req.url === "/health") {
          sendJson(res, 200, { ok: true });
          return;
        }

        // Fail closed: without a configured token, business routes are dead
        // (only /health stays up for container health checks).
        if (!deps.token) {
          sendJson(res, 503, { error: "service_disabled" });
          return;
        }

        const header = req.headers["authorization"] ?? "";
        const provided = header.startsWith("Bearer ") ? header.slice("Bearer ".length) : "";
        if (!provided || !tokenMatches(provided, deps.token)) {
          sendJson(res, 401, { error: "unauthorized" });
          return;
        }

        const path = (req.url ?? "").split("?")[0] ?? "";
        if (req.method !== "POST" || !path.startsWith("/arca/")) {
          sendJson(res, 404, { error: "not_found" });
          return;
        }

        const body = await readJsonBody(req);
        const ctx: ServiceContext = { wsfe: deps.wsfe, taxId: deps.taxId, logger: deps.logger };
        if (path === "/arca/last-authorized") {
          sendJson(res, 200, await handleLastAuthorized(ctx, body));
        } else if (path === "/arca/request-cae") {
          sendJson(res, 200, await handleRequestCae(ctx, body));
        } else if (path === "/arca/consult") {
          sendJson(res, 200, await handleConsult(ctx, body));
        } else {
          sendJson(res, 404, { error: "not_found" });
        }
      } catch (error) {
        const { status, body } = errorHttpResponse(error);
        if (status >= 500) {
          deps.logger.error(
            `request ${req.method ?? "?"} ${req.url ?? "?"} failed: ${error instanceof Error ? `${error.name}: ${error.message}` : "unknown error"}`,
          );
        }
        sendJson(res, status, body);
      }
    })();
  });
}

/** This deployment must never invoice against ARCA production. */
export function resolveStartupEnvironment(env: string | undefined): "test" {
  if (env === "production") {
    throw new Error("ARCA_ENVIRONMENT=production is forbidden for this service");
  }
  return "test";
}

function consoleLogger(): Logger {
  return {
    info: (message) => console.info(message),
    warn: (message) => console.warn(message),
    error: (message) => console.error(message),
  };
}

/**
 * WsfeLike stub used when ARCA credentials are not ready: every call rejects
 * with the original configuration error, so endpoints answer 503
 * `afip_credential_missing` instead of the process crashing.
 */
function failingWsfe(error: unknown): WsfeLike {
  const fail = async (): Promise<never> => {
    throw error;
  };
  return { issue: fail, getNextVoucherNumber: fail, lookupVoucher: fail };
}

export async function main(): Promise<void> {
  const logger = consoleLogger();
  const environment = resolveStartupEnvironment(process.env["ARCA_ENVIRONMENT"]);
  const token = process.env["ARCA_SERVICE_TOKEN"] ?? "";
  const taxId = process.env["ARCA_TAX_ID"] ?? "";

  let wsfe: WsfeLike;
  try {
    // The SDK reads ARCA_TAX_ID, ARCA_CERTIFICATE_PEM, ARCA_PRIVATE_KEY_PEM
    // and ARCA_ENVIRONMENT from the process env.
    wsfe = createArcaClient().wsfe;
  } catch (error) {
    logger.warn(
      `ARCA credentials not ready (${error instanceof Error ? error.message : "unknown error"}); issuing endpoints will fail closed until they are provided`,
    );
    wsfe = failingWsfe(error);
  }

  const server = createAppServer({ wsfe, token, taxId, logger });
  const port = Number(process.env["ARCA_SERVICE_PORT"] ?? "8000");
  const bind = process.env["ARCA_SERVICE_BIND"] ?? "127.0.0.1";
  if (!Number.isInteger(port) || port <= 0 || port > 65535) {
    throw new Error(`invalid ARCA_SERVICE_PORT: ${process.env["ARCA_SERVICE_PORT"]}`);
  }
  server.listen(port, bind, () => {
    logger.info(
      `arca-service listening on ${bind}:${String(port)} (environment=${environment}, auth=${token ? "bearer" : "disabled"})`,
    );
  });
}

const isMain = process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  main().catch((error: unknown) => {
    console.error(error instanceof Error ? `${error.name}: ${error.message}` : "fatal startup error");
    process.exitCode = 1;
  });
}