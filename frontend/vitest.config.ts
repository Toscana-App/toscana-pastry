import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import { TEST_TIME_ZONE } from "./src/test-clock";

// Same zone on every machine; the workers inherit it (src/test-clock.ts).
process.env.TZ = TEST_TIME_ZONE;

export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
