import {
  Link as TanStackLink,
  useLocation,
  useRouter as useTanStackRouter,
  useRouterState,
} from "@tanstack/react-router";
import type { CSSProperties, ReactNode } from "react";
import { useMemo } from "react";
import type { AppHref } from "@/router/href";

/**
 * Drop-in navigation surface for the components ported from Next.js.
 * URLs stay the single source of truth for shareable UI state; every call
 * goes through TanStack Router (`href` navigation + intent preloading on
 * `Link`). Route files are the typed layer: they declare params/search with
 * `createFileRoute`, these hooks only adapt the old call sites.
 */
export function useRouter() {
  const router = useTanStackRouter();
  return useMemo(
    () => ({
      push: (href: AppHref) => router.navigate({ href }),
      replace: (href: AppHref) => router.navigate({ href, replace: true }),
      back: () => router.history.back(),
      refresh: () => router.invalidate(),
    }),
    [router],
  );
}

export function useParams<T extends Record<string, string>>(): T {
  const params = useRouterState({
    select: (state) => state.matches.at(-1)?.params as Record<string, string> | undefined,
  });
  return (params ?? {}) as T;
}

export function usePathname(): string {
  return useLocation().pathname;
}

/** Search string of the current URL, as `URLSearchParams` (Next semantics). */
export function useSearchParams(): URLSearchParams {
  const location = useLocation();
  return new URLSearchParams(location.searchStr);
}

export interface CompatLinkProps {
  href: AppHref;
  className?: string;
  style?: CSSProperties;
  children?: ReactNode;
  onClick?: (event: React.MouseEvent<HTMLAnchorElement>) => void;
  target?: string;
  rel?: string;
  [key: `data-${string}`]: string | undefined;
}

/** TanStack `Link` (intent preloading by default) behind the old `href` API. */
export function Link(props: CompatLinkProps) {
  const { href, children, ...rest } = props;
  return (
    <TanStackLink to={href as never} preload="intent" {...rest}>
      {children}
    </TanStackLink>
  );
}
