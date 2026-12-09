# Onboarding de persona física (cliente particular): perfil + wizard

## Objetivo

Onboarding para el rol `customer` (persona física particular), diferenciado
del wizard de negocio (`/onboarding/tenant`). Reutiliza el **kit Chakra v3
existente** en `src/modules/onboarding/` (port de Braja, PR #95) — misma UI/UX,
mismo `useStepper`, mismos tokens. Nuevo contrato de API para el **perfil del
usuario** (nombre, apellido, teléfono) + paso opcional de **dirección de
entrega por defecto** (reutiliza el AddressBook existente
`/customers/me/addresses`).

El flujo de negocio queda **intacto**; la diferenciación es por rol.

Base: `feat/tenant-onboarding` (PR #95, aún no mergueado) — el kit vive ahí.
Al mergear #95, rebasear esta rama sobre `main` (el diff del PR se limpia
solo).

Branch: `feat/personal-onboarding`. Delivery: ask-on-risk. Runners: `pytest`
(backend), `vitest` + `tsc` + `eslint` (frontend).

Scope confirmado (2026-12-06, default recomendado del agente sin objeción):
**nombre + teléfono obligatorios, dirección opcional** (no gatea la
completitud).

## Fuente de verdad

- Contrato de API: definido en este ODD (bloque "Contrato de API",
  autoritativo).
- AddressBook existente: `createMyAddress` en
  `frontend/src/services/ordersService.ts:70` (POST
  `/customers/me/addresses`), tipo `Address` en
  `frontend/src/types/orders.ts:31`, invariant de un solo default (migración
  `0004_customer_addresses_one_default.sql`).
- Diseño: `DESIGN.md` (tokens semánticos, flat, un acento coral, targets
  ≥ 44px).
- UX: `impeccable` command `onboard` (una pregunta por paso, skip visible,
  time-to-value).
- UI de referencia: kit `src/modules/onboarding/` + wizard de tenant
  (`src/app/onboarding/tenant/page.tsx` en `396c31f`) como patrón de layout,
  botón "Atrás" (variante `surface` con tokens) y mount guard.
- Estado actual: `User` (`backend/src/domain/models.py:49`) tiene
  email/id/role/google_id; `UserORM` (`backend/src/data/models.py:47`) sin
  nombre/teléfono; migraciones = archivos `.sql` numerados
  `backend/migrations/0001..0019` (siguiente: **0020**) con secciones
  `-- === upgrade (portable) ===` (SQLite, tests) y
  `-- === upgrade (postgres only) ===`, + test dedicado
  `tests/integration/data/test_migration_NNNN.py` (patrón
  `test_migration_0012.py`); post-login en `LoginForm.tsx:105-120` llama
  `getTenant()` **incondicionalmente** (404 → `/onboarding/tenant` para todos
  los roles — bug latente para `customer`, lo corrige S5).

## Contrato de API (autoritativo)

- `GET /api/v1/profile` → 200
  `{first_name: string|null, last_name: string|null, phone: string|null,
  onboarding_complete: boolean}` | 404 (usuario inexistente) | 401
- `PATCH /api/v1/profile` body `{first_name?: string, last_name?: string,
  phone?: string}` (parcial; omitido/null = no cambia) → 200 mismo shape |
  422 | 404 | 401
- `onboarding_complete` = first_name AND last_name AND phone no vacíos
  (post-trim). La dirección **no** gatea la completitud.

## Reglas de dominio (cero lógica en repos/SQL)

- `first_name` / `last_name`: trim; 1–60 chars; valor presente vacío →
  error 422.
- `phone`: normalizar (quitar espacios y no-dígitos, admite `+` inicial
  opcional); **8–15 dígitos** → válido; se guarda normalizado (solo dígitos,
  sin `+`). `"0357 412-3456"` → `"03574123456"` (12 dígitos, válido).
- Update parcial: se puede PATCHear un solo campo; `onboarding_complete` se
  recalcula en cada guardado.

## Flujo: wizard de 3 pasos (ruta `/onboarding/personal`)

Layout común (idéntico al wizard de tenant): `OnboardingShell` → header
(logo + "Paso N de 3" + 3 segmentos) → columna 440px → bloque del paso → CTA
→ "Atrás" (variante `surface` con tokens, pasos 2+) → footer "Configurar más
tarde".

1. **Paso 1 · Nombre** — H1 "¿Cómo te llamás?" — sub "Así te reconocemos
   cuando hables con la pastelería. Podés cambiarlo cuando quieras." —
   `FieldStep` "Nombre" (requerido, 1–60, placeholder "Ej: María") +
   `FieldStep` "Apellido" (requerido, 1–60, placeholder "Ej: González");
   errores inline "Ingresá tu nombre." / "Ingresá tu apellido." CTA
   "Continuar".
2. **Paso 2 · Teléfono** — H1 "¿Cuál es tu teléfono?" — sub "Te lo usamos
   para avisos de pedidos y entregas. Podés cambiarlo cuando quieras." —
   `FieldStep` "Teléfono" (requerido, placeholder "Ej: 357 412 3456"); error
   inline "Ingresá un teléfono válido (8 a 15 dígitos)." CTA "Continuar".
3. **Paso 3 · Dirección de entrega (opcional)** — H1 "¿A dónde te
   entregamos?" — sub "La guardamos como dirección por defecto para agilizar
   tus pedidos. Es opcional: podés agregarla después en tu perfil." —
   `FieldStep`s: "Calle y número" (1–120, "Ej: Av. Belgrano 1234"), "Ciudad"
   (≤120, "Ej: Río Tercero"), "Código postal" (≤20), "Provincia" (≤60) — si se
   completa alguno, calle y ciudad son obligatorios; errores "Ingresá la
   calle." / "Ingresá la ciudad." CTA final "Listo, empezar".

Sin botón "Saltar este paso" por paso (decisión de UX de `396c31f`): el skip
es el footer global o dejar el paso 3 vacío ("Listo, empezar" sin dirección).

Completar: `PATCH /api/v1/profile {first_name, last_name, phone}` + (si hay
dirección) `POST /api/v1/customers/me/addresses {street_line_1, city,
postal_code?, province?, phone: null}` (el backend gestiona `is_default`) →
toast "¡Todo listo!" / "No pudimos guardar tu perfil. Probá de nuevo." →
`router.replace("/")`.

**Navegación y estados**

- Mount: `GET /api/v1/profile` → 401 → `/login`; 200 `onboarding_complete`
  → `/`; incompleto → wizard.
- PATCH 200 → (dirección si aplica) → toast → `replace("/")`; PATCH 422 →
  error inline con el detalle del backend, queda en el paso.
- Post-login (`LoginForm`) **por rol**:
  - `negocio`: `GET /tenant` → 404 → `/onboarding/tenant` (sin cambios).
  - `customer`: `GET /profile` → `!onboarding_complete` →
    `/onboarding/personal`.
  - `admin`: directo al destino de `postLoginTarget` (sin wizards).
- Skip "Configurar más tarde" (footer): `replace("/")` sin guardar;
  re-enganche: página `/profile` existente.
- Sin `localStorage`.
- `proxy.ts` sin cambios (`/onboarding` ya está en PROTECTED_PREFIXES).

## Specs

- **S1 — Data**: migración `backend/migrations/0024_user_profile.sql`
  (renumerada de 0020: ese número lo ocupa `feat/order-prep-states`, PR #85
  abierto) (`first_name VARCHAR(60) NULL, last_name VARCHAR(60) NULL, phone
  VARCHAR(20) NULL` en `users`) con secciones portable/postgres + test
  `tests/integration/data/test_migration_0024.py` (patrón
  `test_migration_0012.py`: estado previo `CREATE TABLE users(...)` en
  SQLite, aplica la sección portable, aserta columnas).
- **S2 — Dominio**: `User` + 3 campos (`Optional[str] = None`, dataclass
  frozen — constructores existentes siguen validos, ver "Call sites");
  VO `UserProfile` (first_name, last_name, phone, onboarding_complete);
  reglas en dominio; use cases `GetUserProfile` / `UpdateUserProfile`
  (`dataclasses.replace` + `save` existente del repo; **sin cambios en la
  interfaz** `UserRepository`: `get_by_id` y `save` ya existen).
- **S3 — API**: paquete `backend/src/api/v1/profile/` (`router.py` +
  `schemas.py` + `__init__.py`), montado en `src/main.py` con
  `prefix="/api/v1"` (mismo patrón que `tenant_router`); dependencias
  `current_user` idénticas al router de tenant.
- **S4 — Wizard**: página `frontend/src/app/onboarding/personal/page.tsx`
  (3 pasos) sobre el kit (`OnboardingShell`, `OnboardingHeader`,
  `OnboardingProgress`, `StepHeader`, `FieldStep`, `StepTransition`,
  `useStepper`, `OnboardingFooter`); cliente de perfil en
  `frontend/src/lib/api.ts` (`getMyProfile` / `updateMyProfile` + tipos,
  patrón de `getTenant` línea 150); dirección vía
  `ordersService.createMyAddress` (existente); botón "Atrás" = variante
  `surface` con tokens (patrón `tenant/page.tsx` post-396c31f); `User` en
  `frontend/src/types/auth.ts` + 3 campos opcionales.
- **S5 — Rutas**: post-login por rol en `LoginForm.tsx` (corrige el flujo
  incondicional actual) + mount guard del wizard; `proxy.ts` sin cambios.
- **S6 — Accesibilidad y motion**: AA (labels visibles, focus visible,
  `aria-live` en validación); `prefers-reduced-motion` desactiva
  transiciones; 375px sin overflow horizontal; targets ≥ 44px.
- **S7 — Fuera de scope**: cambios al AddressBook (se reutiliza tal cual),
  wizard de negocio (intacto), empty state admin, "cambiar de tipo de
  cuenta" (el rol lo define la cuenta), analytics, magic link.

## Casos de prueba (autoritativos)

| ID | GIVEN | WHEN | THEN |
|----|-------|------|------|
| D1 | Usuario nuevo (sin campos) | GET `/api/v1/profile` | 200; `first_name`/`last_name`/`phone` = null; `onboarding_complete=false` |
| D2 | Usuario nuevo | PATCH `{first_name:"María", last_name:"González", phone:"3574123456"}` | 200; persistido; `onboarding_complete=true` |
| D3 | Usuario sin phone | PATCH `{phone:"12"}` | 422 (menos de 8 dígitos) |
| D4 | Usuario | PATCH `{first_name:""}` | 422 (vacío) |
| D5 | Usuario | PATCH `{first_name:"x"*61}` | 422 (más de 60) |
| D6 | Usuario | PATCH `{phone:"0357 412-3456"}` | 200; `phone="03574123456"` (normalizado) |
| D7 | Usuario con first_name | PATCH `{last_name:"Pérez"}` | 200; `first_name` intacto; complete según phone |
| D8 | Sin sesión | GET/PATCH `/api/v1/profile` | 401 |
| D9 | Mount sin sesión | GET 401 | redirect `/login` |
| D10 | Mount con perfil completo | GET 200 `complete=true` | `replace("/")` |
| D11 | Wizard paso 1 | CTA con campos vacíos | CTA deshabilitado; válidos ambos → paso 2 |
| D12 | Wizard paso 2 | phone `"123"` | error inline + CTA deshabilitado; `"3574123456"` → paso 3 |
| D13 | Wizard paso 3, dirección vacía | "Listo, empezar" | solo PATCH (sin POST de dirección); toast; `replace("/")` |
| D14 | Wizard paso 3, con dirección | "Listo, empezar" | PATCH + POST dirección; toast; `replace("/")` |
| D15 | Login exitoso rol `customer` (perfil incompleto) | post-login | redirect `/onboarding/personal` |
| D16 | Login exitoso rol `negocio` (sin tenant) | post-login | redirect `/onboarding/tenant` (regresión) |
| D17 | Wizard (375px) | render pasos 1–3 | sin scroll horizontal; CTA/footer ≥ 44px |

## Tasks

- **T1** — ODD (este archivo)
- **T2** — S1+S2+S3 (backend, hijo A): migración + dominio + API + tests
  D1–D8 (TDD: red → green)
- **T3** — S4+S5 (frontend, hijo B): cliente de perfil + wizard de 3 pasos +
  rutas por rol + tests D9–D17 (TDD: red → green)
- **T4** — Verificación (padre): gates completos + capturas 375px (light y
  dark) como evidencia

## Call sites (auditados 2026-12-06, para los briefs)

Backend — constructores `User(...)` (compatibles con el nuevo campo
`Optional = None`; **no requieren cambio**, listed to verify no breakage):
- `src/domain/use_cases/authenticate_user.py:21,27`
- `src/domain/use_cases/google_sign_in.py:37`
- `tests/integration/api/test_pr23_review_fixes.py:77`
- `tests/integration/api/test_google_auth_api.py:243`
- `tests/unit/domain/test_google_sign_in_use_case.py:31,49,76`

Backend — mapeo que SÍ cambia (nuevos campos):
- `src/data/repositories/sql_user_repository.py:7` (`_to_domain`), `:37`
  (`save` debe persistir), `:32` (`get_by_id` ya existe — lo usa el use case)
- `src/data/models.py:47` (`UserORM` +3 columnas)
- `src/domain/models.py:49` (`User` +3 campos)
- `src/main.py:56-67` (montaje de routers — agrega `profile_router`)

Frontend:
- `src/components/auth/LoginForm.tsx:105-120` (bloque post-login — lo toca
  S5)
- `src/lib/api.ts:150` (`getTenant` — patrón del cliente nuevo)
- `src/services/ordersService.ts:70` (`createMyAddress` — se reutiliza en el
  paso 3)
- `src/types/auth.ts:5` (`User` — extend)
- `src/modules/onboarding/*` (kit — se reutiliza, **no se modifica**)
- `src/app/onboarding/tenant/page.tsx` (referencia de patrón, no se modifica)

## Reglas

- Cero lógica de negocio en repos/SQL: la validación vive en dominio.
- Cero comentarios en código nuevo; la spec es el contrato.
- Tokens de `DESIGN.md` únicamente (sin hex inline, sin `fontFamily`
  inline); sin sombras de elevación, sin gradientes, sin segundo acento;
  copy es-AR con voseo.
- Motion solo con `transform`/`opacity` y con fallback
  `prefers-reduced-motion`.
- **TDD**: tests primero (red), implementación (green), refactor; el commit
  final trae tests + implementación; reportar la evidencia red→green.
- Commit por tarea (conventional); ruff/mypy limpios en archivos tocados.
- Baselines antes de reportar: `uv run pytest -q` (backend); `npx tsc
  --noEmit` + `npx eslint .` + `npx vitest run` + `npm run build` (frontend).
- Hijo: **no push, no PR, no `gh`**; el padre verifica y mergea.
- El código real del repo gana sobre el brief ante ambigüedad.

## Log

- **L1** (2026-12-06, user): "NO todos los clientes son dietéticas o
  negocios, también tienes que hacer el flujo para personas físicas
  particulares. En ese caso, existe un flujo similar?"
- **L2** (recon): existe flujo similar en dos lugares: (a) Braja — su wizard
  arranca con perfil personal (nombre, apellido, fecha de nacimiento), y el
  kit portado está diseñado para eso; (b) Toscana — el particular ya tiene
  AddressBook (`/customers/me/addresses` + `/profile`), rol `customer`
  existente; faltan el flujo guiado y los campos nombre/teléfono del usuario.
  `users` hoy: solo email/google_id/role.
- **L3** (2026-12-06, user): "dale, propone el ODD e implementalo con tdd
  usando delegation". Scope: nombre + teléfono obligatorios, dirección
  opcional (default recomendado, sin objeción del usuario).
- **L4** (2026-12-06): base = `feat/tenant-onboarding` (PR #95, sin merge —
  el kit vive ahí); al mergear #95, rebase sobre `main`. Delegation: 2 hijos
  secuenciales (backend, luego frontend) — modelo local con límite de
  contexto; 1 hijo a la vez.
