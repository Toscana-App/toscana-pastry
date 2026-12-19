/**
 * GET /api/files/* only serves files inside the data directory.
 * Absolute paths, parent segments and encoded tricks must never resolve.
 */

import { describe, it, expect } from 'vitest';
import { join } from 'path';
import { resolveDataFilePath } from '../../../utils/data-file-path';

const DATA_DIR = '/app/data';

describe('resolveDataFilePath', () => {
  it('resolves a storage path relative to the data directory', () => {
    expect(resolveDataFilePath(DATA_DIR, 'input/factura.pdf')).toBe(
      join(DATA_DIR, 'input/factura.pdf')
    );
  });

  it('resolves a nested finalized path', () => {
    expect(resolveDataFilePath(DATA_DIR, 'finalized/2026-11/30-12345678-9_1.pdf')).toBe(
      join(DATA_DIR, 'finalized/2026-11/30-12345678-9_1.pdf')
    );
  });

  it.each([
    ['/proc/self/environ'],
    ['/etc/passwd'],
    ['/app/data/input/factura.pdf'],
    ['//proc/self/environ'],
    ['C:\\Windows\\win.ini'],
    ['\\\\server\\share\\f.pdf'],
  ])('rejects the absolute path %s', (requested) => {
    expect(resolveDataFilePath(DATA_DIR, requested)).toBeNull();
  });

  it.each([
    ['../server/.env'],
    ['input/../../server/.env'],
    ['input\\..\\..\\server\\.env'],
    ['./input/factura.pdf'],
    ['input//factura.pdf'],
    ['~/secret'],
    [''],
    ['input/fact\0ura.pdf'],
  ])('rejects the unsafe relative path %j', (requested) => {
    expect(resolveDataFilePath(DATA_DIR, requested)).toBeNull();
  });
});
