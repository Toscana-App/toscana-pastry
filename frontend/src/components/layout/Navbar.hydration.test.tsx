import { ChakraProvider, LocaleProvider } from "@chakra-ui/react";
import { act } from "react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { system } from "@/components/ui/theme";
import { Navbar } from "./Navbar";

const authPhase = vi.hoisted(() => ({ phase: "server" as string }));
const usePathname = vi.hoisted(() => vi.fn(() => "/admin"));

vi.mock("@/router/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn(), forward: vi.fn(), refresh: vi.fn(), prefetch: vi.fn() }),
  useParams: () => ({}),
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; [key: string]: unknown }) => <a href={href} {...rest}>{children}</a>,
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => {
    if (authPhase.phase === "server") {
      return { user: null, isAuthenticated: false, loading: true, logout: vi.fn(), refresh: vi.fn() };
    }
    if (authPhase.phase === "client-first") {
      // Primer render cliente: /auth/me ya resolvió (loading=false), como cuando
      // el Suspense del Navbar hidrata despues de AuthProvider.
      return {
        user: { email: "ana@toscana.com", role: "admin" },
        isAuthenticated: true,
        loading: false,
        logout: vi.fn(),
        refresh: vi.fn(),
      };
    }
    if (authPhase.phase === "client-anon") {
      return { user: null, isAuthenticated: false, loading: false, logout: vi.fn(), refresh: vi.fn() };
    }
    return {
      user: { email: "ana@toscana.com", role: "admin" },
      isAuthenticated: true,
      loading: false,
      logout: vi.fn(),
      refresh: vi.fn(),
    };
  },
}));

vi.mock("@/hooks/useCartCount", () => ({ useCartCount: () => 0 }));

function withProviders(ui: React.ReactElement) {
  return (
    <ChakraProvider value={system}>
      <LocaleProvider locale="es-AR">{ui}</LocaleProvider>
    </ChakraProvider>
  );
}

describe("Navbar hydration", () => {
  let root: ReturnType<typeof hydrateRoot> | null = null;
  let container: HTMLDivElement | null = null;
  const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

  beforeEach(() => {
    authPhase.phase = "server";
    usePathname.mockReturnValue("/admin");
  });

  afterEach(async () => {
    if (root) {
      await act(async () => root?.unmount());
      root = null;
    }
    container?.remove();
    container = null;
    errorSpy.mockClear();
  });

  async function hydrateWith(clientPhase: string) {
    const serverHtml = renderToString(withProviders(<Navbar />));
    expect(serverHtml).not.toContain("Menú");
    expect(serverHtml).not.toContain("Login");
    const el = document.createElement("div");
    el.innerHTML = serverHtml;
    document.body.appendChild(el);
    container = el;
    const recoverable: unknown[][] = [];
    authPhase.phase = clientPhase;
    await act(async () => {
      root = hydrateRoot(el, withProviders(<Navbar />), {
        onRecoverableError: (error: unknown, ...args: unknown[]) => {
          recoverable.push([error, ...args]);
        },
      });
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    return { el, recoverable };
  }

  it("hidrata sin mismatch con sesión cuando el primer render cliente ya tiene loading=false", async () => {
    const { el, recoverable } = await hydrateWith("client-first");
    const hydrationErrors = errorSpy.mock.calls
      .map((args) => args.map(String).join(" "))
      .filter((msg) => /hydrat|#418|Text content|did not match/i.test(msg));
    expect(hydrationErrors).toEqual([]);
    expect(recoverable).toEqual([]);
    expect(el.textContent).toContain("Menú");
  });

  it("hidrata sin mismatch anónimo cuando el primer render cliente ya tiene loading=false", async () => {
    const { el, recoverable } = await hydrateWith("client-anon");
    const hydrationErrors = errorSpy.mock.calls
      .map((args) => args.map(String).join(" "))
      .filter((msg) => /hydrat|#418|Text content|did not match/i.test(msg));
    expect(hydrationErrors).toEqual([]);
    expect(recoverable).toEqual([]);
    expect(el.textContent).toContain("Login");
  });

  it("mientras loading no muestra ni Login ni Menú, aunque el user ya esté resuelto", () => {
    authPhase.phase = "server";
    const html = renderToString(withProviders(<Navbar />));
    expect(html).not.toContain("Login");
    expect(html).not.toContain("Menú");
  });
});
