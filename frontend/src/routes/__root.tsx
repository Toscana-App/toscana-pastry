import { HeadContent, Outlet, createRootRoute } from "@tanstack/react-router";
import { Suspense } from "react";
import { Link } from "@chakra-ui/react";
import { Provider } from "@/providers/ChakraProvider";
import { AuthProvider } from "@/contexts/AuthContext";
import { Navbar } from "@/components/layout/Navbar";
import { IconSprite } from "@/components/icons/sprite";
import { AppGooeyToaster } from "@/components/ui/GoeyToasterClient";
import { ServiceWorkerRegistrar } from "@/components/layout/service_worker_registrar";
import { RouteErrorFallback } from "@/router/routeFallbacks";
import "@/styles/globals.css";
import "goey-toast/styles.css";

export const Route = createRootRoute({
  // Static tags live in index.html; routes only override what changes.
  head: () => ({ meta: [{ title: "Pastelería Toscana" }] }),
  component: RootComponent,
  errorComponent: RouteErrorFallback,
  notFoundComponent: NotFoundComponent,
});

function NotFoundComponent() {
  return (
    <p>La página que buscás no existe.</p>
  );
}

function RootComponent() {
  return (
    <Provider>
      <HeadContent />
      <AuthProvider>
        <ServiceWorkerRegistrar />
        <IconSprite />
        <Link
          href="#main-content"
          position="absolute"
          left={4}
          top={4}
          zIndex="skipLink"
          px={4}
          py={2}
          rounded="md"
          bg="bg.panel"
          color="fg"
          fontWeight="semibold"
          transform="translateY(-200%)"
          _focusVisible={{ transform: "translateY(0)" }}
        >
          Saltar al contenido
        </Link>
        <Suspense fallback={null}>
          <Navbar />
        </Suspense>
        <main id="main-content">
          <Outlet />
        </main>
        <AppGooeyToaster />
      </AuthProvider>
    </Provider>
  );
}
