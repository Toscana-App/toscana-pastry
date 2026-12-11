---
paths:
  - "frontend/src/**/*.tsx"
  - "frontend/src/components/ui/theme.ts"
---

# Chakra UI rules

Sources: [Top 5 Chakra UI patterns for responsive design](https://daily.dev/blog/top-5-chakra-ui-patterns-for-responsive-design/) and [chakra-ui/chakra-ui#7768](https://github.com/chakra-ui/chakra-ui/issues/7768), adapted to Chakra UI v3 and `DESIGN.md`. The article's examples are Chakra v2 code; translate them with the table below. For component APIs use the `chakra-ui` MCP server (`.mcp.json`) and the `chakra-ui-builder`, `chakra-ui-refactor` and `chakra-ui-migrate` skills. `DESIGN.md` wins on visual decisions.

## Chakra v3 only

| Don't (v2, as in the article) | Do instead (v3) |
|---|---|
| `extendTheme({...})` | `defineConfig` + `createSystem` in `frontend/src/components/ui/theme.ts` |
| `spacing={4}` on `Stack` / `SimpleGrid` | `gap={4}` |
| `isOpen`, `isDisabled`, `isInvalid` | `open`, `disabled`, `invalid` |
| `colorScheme="red"` | `colorPalette="red"` |
| `Drawer isOpen onClose` | `Drawer.Root open onOpenChange` and its parts (`Drawer.Content`, `Drawer.Body`) |

## Theme and tokens

| Don't | Do instead | Why |
|---|---|---|
| Create a second theme file, a `theme/` folder or another `createSystem` | Edit `frontend/src/components/ui/theme.ts`; the provider is `frontend/src/providers/ChakraProvider.tsx` | One known entry point. Issue #7768 shows a theme silently not applying after being moved to a folder layout the tooling did not pick up |
| Hex, `rgb()` or named CSS colors in components | Semantic tokens: `bg`, `bg.panel`, `bg.muted`, `fg`, `fg.muted`, `border`, `brand.solid`, `brand.fg`, `green.solid`… | Light and dark modes come from the tokens. Third-party brand marks (Google and WhatsApp logos) are the only exception |
| A one-off color for a new state | Add a semantic token in `theme.ts` and document it in `DESIGN.md` | Keeps the palette reviewable |
| Redefine breakpoints | Use Chakra's default breakpoints (`sm`, `md`, `lg`, `xl`, `2xl`) | The article mixes `48em` and `768px` for `md`; custom values make that drift easy |
| Raw media-query strings in components (`"(min-width: 768px)"`) | Responsive style props with breakpoint keys | One source for breakpoint values |

## Responsive layout

The portal (`negocio`, `cliente`) is used mostly on phones from a WhatsApp link; admin is a desktop tool (`PRODUCT.md`). Write portal screens mobile first.

| Don't | Do instead | Why |
|---|---|---|
| Design for desktop and patch small screens | `base` is the phone value; add `md`/`lg` overrides: `direction={{ base: "column", md: "row" }}` | Mobile first matches the portal's users |
| Array syntax `fontSize={["sm", "md", "lg"]}` | Object syntax `fontSize={{ base: "sm", md: "md" }}` | Names the breakpoint; it is what the codebase uses |
| `Flex` for card grids or `Grid` for a single row | `Stack`/`Flex` for one direction; `SimpleGrid columns={{ base: 1, md: 2, lg: 3 }} gap={4}` or `Grid templateColumns` for two dimensions | Each primitive does one job |
| Fixed widths in px for page content (`w="800px"`) | `Container maxW="container.xl"` (`DESIGN.md`) and relative widths (`w={{ base: "full", md: "auto" }}`) | No horizontal scroll on phones |
| Pixel values for spacing (`p="13px"`) | The 4px scale tokens (`p={4}`, `gap={4}`); vertical rhythm `gap={4}` (`DESIGN.md`) | Consistent spacing |

## Showing and hiding

| Don't | Do instead | Why |
|---|---|---|
| `useMediaQuery` or `useBreakpointValue` to show or hide an element | `hideBelow="md"` / `hideFrom="md"` or `display={{ base: "none", md: "flex" }}` | CSS decides before hydration; JS hooks render a default first and then jump |
| Render both a mobile and a desktop copy of a large tree | One tree with responsive props; when the trees really differ (a `Drawer` menu on phones, a sidebar on desktop), hide the parts with CSS as above | Less markup, one place to change |

Use the JS hooks only when behavior, not layout, depends on the viewport.

## Typography and touch

| Don't | Do instead | Why |
|---|---|---|
| Font sizes in px (`fontSize="13px"`) | Font size tokens (`sm`, `md`, `lg`); body text is `md` (16px, `DESIGN.md`) | Readable on phones; respects the scale |
| Portal buttons, links or inputs shorter than 44px | Keep interactive targets at least 44px tall in the portal (`DESIGN.md`) | Thumb-sized targets |
| Tabs built from buttons | Real links with `aria-current="page"` (`DESIGN.md`) | Navigation and accessibility |

## Not adopted from the sources

| Source advice | Repository choice | Reason |
|---|---|---|
| `extendTheme` with custom `breakpoints`, `fonts`, `fontSizes` | `defineConfig` tokens in `theme.ts`, default breakpoints | Chakra v3; the fonts are already set as tokens |
| `useMediaQuery` to swap `MobileMenu` / `DesktopNavbar` | CSS responsive props | Avoids a layout jump on first render |
| Gatsby plugin theme path (issue #7768) | Not applicable | The app uses Next.js; only the single-entry-point lesson applies |
