import type { FileRouteTypes } from "@/routeTree.gen";

/** "/pedidos/$id/editar" -> `/pedidos/${string}/editar` */
type FillParams<Path extends string> = Path extends `${infer Head}/$${infer Rest}`
  ? Rest extends `${string}/${infer Tail}`
    ? `${Head}/${string}/${FillParams<Tail>}`
    : `${Head}/${string}`
  : Path;

type AppPath = FillParams<FileRouteTypes["to"]>;

/** Internal URL checked against the generated route tree. */
export type AppHref = AppPath | `${AppPath}?${string}` | `${AppPath}#${string}`;

/**
 * Marks a runtime path (e.g. the `from` param) as navigable. Only for values
 * already sanitized by `safeRedirectTarget`; unknown paths render the 404.
 */
export function runtimeHref(path: string): AppHref {
  return path as AppHref;
}
