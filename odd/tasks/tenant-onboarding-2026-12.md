# Tenant onboarding: kit de UI (Chakra v3) + wizard de negocio

## Objetivo

Portear la **UI, la experiencia de usuario y los componentes** del onboarding
de Braja Finanzas (recon 2026-12-05, `L2`) como kit de componentes en
**Chakra UI v3** con tokens de `DESIGN.md`, y aplicarlos al onboarding del
negocio en `/onboarding/tenant`.

**No se porta el contenido de negocio de Braja** (brokers, fuentes de
adquisición, importación): el dominio es distinto (pastelería). Se porta la
capa de UI/UX: estructura del wizard, componentes, estados, motion y
accesibilidad.

Moneda: **no hay paso de moneda**. Siempre ARS (pastelería argentina); el
campo queda en el contrato de API con default ARS y sin UI.

Branch: `feat/tenant-onboarding` (desde `origin/main`, árbol limpio).
Delivery: ask-on-risk. Runners: `pytest` (backend), `vitest` + `tsc` + `eslint`
(frontend).

Cubre la tarea pendiente de `spec-gap-closure-2026-11` T8 (pieza "onboarding
de tenant RF-P1-05") y las tareas de `p01_auth`:
`API: POST /tenant (onboarding) + PUT /tenant` y `Web: wizard de onboarding de
tenant (validación inline)`. Magic link y token de compra quedan fuera
(S8).

## Fuente de verdad

- Spec: `docs/specs/p01_auth.md` — RF-P1-05 (nombre requerido; moneda siempre
  ARS, sin UI), RNF-P1-04 (AA, labels visibles), RNF-P1-05 (mobile-first
  375px, targets ≥ 44px), UC-03; `docs/specs/api_endpoints.md` —
  `POST /api/v1/tenant` `{name*, currency(=ARS), city?}` → 201, 409 si ya
  existe.
- Diseño: `DESIGN.md` (tokens, flat ledger, un acento coral, sin sombras de
  elevación, sin gradientes, portal ≥ 44px).
- UX: `impeccable` command `onboard` (una pregunta por paso, skip visible y
  fácil de encontrar, time-to-value, empty states como oportunidad).
- UI de referencia: recon de Braja en
  `odd/evidence/braja-onboarding-recon.md` + `braja-onboarding-step1.png`.
- Estado actual: no existe entidad de tenant en `backend/src/data/models.py`;
  login por email auto-crea la cuenta (`AuthenticateUser`); `LoginForm`
  resuelve el post-login con `postLoginTarget(role)`.

## Kit de componentes (`src/modules/onboarding/`)

Mapeo de cada elemento de UI de Braja a Chakra v3 + tokens Toscana. Todos los
componentes reciben props controlados y son reutilizables: el flujo actual usa
un subconjunto, el resto queda como primitiva del sistema de onboarding.

| Componente | Braja (referencia) | Implementación Chakra v3 + tokens |
|---|---|---|
| `OnboardingShell` | Layout raíz `min-h-dvh bg-canvas` | `Box` `minH="100dvh"` `bg="bg"` flex column: header + main centrado (`maxW` 440px) + footer. Flat: sin glow, sin gradientes, sin shadow. |
| `OnboardingHeader` | Logo 40px + progreso + "Paso N de M" | `Flex` justify-between: `BrandLogo` (horizontal, 36px) + `HStack`: `OnboardingProgress` + `Text` label `fg.muted` "Paso {n} de {total}". |
| `OnboardingProgress` | N segmentos 24×6px, brand si ≤ actual, hairline si no | N `Box` `w="24px" h="6px" borderRadius="full"`: ≤ actual → `bg="brand.solid"`, resto → `bg="bg.emphasized"`. `aria-hidden` (el estado lo dice el texto). |
| `StepHeader` | Eyebrow "Paso N · kicker" (small-caps brand) + H1 pregunta + subtitle | `Text` eyebrow: label 0.875rem, bold, uppercase, `letterSpacing="0.12em"`, `color="brand.fg"`; `Heading` as="h1": `fonts.heading` (SN Pro), 28px, weight 700, leading tight; subtitle `Text` `fg.muted`. El subtitle explica **por qué** se pide el dato. |
| `StepTransition` | fade-slide-up 220ms ease-out por paso | Al cambiar de paso: fade + `translateY(4px)→0`, 150–200ms ease-out sobre la key del step; `prefers-reduced-motion` → sin animación. Solo `opacity`/`transform`. |
| `OptionCard` | Card seleccionable (single y multi): border hairline, hover levanta 2px, seleccionada = borde brand + wash + check-circle | `Box as="button"` `minH="44px"` `borderRadius="lg"` (8px) `borderWidth="1px"`: idle `border="border"` `bg="bg.panel"`; hover `border="border.emphasized"` + translateY(-2px) (solo sin reduced-motion); seleccionada `border="brand.solid"` `bg="brand.subtle"` (coral-wash) + check-circle absolute arriba-izq (`Box` circular 20px `bg="brand.solid"` + `CheckIcon` white size 12). Estado activo nunca solo color (border + wash + check). Sin cambio de border-width (cero layout shift). |
| `OptionGrid` | Grid de cards con stagger 35–60ms | `VStack`/`SimpleGrid` de `OptionCard`; stagger de entrada 40ms por card (solo sin reduced-motion); 1 columna en 375px. Semántica: `role="radiogroup"`/`group` + `role="radio"`/`role="checkbox"` por card, `aria-checked`, foco navegable con flechas (radiogroup), espacio/enter selecciona. |
| `FieldStep` | Campos con validación inline + CTA deshabilitado | `Field.Root` (label visible, RNF-P1-04) + `Input` h-44px `borderRadius="sm"`; error inline `Text fg.error` con `aria-describedby`; error al blur/submit; CTA deshabilitado hasta válido. |
| `OnboardingFooter` | Rule superior + ghost "Seguir explorando por mi cuenta" | `Box` `borderTop="1px" borderColor="border"`: `Button variant="ghost"` `color="fg.muted"` (texto configurable, p. ej. "Configurar más tarde") + `ArrowRightIcon` 15px (translate-x 2px en hover). Navega sin crear tenant. |
| `useStepper` (hook) | Estado del wizard: índice, validación por paso, next/back | `useStepper(steps)`: `{ index, isFirst, isLast, next, back, canProceed }`; `canProceed` valida el paso actual; sin persistencia en `localStorage` (RNF-P1-03): el "ya hecho" lo decide el servidor. |
| Toasts | "No pudimos guardar… Probá de nuevo." | `gooeyToast.success("¡Todo listo!", { description: "Tu negocio quedó configurado." })`; `gooeyToast.error("No pudimos guardar tu negocio. Probá de nuevo.")`. |

Reglas transversales del kit: tokens semánticos únicamente (cero hex inline,
cero `fontFamily` inline); un solo acento (coral `brand`); targets ≥ 44px;
focus ring `brand.focusRing` visible; `prefers-reduced-motion` en todo el
motion; 375px sin scroll horizontal.

## Flujo: wizard de negocio (2 pasos)

Dominio pastelería; datos mínimos de la spec (nombre, ciudad). Sin paso de
moneda (ARS fijo).

**Layout común**: `OnboardingShell` → header (logo + "Paso N de 2" + 2
segmentos) → columna 440px → bloque del paso → CTA → "Atrás" (ghost, pasos 2+)
→ footer skip.

1. **Paso 1 · Tu negocio** — H1 "¿Cómo se llama tu negocio?" — sub "Lo usamos
   para personalizar tus presupuestos y tus pedidos. Podés cambiarlo cuando
   quieras." — `FieldStep`: label "Nombre del negocio", placeholder
   "Ej: Repostería La Flor"; requerido, 1–120 chars; error inline "Ingresá el
   nombre de tu negocio." CTA "Continuar".
2. **Paso 2 · Ciudad** — H1 "¿En qué ciudad está tu local?" — sub "La
   mostramos en los pedidos para dejar clara la entrega. Es opcional." —
   `FieldStep` label "Ciudad" (opcional, ≤120) + ghost "Saltar este paso"
   (guarda `city=null` y completa). CTA final "Listo, empezar".

Completar: `POST /api/v1/tenant {name, city}` (`currency` no se envía;
default ARS en el contrato) → toast → `router.replace("/")`.

**Navegación y estados**

- Mount: `GET /api/v1/tenant` → 401 → `/login`; 200 → `/` (ya configurado);
  404 → wizard.
- POST 201 → toast → `replace("/")`; POST 409 (carrera) → `replace("/")`.
- Post-login (`LoginForm`): tras login exitoso, `GET /tenant`; 404 →
  `replace("/onboarding/tenant")` (reemplaza `postLoginTarget(role)`); 200 →
  destino actual por rol.
- Skip "Configurar más tarde" (todos los pasos): `replace("/")` sin crear
  tenant; el re-enganche lo da el empty state (S6).
- Sin `localStorage` (Braja usa `localStorage "braja-onboarding-seen"`; no se
  traslada).

## Specs

- **S1 — Kit de UI**: componentes del bloque "Kit de componentes" en
  `src/modules/onboarding/` (convenio de módulos del repo; Chakra v3, tokens
  de `DESIGN.md`). El flujo actual
  usa `OnboardingShell`, `OnboardingHeader`, `OnboardingProgress`,
  `StepHeader`, `StepTransition`, `FieldStep`, `OnboardingFooter`, `useStepper`;
  `OptionCard`/`OptionGrid` entran al kit como primitiva reutilizable (con
  tests propios), aunque el flujo de 2 pasos no las necesita todavía.
- **S2 — Flujo**: wizard de 2 pasos (nombre, ciudad) con los textos del bloque
  "Flujo"; nombre requerido 1–120; ciudad opcional con "Saltar este paso";
  validación inline; ARS fijo sin UI.
- **S3 — Data + dominio**: tabla `tenants` (id, user_id unique FK → users,
  name, currency default 'ARS', city nullable, created_at, updated_at) +
  entidad `Tenant` y use cases `CreateTenant`/`UpdateTenant`/
  `GetTenantByUser`. Reglas en dominio (no en repos/SQL): name 1–120
  requerido; currency ∈ {ARS, USD, EUR, UYU} default ARS (solo API, sin UI);
  city opcional ≤120.
- **S4 — API**: `GET /api/v1/tenant` → 200 `{tenant}` | 404 | 401.
  `POST /api/v1/tenant` `{name*, currency?, city?}` → 201 | 409 | 422 | 401
  (currency default ARS). `PUT /api/v1/tenant` (parcial) → 200 | 404 | 422 |
  401.
- **S5 — Navegación**: mount-guard (401→/login, 200→/, 404→wizard); POST
  201→toast→`/`; 409→`/`; post-login sin tenant → `/onboarding/tenant`.
- **S6 — Re-entrada**: home del admin sin tenant muestra empty state
  "Configurar mi negocio" con CTA → `/onboarding/tenant` (impeccable: el
  empty state es la oportunidad). El skip no fuerza el wizard en cada login.
- **S7 — Accesibilidad y motion**: AA (labels visibles, focus visible,
  `aria-live` en validación, roles radio/checkbox correctos en OptionCard);
  `prefers-reduced-motion` desactiva transiciones y stagger; 375px sin
  overflow; targets ≥ 44px.
- **S8 — Fuera de scope**: portar el contenido de negocio de Braja (no se
  porta), paso de moneda, magic link, token de compra (T8), Google, settings
  de 12 campos (`/tenant/settings`, sin cambios), analytics.

## Casos de prueba (autoritativos)

| ID | GIVEN | WHEN | THEN |
|----|-------|------|------|
| D1 | Usuario sin tenant | GET `/api/v1/tenant` | 404 |
| D2 | Usuario sin tenant | POST `{name:"Repostería La Flor"}` | 201; `currency="ARS"` (default), `city=null` |
| D3 | Usuario con tenant | POST `{name:"Otro"}` | 409 |
| D4 | Usuario sin tenant | POST `{name:""}` | 422 (name requerido) |
| D5 | Usuario sin tenant | POST `{name:"X", city:"…"}` (city de 121 chars) | 422 |
| D6 | Usuario con tenant | PUT `{city:"Río Tercero"}` | 200; `city` persistido, `name` intacto |
| D7 | Sin sesión | GET/POST/PUT `/api/v1/tenant` | 401 |
| D8 | Login exitoso (cuenta nueva, sin tenant) | post-login | redirect a `/onboarding/tenant` |
| D9 | Wizard paso 1 | CTA con name vacío | CTA deshabilitado + error inline; con name válido → paso 2 |
| D10 | Wizard paso 2 | "Saltar este paso" | completa con `city=null` |
| D11 | Wizard cualquier paso | "Configurar más tarde" | `replace("/")`; sin tenant creado; home muestra empty state (S6) |
| D12 | OptionCard (kit) | radiogroup con 2 options | `role="radio"` + `aria-checked`; clic cambia selección; la seleccionada expone border brand + check (test-id) |
| D13 | Wizard (375px) | render pasos 1 y 2 | sin scroll horizontal; CTA y footer ≥ 44px de alto |

## Tasks

- **T1** — ODD (este archivo)
- **T2** — S3: data (`tenants` + migración), dominio (`Tenant`, reglas, use
  cases, repo) + tests de dominio
- **T3** — S4: API GET/POST/PUT `/api/v1/tenant` + schemas + tests (D1–D7)
- **T4** — S1+S7: kit `src/modules/onboarding/` (Shell, Header, Progress,
  StepHeader, StepTransition, OptionCard, OptionGrid, FieldStep, Footer,
  useStepper) + tests de kit (D12 + estados de progreso + gate del stepper)
- **T5** — S2+S5: página `/onboarding/tenant` (2 pasos) sobre el kit +
  cliente de API en `lib/` + vitest (D8–D11, D13)
- **T6** — S5+S6: redirect post-login en `LoginForm` + empty state en home
  admin + tests
- **T7** — Verificación: pytest backend verde; vitest + tsc + eslint verde;
  manual a 375px (evidencia: captura) en light y dark

## Reglas

- Cero lógica de negocio en repos/SQL: la validación vive en dominio.
- Cero comentarios en código nuevo; la spec es el contrato.
- Tokens de `DESIGN.md` únicamente (sin hex inline, sin `fontFamily` inline);
  sin sombras de elevación, sin gradientes, sin segundo acento; copy es-AR
  con voseo.
- Motion solo con `transform`/`opacity` y con fallback `prefers-reduced-motion`.
- Commit por tarea; ruff/mypy limpios en archivos tocados.
- Baselines antes de reportar: pytest backend, vitest + tsc + eslint
  frontend, `next build` si toca rutas.

## Log

- **L1** (2026-12-05, user): "ingeniería inversa al onboarding de
  brajafinanzas.com/onboarding con la skill disponible; obtener diseño, UX y
  steps y adaptar al onboarding de toscana-pastry; para el diseño usar
  DESIGN.md e impeccable; crear archivo de tasks atómicas ODD para un único
  PR".
- **L2** (recon): bundle `index-gst7eQo2.js` (1.2MB) extraído estáticamente
  (componente `PC()`, arrays de opciones, tokens de `app.css`) + walkthrough
  en vivo de `/demo/onboarding`. Patrón confirmado: wizard con progreso por
  segmentos, una pregunta por paso, cards de selección con wash + check,
  validación aria-live, CTA único, skip en footer, stagger 35–60ms, ease-out
  220ms. Detalle completo en `odd/evidence/braja-onboarding-recon.md`.
- **L3** (diseño v1): 3 pasos (nombre, moneda, ciudad) + mapeo de tokens.
- **L4** (2026-12-05, user): "el step de moneda no es necesario, siempre será
  ARS… Mi objetivo no es que copies el onboarding con los datos, porque el
  tipo de negocio de Braja es muy distinto a Toscana que es una pastelería.
  Mi objetivo es que copies la ui, experiencia de usuario, componentes de ui
  para aplicarlos con chakra-ui". → Rediseño: el deliverable pasa a ser el
  **kit de componentes Chakra v3** que reproduce la UI/UX de Braja + un
  wizard de 2 pasos (nombre, ciudad); moneda fuera del flujo (default ARS en
  la API, sin UI); el contenido de negocio de Braja queda fuera de scope
  (S8).
