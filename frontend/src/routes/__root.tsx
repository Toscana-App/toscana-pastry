import { Outlet, createRootRoute } from "@tanstack/react-router";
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
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      { name: "viewport", content: "width=device-width, initial-scale=1" },
      { title: "Pastelería Toscana" },
      {
        name: "description",
        content:
          "Pastelería Toscana — calculá costos, gestioná pedidos y enviá tus listas de precios.",
      },
    ],
    links: [
      { rel: "manifest", href: "/manifest.json" },
      { rel: "preconnect", href: "https://fonts.googleapis.com" },
      { rel: "preconnect", href: "https://fonts.gstatic.com", crossOrigin: "anonymous" },
      {
        rel: "stylesheet",
        href: "https://fonts.googleapis.com/css2?family=SN+Pro:ital,wght@0,400;0,500;0,600;0,700;1,400&display=swap",
      },
    ],
  }),
  component: RootComponent,
  errorComponent: RouteErrorFallback,
  notFoundComponent: NotFoundComponent,
});

function NotFoundComponent() {
  return (
    <main id="main-content">
      <p>La página que buscás no existe.</p>
    </main>
  );
}

function RootComponent() {
  return (
    <Provider>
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
