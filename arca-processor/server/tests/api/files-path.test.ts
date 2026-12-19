/**
 * GET /api/files/* never serves a file outside the data directory
 * (absolute paths like /proc/self/environ hold ARCA_API_TOKEN).
 */

import { describe, it, expect } from 'vitest';
import { app } from '../../http/app.js';

describe('GET /api/files/* path guard', () => {
  it.each([
    // Multi-segment paths reach this route (a single segment is /:id).
    ['/api/files/%2Fproc/self/environ'],
    ['/api/files/%2Fetc/passwd'],
    ['/api/files/input/..%2F..%2Fserver%2F.env'],
    ['/api/files/input/..%5C..%5Cserver%5C.env'],
  ])('rejects %s with 400', async (url) => {
    const res = await app.request(url);
    expect(res.status).toBe(400);
  });

  it('answers 404 for a missing file inside the data directory', async () => {
    const res = await app.request('/api/files/input/__no_such_file__.pdf');
    expect(res.status).toBe(404);
  });
});
