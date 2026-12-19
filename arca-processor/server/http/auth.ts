/**
 * Auth middleware + CORS para la superficie /api.
 *
 * - ARCA_API_TOKEN: Bearer token obligatorio para /api/*.
 *   Exento: GET /api/_hono/health (lo usa el healthcheck de compose).
 * - Fail-closed: en NODE_ENV=production, si el token no está definido el
 *   módulo lanza al importar y el proceso no arranca.
 * - Dev (sin token, no production): avisa y deja la API abierta.
 * - CORS: ARCA_CORS_ORIGIN (separado por coma). Solo los origins de la
 *   lista reciben cabeceras de acceso; el resto queda bloqueado por el
 *   navegador.
 */
import type { MiddlewareHandler } from 'hono';

export interface AuthOptions {
  token: string | null;
  origins: string[];
  production?: boolean;
}

const HEALTH_PATH = '/api/_hono/health';

function timingSafeEqual(a: string, b: string): boolean {
  const enc = new TextEncoder();
  const ba = enc.encode(a);
  const bb = enc.encode(b);
  if (ba.byteLength !== bb.byteLength) return false;
  let diff = 0;
  for (let i = 0; i < ba.byteLength; i += 1) diff |= (ba[i] ?? 0) ^ (bb[i] ?? 0);
  return diff === 0;
}

export function createApiAuth(opts: AuthOptions) {
  if (opts.production && !opts.token) {
    throw new Error('ARCA_API_TOKEN es obligatorio en production (ver .env.example)');
  }
  if (!opts.token) {
    console.warn('⚠️  ARCA_API_TOKEN no definido: /api queda abierto (solo dev)');
  }
  const origins = new Set(opts.origins.map((o) => o.trim()).filter(Boolean));

  const cors: MiddlewareHandler = async (c, next) => {
    const origin = c.req.header('origin');
    if (origin && origins.has(origin)) {
      c.header('Access-Control-Allow-Origin', origin);
      c.header('Access-Control-Allow-Methods', 'GET,POST,PUT,PATCH,DELETE,OPTIONS');
      c.header('Access-Control-Allow-Headers', 'Content-Type,Authorization');
      c.header('Vary', 'Origin');
    }
    if (c.req.method === 'OPTIONS') {
      return c.body(null, 204);
    }
    return next();
  };

  const auth: MiddlewareHandler = async (c, next) => {
    if (c.req.path === HEALTH_PATH) return next();
    if (!opts.token) return next();
    const header = c.req.header('authorization') ?? '';
    const [scheme, value] = header.split(' ');
    if (scheme?.toLowerCase() !== 'bearer' || !value || !timingSafeEqual(value, opts.token)) {
      return c.json({ success: false, error: 'Unauthorized' }, 401);
    }
    await next();
  };

  return { cors, auth };
}

// Instancia por defecto: configurada vía variables de entorno.
const originsEnv = process.env.ARCA_CORS_ORIGIN ?? 'http://localhost:3000';
export const apiAuth = createApiAuth({
  token: process.env.ARCA_API_TOKEN || null,
  origins: originsEnv.split(','),
  production: process.env.NODE_ENV === 'production',
});
