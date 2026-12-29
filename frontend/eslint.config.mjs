import eslint from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import outtrue from "outtrue";

// Generic outtrue rules from the Fluid Functionalism guardrails list
// (fluidfunctionalism.com/r/guardrails.json). layout-only-classname and
// no-reach-in-selectors need a primitives folder (src/components/ui), which
// this Chakra project does not have, so they stay off instead of being
// enabled with no evidence they catch anything here.
const outtrueRules = [
  "no-theme-overrides",
  "known-tokens",
  "text-contrast",
  "visible-focus",
  "reveal-on-focus",
  "no-hidden-focusable",
  "min-hit-area",
  "icon-button-label",
  "aria-label-needs-role",
  "label-in-name",
  "no-redundant-aria-label",
  "descriptive-link-text",
  "dialog-needs-name",
  "image-needs-name",
  "no-dangling-label",
  "no-double-disabled",
  "stable-live-region",
  "no-hidden-live-region",
  "muted-autoplay",
  "pausable-video",
  "reduced-motion-scroll",
  "link-for-navigation",
  "no-link-in-button-part",
  "no-disabled-submit",
  "input-autocomplete",
  "no-number-input-for-codes",
  "no-paste-block",
  "no-squashed-icons",
  "minmax-fr-tracks",
  "overlay-fits-viewport",
  "contain-overlay-scroll",
  "concentric-border-radius",
  "no-dead-variants",
  "no-sticky-hover",
  "sized-next-image",
  "valid-transition-list",
  "transition-covers-change",
  "no-transition-all",
  "inert-when-invisible",
  "no-press-when-disabled",
  "unique-layout-id",
  "origin-from-trigger",
  "reduced-motion-guard",
  "touch-action-on-drag",
  "lazy-motion-features",
  "no-measure-on-animated",
  "no-theme-switch-transition",
];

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
    plugins: { "react-hooks": reactHooks, outtrue },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-hooks/set-state-in-effect": "error",
      ...Object.fromEntries(outtrueRules.map((id) => [`outtrue/${id}`, "error"])),
      // Internal navigation through a plain <a> (or window.location) is a
      // full page reload: use Link from @/router/navigation instead.
      // External (//, https://, mailto:), anchor (#) and computed hrefs are
      // not internal literals, so they pass.
      "no-restricted-syntax": [
        "error",
        {
          selector:
            'JSXOpeningElement[name.name="a"] > JSXAttribute[name.name="href"] > Literal[value=/^\\/(?!\\/)/]',
          message:
            "Internal navigation via <a href> reloads the page: use Link from @/router/navigation.",
        },
        {
          selector:
            'JSXOpeningElement[name.name="a"] > JSXAttribute[name.name="href"] > JSXExpressionContainer > TemplateLiteral > TemplateElement[value.raw=/^\\/(?!\\/)/]',
          message:
            "Internal navigation via <a href> reloads the page: use Link from @/router/navigation.",
        },
        {
          selector:
            'MemberExpression[object.name="window"][property.name="location"]',
          message:
            "window.location reloads the page: use Link / useRouter from @/router/navigation.",
        },
        {
          selector:
            'MemberExpression[object.name="window"][computed=true] > Literal[value="location"]',
          message:
            "window.location reloads the page: use Link / useRouter from @/router/navigation.",
        },
        // title on a Button is help text for a disabled/conditional action,
        // not a tooltip: surface it visibly with aria-describedby or a label.
        {
          selector:
            'JSXOpeningElement[name.name="Button"] > JSXAttribute[name.name="title"]',
          message:
            "Do not use title as help text on a Button: use visible help with aria-describedby or an accessible label.",
        },
      ],
      "no-empty": ["error", { allowEmptyCatch: true }],
      // portalRoutes intentionally detects control characters in input.
      "no-control-regex": "off",
      "@typescript-eslint/no-unused-vars": [
        "error",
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
