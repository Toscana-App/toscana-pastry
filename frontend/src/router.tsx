import { createRouter } from "@tanstack/react-router";
import { routeTree } from "./routeTree.gen";

export const router = createRouter({
  routeTree,
  // Intent preloading: routes (and their loaders) warm up on hover/focus.
  defaultPreload: "intent",
  // Keep the last rendered screen while a loader runs instead of flashing.
  defaultPendingMs: 200,
  scrollRestoration: true,
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
