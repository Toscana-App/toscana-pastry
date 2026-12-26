/**
 * Resolves a stored file path (relative to the data directory, as in
 * `files.storage_path`) to an absolute path inside that directory.
 *
 * Returns null for anything that could leave it: absolute or drive paths,
 * backslashes, `.`/`..`/empty segments, `~` and NUL bytes. Callers answer 400.
 */
import { isAbsolute, relative, resolve, sep } from 'path';

const UNSAFE_CHARACTERS = /[\\\0~]/;
const DRIVE_PREFIX = /^[A-Za-z]:/;
const UNSAFE_SEGMENTS = new Set(['', '.', '..']);

export function resolveDataFilePath(dataDir: string, requested: string): string | null {
  if (!requested || UNSAFE_CHARACTERS.test(requested)) return null;
  if (isAbsolute(requested) || DRIVE_PREFIX.test(requested)) return null;
  if (requested.split('/').some((segment) => UNSAFE_SEGMENTS.has(segment))) return null;

  const root = resolve(dataDir);
  const absolute = resolve(root, requested);
  const fromRoot = relative(root, absolute);
  if (!fromRoot || fromRoot.startsWith(`..${sep}`) || fromRoot === '..' || isAbsolute(fromRoot)) {
    return null;
  }
  return absolute;
}
