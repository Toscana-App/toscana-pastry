import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// US-SEC-08 (S4): services must build API paths with `apiPath` so ids are
// percent-encoded. This guard scans the service sources for template literals
// that interpolate a value right after `/` or `=` without the `apiPath` tag.

const SRC_DIR = dirname(dirname(fileURLToPath(import.meta.url)));
const UNSAFE_INTERPOLATION_PREFIXES = new Set(["/", "="]);

interface TemplateFrame {
  kind: "template";
  tagged: boolean;
}

interface ExpressionFrame {
  kind: "expression";
  braces: number;
}

type Frame = TemplateFrame | ExpressionFrame;

/** Returns the 1-based lines with an untagged `/${...}` or `=${...}`. */
function findUnsafeInterpolations(source: string): number[] {
  const lines: number[] = [];
  const stack: Frame[] = [];
  let line = 1;
  let i = 0;

  const top = (): Frame | undefined => stack[stack.length - 1];
  const taggedWithApiPath = (index: number): boolean =>
    /\bapiPath\s*$/.test(source.slice(Math.max(0, index - 20), index));

  while (i < source.length) {
    const char = source[i];
    const frame = top();
    if (char === "\n") line += 1;

    if (frame?.kind === "template") {
      if (char === "\\") {
        i += 2;
        continue;
      }
      if (char === "`") {
        stack.pop();
        i += 1;
        continue;
      }
      if (char === "$" && source[i + 1] === "{") {
        const previous = source[i - 1];
        if (!frame.tagged && UNSAFE_INTERPOLATION_PREFIXES.has(previous)) {
          lines.push(line);
        }
        stack.push({ kind: "expression", braces: 0 });
        i += 2;
        continue;
      }
      i += 1;
      continue;
    }

    if (char === "/" && source[i + 1] === "/") {
      const end = source.indexOf("\n", i);
      i = end === -1 ? source.length : end;
      continue;
    }
    if (char === "/" && source[i + 1] === "*") {
      const end = source.indexOf("*/", i + 2);
      const stop = end === -1 ? source.length : end + 2;
      line += source.slice(i, stop).split("\n").length - 1;
      i = stop;
      continue;
    }
    if (char === '"' || char === "'") {
      let j = i + 1;
      while (j < source.length && source[j] !== char && source[j] !== "\n") {
        j += source[j] === "\\" ? 2 : 1;
      }
      i = j + 1;
      continue;
    }
    if (char === "`") {
      stack.push({ kind: "template", tagged: taggedWithApiPath(i) });
      i += 1;
      continue;
    }
    if (frame?.kind === "expression") {
      if (char === "{") frame.braces += 1;
      if (char === "}") {
        if (frame.braces === 0) stack.pop();
        else frame.braces -= 1;
      }
    }
    i += 1;
  }
  return lines;
}

function listFiles(dir: string, accept: (path: string) => boolean): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return listFiles(path, accept);
    return accept(path) ? [path] : [];
  });
}

const isSource = (path: string): boolean =>
  /\.tsx?$/.test(path) && !/\.test\.tsx?$/.test(path);

const serviceFiles = listFiles(join(SRC_DIR, "services"), isSource);
const moduleServiceFiles = listFiles(join(SRC_DIR, "modules"), (path) =>
  /[\\/]service\.ts$/.test(path),
);

const asCases = (files: string[]): string[] =>
  files.map((path) => relative(SRC_DIR, path).split("\\").join("/"));

describe("findUnsafeInterpolations", () => {
  it.each([
    ["an id after a slash", "apiFetch(`/orders/${id}`)", [1]],
    ["a query value", "apiFetch(`/x?status=${status}`)", [1]],
    ["a nested template", "f(`${BASE}${q ? `?a=${q}` : ''}`)", [1]],
  ])("flags %s", (_label, source, expected) => {
    expect(findUnsafeInterpolations(source)).toEqual(expected);
  });

  it.each([
    ["apiPath", "apiFetch(apiPath`/orders/${id}?a=${b}`)"],
    ["a constant base plus apiPath", "apiFetch(BASE + apiPath`/${id}`)"],
    ["a prebuilt query string", "apiFetch(`${BASE}${qs ? `?${qs}` : ''}`)"],
    ["a file name", "download(`pricelist_${audience}.csv`)"],
    ["a comment", "// `/orders/${id}`"],
    ["a quoted string", "const a = '`/orders/${id}`';"],
  ])("accepts %s", (_label, source) => {
    expect(findUnsafeInterpolations(source)).toEqual([]);
  });
});

describe("API paths in src/services use apiPath", () => {
  it("finds the service files", () => {
    expect(serviceFiles.length).toBeGreaterThan(0);
  });

  it.each(asCases(serviceFiles))("%s", (file) => {
    const source = readFileSync(join(SRC_DIR, file), "utf8");
    expect(findUnsafeInterpolations(source)).toEqual([]);
  });
});

describe("API paths in src/modules/*/service.ts use apiPath", () => {
  it("finds the module services", () => {
    expect(moduleServiceFiles.length).toBeGreaterThan(0);
  });

  it.each(asCases(moduleServiceFiles))("%s", (file) => {
    const source = readFileSync(join(SRC_DIR, file), "utf8");
    expect(findUnsafeInterpolations(source)).toEqual([]);
  });
});
