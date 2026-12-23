# Elyx — diseño reconstruido desde el frontend

Proyecto editable (no capturas): pantallas como layers con stacks,
tokens y componentes, con `meta.code` hacia el código fuente.

## Estructura

- `tokens/colors.elyx` — espejo light de `theme.ts` (semanticTokens).
  `colors-dark.elyx` es su variante `@context(appearance=dark)`.
- `tokens/lengths.elyx` — escala 4px de Chakra, radios y containers.
- `components/` — librería Chakra UI v3, una familia por archivo, cada
  componente con `meta: {chakra, props}` (verificado con el MCP chakra-ui):
  `buttons` (brand solid/outline/ghost/danger, loading), `badges`
  (subtle brand/red/green, tag outline xs), `forms` (Input, Field.Root,
  InputGroup de búsqueda, EnumSelect, Switch, Alert error/warning),
  `tables` (Table.Root sm outline striped stickyHeader, priceCell),
  `navigation` (Navbar, Tabs line activo/inactivo, Steps), `feedback`
  (EmptyState, Spinner xl, Skeleton, Status, toast goey-toast) y
  `cards` (Card outline, OrderCard). Flat Ledger: sin sombras.
- `screens/` — una pantalla por archivo, con `meta: {route, code}`.

## Pantallas (8)

| Archivo | Ruta | Fuente |
|---|---|---|
| `login.elyx` | `/login` | `app/login/page.tsx`, `LoginForm.tsx` |
| `hero.elyx` | `/` (hero) | `hero_section.tsx`, `PortalSearch.tsx` |
| `catalog.elyx` | `/#catalogo` | `ProductsCatalog.tsx` |
| `cart.elyx` | `/carrito` | `CartPage.tsx` — conexión → checkout |
| `checkout.elyx` | `/checkout` | `CheckoutFlow.tsx` (paso 1) |
| `my-orders.elyx` | `/my-orders` | `MyOrdersPage.tsx` |
| `admin.elyx` | `/admin` | `app/admin/page.tsx` (bloque Usuarios) |
| `admin-products.elyx` | `/productos` | `ProductsPage.tsx` |

Flujo de pedido: hero → catálogo (Agregar) → carrito (Ir a pagar,
conexión declarada) → checkout (5 pasos) → mis pedidos.

## Decisiones y límites

- Copy, placeholders, estados y estructura salen del código; los
  precios/nombres de ejemplo están marcados como datos de muestra.
- Fuente en renders: `DejaVu Sans` (SN Pro no está instalada en el
  LXC; en producción es `--font-sn-pro`). Los pesos son Book/Bold.
- El logo se representa como bloque de marca: `BrandLogo` es una imagen
  webp y el proyecto no puede importar fuera de `odd/elyx/design/`.
- Checkout solo muestra el paso 1 (Contacto); los pasos 2–5 y los
  estados alternativos (carrito vacío, sin stock, error de Google en
  login) son variantes pendientes.
- El relevamiento fotográfico queda intacto en `odd/elyx/ui-audit/`.

## Verificación

`elyx diagnostics odd/elyx/design` → 0 errores, 0 warnings.
Renders de las 8 pantallas + hero en dark (MD5 distinto, tokens dark
resuelven vía `elyx tokens`).
