import { ChakraProvider, LocaleProvider } from "@chakra-ui/react";
import { act } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { system } from "@/components/ui/theme";
import { Navbar } from "./Navbar";

const authPhase = vi.hoisted(() => ({ phase: "server" as string }));
const usePathname = vi.hoisted(() => vi.fn(() => "/admin"));

vi.mock("next/navigation", () => ({ usePathname: () => usePathname() }));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => {
    if (authPhase.phase === "server") {
      return { user: null, isAuthenticated: false, loading: true, logout: vi.fn(), refresh: vi.fn() };
    }
    if (authPhase.phase === "client-first") {
      // /auth/me ya resolvió (user admin) pero loading aún true en el primer render cliente.
      return {
        user: { email: "ana@toscana.com", role: "admin" },
        isAuthenticated: true,
        loading: true,
        logout: vi.fn(),
        refresh: vi.fn(),
      };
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

  it("hidrata sin mismatch cuando /auth/me resolvió antes de la hidratación", async () => {
    const serverHtml = renderToString(withProviders(<Navbar />));
    expect(serverHtml).not.toContain("Menú");

    const el = document.createElement("div");
    el.innerHTML = serverHtml;
    document.body.appendChild(el);
    container = el;

    authPhase.phase = "client-first";
    await act(async () => {
      root = hydrateRoot(el, withProviders(<Navbar />));
    });

    const hydrationErrors = errorSpy.mock.calls
      .map((args) => args.map(String).join(" "))
      .filter((msg) => /hydrat|#418|Text content|did not match/i.test(msg));
    expect(hydrationErrors).toEqual([]);

    authPhase.phase = "resolved";
    const activeRoot = root;
    expect(activeRoot).not.toBeNull();
    await act(async () => {
      activeRoot?.render(withProviders(<Navbar />));
    });
    expect(el.textContent).toContain("Menú");
  });

  it("mientras loading no muestra ni Login ni Menú, aunque el user ya esté resuelto", () => {
    authPhase.phase = "client-first";
    const html = renderToString(withProviders(<Navbar />));
    expect(html).not.toContain("Login");
    expect(html).not.toContain("Menú");
  });
});
