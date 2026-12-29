import eslint from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";

export default tseslint.config(
  {
    ignores: ["dist/**", "node_modules/**", "src/routeTree.gen.ts"],
  },
  eslint.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      globals: { ...globals.browser, ...globals.node, ...globals.es2022 },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // Mount-time hydration flags (color-mode) are intentional.
      "react-hooks/set-state-in-effect": "off",
      "no-empty": ["error", { allowEmptyCatch: true }],
      // portalRoutes intentionally detects control characters in input.
      "no-control-regex": "off",
      "@typescript-eslint/no-unused-vars": [
        "warn",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
    },
  },
  {
    // NBSP is part of the expected Spanish copy in these files.
    files: [
      "src/components/portal/hero_section.test.tsx",
      "src/components/portal/ProductStoreDetail.tsx",
    ],
    rules: { "no-irregular-whitespace": "off" },
  },
  {
    files: ["e2e/**/*.mjs"],
    languageOptions: { globals: { taskSpace: "readonly" } },
  },
  {
    files: ["**/*.{js,mjs}"],
    languageOptions: {
      globals: { ...globals.browser, ...globals.node, ...globals.worker, ...globals.es2022 },
    },
  },
);
