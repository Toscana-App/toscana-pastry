import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { tanstackRouter } from "@tanstack/router-plugin/vite";
import { fileURLToPath } from "node:url";
import { buildRobots, buildSitemap } from "./src/lib/seoFiles";

/** Emits robots.txt and sitemap.xml, which need the public origin at build time. */
function seoFiles(siteUrl: string | undefined): Plugin {
  return {
    name: "toscana-seo-files",
    apply: "build",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "robots.txt", source: buildRobots(siteUrl) });
      if (siteUrl) {
        this.emitFile({ type: "asset", fileName: "sitemap.xml", source: buildSitemap(siteUrl) });
      }
    },
  };
}

export default defineConfig(({ mode }) => ({
  plugins: [
    // File-based routing: generates src/routeTree.gen.ts and code-splits
    // every route (layout + page) into its own chunk.
    tanstackRouter({ target: "react", autoCodeSplitting: true }),
    react(),
    tailwindcss(),
    seoFiles(loadEnv(mode, process.cwd(), "VITE_").VITE_SITE_URL?.replace(/\/+$/, "")),
  ],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    // The backend's default CORS_ORIGINS and PUBLIC_APP_URL point here.
    port: 3000,
    strictPort: true,
  },
}));
