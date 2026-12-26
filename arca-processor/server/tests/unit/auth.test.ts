/**
 * Tests del middleware de auth + CORS (sin dependencias de BD).
 * Se prueba la fábrica createApiAuth con valores explícitos.
 */
import { describe, it, expect, vi } from 'vitest';
import { Hono } from 'hono';
import { createApiAuth, type AuthOptions } from '../../http/auth.js';

const TOKEN = 'test-token-123';

function makeApp(opts: AuthOptions) {
  const app = new Hono();
  const { cors, auth } = createApiAuth(opts);
  app.use('*', cors);
  app.use('/api/*', auth);
  app.get('/api/_hono/health', (c) => c.json({ status: 'ok' }));
  app.get('/api/secret', (c) => c.json({ ok: true }));
  return app;
}

describe('createApiAuth', () => {
  it('rejecta peticiones sin token cuando hay token configurado', async () => {
    const app = makeApp({ token: TOKEN, origins: ['http://localhost:3000'] });
    const res = await app.request('/api/secret');
    expect(res.status).toBe(401);
    expect(await res.json()).toEqual({ success: false, error: 'Unauthorized' });
  });

  it('rejecta token incorrecto', async () => {
    const app = makeApp({ token: TOKEN, origins: [] });
    const res = await app.request('/api/secret', {
      headers: { authorization: `Bearer wrong-token` },
    });
    expect(res.status).toBe(401);
  });

  it('acepta el Bearer token correcto', async () => {
    const app = makeApp({ token: TOKEN, origins: [] });
    const res = await app.request('/api/secret', {
      headers: { authorization: `Bearer ${TOKEN}` },
    });
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ok: true });
  });

  it('exime al health check del token', async () => {
    const app = makeApp({ token: TOKEN, origins: [] });
    const res = await app.request('/api/_hono/health');
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ status: 'ok' });
  });

  it('sin token y fuera de production deja la API abierta (dev)', async () => {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    const app = makeApp({ token: null, origins: [] });
    const res = await app.request('/api/secret');
    expect(res.status).toBe(200);
  });

  it('lanza en production si el token no está definido (fail-closed)', () => {
    expect(() => createApiAuth({ token: null, origins: [], production: true })).toThrow(
      'ARCA_API_TOKEN es obligatorio'
    );
  });

  it('responde cabeceras CORS para el origin permitido', async () => {
    const app = makeApp({ token: TOKEN, origins: ['http://localhost:3000'] });
    const res = await app.request('/api/secret', {
      headers: { origin: 'http://localhost:3000' },
    });
    expect(res.headers.get('access-control-allow-origin')).toBe('http://localhost:3000');
  });

  it('no responde cabeceras CORS para un origin no permitido', async () => {
    const app = makeApp({ token: TOKEN, origins: ['http://localhost:3000'] });
    const res = await app.request('/api/secret', {
      headers: { origin: 'https://malo.example' },
    });
    expect(res.headers.get('access-control-allow-origin')).toBeNull();
  });

  it('resuelve el preflight OPTIONS del origin permitido con 204', async () => {
    const app = makeApp({ token: TOKEN, origins: ['http://localhost:3000'] });
    const res = await app.request('/api/secret', {
      method: 'OPTIONS',
      headers: {
        origin: 'http://localhost:3000',
        'access-control-request-method': 'POST',
      },
    });
    expect(res.status).toBe(204);
    expect(res.headers.get('access-control-allow-origin')).toBe('http://localhost:3000');
    expect(res.headers.get('access-control-allow-headers')).toContain('Authorization');
  });
});
