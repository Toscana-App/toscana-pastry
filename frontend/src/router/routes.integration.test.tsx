import { act, render, waitFor } from "@testing-library/react";
import { RouterProvider, createMemoryHistory } from "@tanstack/react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createAppRouter } from "@/router";

const auth = vi.hoisted(() => ({
  value: {
    user: null as null | { id: string; email: string; role: string },
    isAuthenticated: false,
    loading: false,
    logout: () => {},
    refresh: async () => null,
  },
}));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => auth.value,
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
}));

async function open(url: string) {
  const router = createAppRouter(createMemoryHistory({ initialEntries: [url] }));
  await act(async () => {
    render(<RouterProvider router={router as never} />);
  });
  await waitFor(() => expect(router.state.status).toBe("idle"));
  return router;
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
  vi.stubGlobal("scrollTo", vi.fn());
});
afterEach(() => vi.unstubAllGlobals());

describe("nested routes", () => {
  // A parent page without <Outlet> silently swallows its children: the URL
  // matches the child, but the parent page is what the user sees.
  const routesById = createAppRouter().routesById as unknown as Record<
    string,
    { id: string; children?: unknown; options: { component?: unknown } }
  >;
  const parents = Object.values(routesById).filter(
    (route) => route.children && route.id !== "__root__",
  );

  it.each(parents.map((route) => route.id))("%s renders its child route", async (id) => {
    const child = Object.values(routesById).find(
      (route) => route.id !== id && route.id.startsWith(`${id}/`) && route.options.component,
    );
    expect(child).toBeDefined();
    const original = child!.options.component;
    child!.options.component = () => <p>child-route-rendered</p>;
    try {
      auth.value = {
        ...auth.value,
        user: { id: "1", email: "a@b.c", role: id === "/_portal" ? "customer" : "admin" },
        isAuthenticated: true,
      };
      const url = (child as unknown as { fullPath: string }).fullPath.replace(/\$\w+/g, "1");
      await open(url);
      await waitFor(() => expect(document.body.textContent).toContain("child-route-rendered"));
    } finally {
      child!.options.component = original;
    }
  });
});

describe("session guards", () => {
  beforeEach(() => {
    auth.value = { ...auth.value, user: null, isAuthenticated: false };
  });

  it.each(["/onboarding/choice", "/onboarding/personal", "/onboarding/business", "/onboarding/business/status", "/products", "/carrito", "/checkout", "/my-orders", "/profile"])(
    "%s sends a visitor to login and remembers the page",
    async (url) => {
      const router = await open(url);
      await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
      expect(router.state.location.search).toMatchObject({ from: url });
    },
  );
});

describe("search params", () => {
  it("keeps a numeric query as text", async () => {
    const router = await open("/?q=123");
    expect(router.state.location.search).toMatchObject({ q: "123" });
  });

  it("follows a link that carries a query string", async () => {
    const router = await open("/contact");
    const { Link } = await import("@/router/navigation");
    const { RouterContextProvider } = await import("@tanstack/react-router");
    const { getByText } = render(
      <RouterContextProvider router={router as never}>
        <Link href="/login?from=%2Fcarrito">ir</Link>
      </RouterContextProvider>,
    );
    expect(getByText("ir").getAttribute("href")).toBe("/login?from=%2Fcarrito");
    await act(async () => getByText("ir").click());
    await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
    expect(router.state.location.search).toMatchObject({ from: "/carrito" });
  });
});

describe("internal links", () => {
  it("detects a path outside the route tree", () => {
    const [, , foundRoute] = createAppRouter().getMatchedRoutes("/no-existe");
    expect(foundRoute).toBeUndefined();
  });

  // The served HTML of a SPA has no anchors, so links are checked on the
  // rendered page against the route tree.
  it.each(["/", "/contact", "/login", "/registro"])("%s only links to existing routes", async (url) => {
    auth.value = { ...auth.value, user: null, isAuthenticated: false };
    const router = await open(url);
    await waitFor(() => expect(document.querySelectorAll("a[href^='/']").length).toBeGreaterThan(0));
    const targets = [...document.querySelectorAll("a[href^='/']")].map((a) => a.getAttribute("href")!);
    const broken = targets.filter((href) => {
      const { pathname } = new URL(href, "http://localhost");
      const [, , foundRoute] = router.getMatchedRoutes(pathname);
      return !foundRoute;
    });
    expect(broken).toEqual([]);
  });
});
