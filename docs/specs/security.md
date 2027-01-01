# Seguridad — 20 ítems obligatorios (trazabilidad completa)

> Documento de referencia de seguridad del proyecto. Cada ítem: **control → implementación (stack concreto) → dónde se aplica → verificación (test/auditoría)**.
> Stack: SPA de Vite (TanStack Router) + FastAPI + Postgres + OpenShip (borde OpenResty) + Docker.
> Aplicación por fase: **F0** = base (antes de cualquier endpoint de negocio) · **F1–F3** = por módulo · **F4** = auditoría final.
> Redacción: ítems y numeración según checklist de Gaspar. Este archivo + los ajustes en `master_plan.md` (§1.4) y `api_endpoints.md` (§0) forman el conjunto conforme. **Ningún ítem queda sin control.**

---

## 1. Ocultar API keys
- **Control**: ningún secreto (email transaccional, WhatsApp Cloud API, SMTP, DB, hCaptcha `secretkey`, token de arca-processor) vive en el frontend ni en el repo. Si el navegador necesita un servicio que pide una credencial, lo llama a través de un endpoint del backend que agrega la credencial (ej.: `/api/v1/admin/arca/*` con `ARCA_API_TOKEN`).
- **Implementación**:
  - Secrets solo en variables de entorno del runtime del backend (inyectadas en deploy; `env_file` fuera del repo).
  - **Solo las `VITE_*` de la allow-list** (P27): `VITE_API_URL`, `VITE_GA4_MEASUREMENT_ID`, `VITE_SITE_URL` y `VITE_GOOGLE_CLIENT_ID`, públicas por diseño. La lista vive en `frontend/src/public-env.test.ts`; una variable nueva entra con revisión en ese test. hCaptcha: `sitekey` es pública por diseño (se suma a la allow-list con el captcha); `secretkey` solo server-side.
  - Login Google: el client id es **público por diseño**: el front lo recibe en el build como `VITE_GOOGLE_CLIENT_ID`, con el mismo valor que `GOOGLE_CLIENT_ID` del backend; el `client_secret` **no se usa en el flujo GIS y no existe en la app**.
  - CI: después de `npm run build`, el step `secret-scan-build` corre `gitleaks` con `--redact` sobre todo `dist/`, con las reglas por defecto más `frontend/gitleaks-build.toml` (`sk-`, `Bearer` y connection strings con password; `AIza` y `xoxb` ya son reglas por defecto). Un step anterior planta una clave falsa generada en el momento y falla si el escaneo no la detecta.
  - Alcance: escanea el build de CI, que no tiene variables de producción. Detecta claves escritas en el código; una clave que solo se inyecte en el build de producción la frena la allow-list de `VITE_*`.
- **Dónde**: `infra/` (compose), `.github/workflows/ci.yml` (job `frontend`, step `secret-scan-build`), `frontend/gitleaks-build.toml`, `frontend/src/public-env.test.ts` · F0.
- **Verificación**: el step de CI **falla** si aparece algún patrón de secreto en el bundle, y `public-env.test.ts` falla si el front lee una `VITE_*` fuera de la allow-list; PR bloqueado.

## 2. Eliminar secretos de Git
- **Control**: cero secretos en el working tree y en el historial.
- **Implementación**:
  - `.gitignore`: `.env*`, `*.pem`, `*.key`, `secrets/`, `*.p12`.
  - `gitleaks` en **pre-commit** y en CI (scan completo del historial en push/PR).
  - Compose y configs con interpolación de variables, sin valores hardcoded.
  - Runbook de incidente: rotación inmediata del secreto → `git filter-repo` → force push → auditoría de acceso.
- **Dónde**: root del repo, CI step `secret-scan-repo` · F0.
- **Verificación**: `gitleaks detect` verde en cada PR; check en CI sobre la rama principal.

## 3. Key pública para DB
- **Control**: credenciales de Postgres **no públicas**, privilegio mínimo, sin superficie de red expuesta.
- **Implementación**:
  - Servicio `db` en red interna de Docker (`internal: true`), **sin puerto publicado** al host.
  - Usuario dedicado `dh_app` (no superuser, sin DDL en producción); opcional `dh_migrate` solo para Alembic.
  - Connection string únicamente en el entorno de runtime de la API.
- **Dónde**: `infra/docker-compose.yml` · F0.
- **Verificación**: en staging, `ss -lntp` no muestra 5432 fuera de la red interna; check de CI: el servicio `db` no tiene sección `ports`.

## 4. Row-Level Security
- **Control**: aislamiento de los datos privados del cliente **en la base de datos** (defensa en profundidad, no solo en repositorio).
- **Alcance**: single-tenant (decisión 2026-11-23: un único sistema para Toscana). No hay entidad tenant; la política es por rol y usuario.
- **Implementación** (`backend/migrations/0018_rls_role_policies.sql`):
  - Rol de aplicación `toscana_app` (LOGIN, sin superuser ni BYPASSRLS), distinto del owner de las tablas: las policies lo restringen.
  - `ENABLE` + `FORCE ROW LEVEL SECURITY` en las tablas con datos privados: `cart`, `cart_items`, `customer_addresses`, `orders`, `order_items`, `order_events`, `order_idempotency_keys`.
  - Contexto por sesión: `app.current_user_id` y `app.current_role` (seteados en `get_current_user` con `set_config(..., false)` y reseteados al cerrar la sesión de `get_db`); `app.webhook_order_id` (solo el webhook de pagos, después de verificar la firma).
  - Política: `admin` ve todo; `customer`/`negocio` solo filas propias (`user_id`/`customer_id`); sin contexto no matchea → deny por defecto.
  - `users`, `refresh_tokens` y `google_nonces` fuera de RLS a propósito: login y refresh las leen antes de que exista contexto autenticado.
- **Dónde**: `backend/migrations/0018_rls_role_policies.sql` · `backend/src/api/v1/dependencies.py` · `backend/src/data/db.py`.
- **Verificación**: `backend/tests/integration/test_rls_policies.py` — matriz por tabla conectando como `toscana_app`: cliente ve solo lo propio, anónimo no ve nada, admin ve todo, `negocio` scopeado como cliente, contexto de webhook limitado a un pedido, INSERT/UPDATE ajenos denegados.
- **Deploy**: apuntar `DATABASE_URL` a `toscana_app` (cambiando la password placeholder); mientras la app corra como superuser las policies quedan dormidas.

## 5. Encriptar datos sensibles
- **Control**: en tránsito (TLS), en reposo (volumen), y a nivel de campo.
- **Implementación**:
  - Tránsito: TLS en el edge (ítem 19); Postgres solo en red interna (ítem 3).
  - **Campo**: `customer.phone` y `customer.email` con Fernet (`cryptography`); clave en env de secreto; **rotación con doble clave** (key vieja para decrypt, nueva para encrypt).
  - Tokens magic link y de compra: se almacena **solo el hash SHA-256**, nunca el plaintext (ver ítem 10).
  - ID tokens de Google: se verifican **una vez** contra JWKS de Google y **nunca se almacenan ni se loguean**; la tabla `google_nonces` guarda solo el nonce (no el token).
  - Sesión: cookie httpOnly (ítem 9); cero datos de sesión en `localStorage`.
- **Dónde**: `api/domain/crypto.py` · F2 (customers) · F0 (tokens de auth).
- **Verificación**: pytest: `SELECT` directo muestra phone/email cifrados (≠ plaintext); round-trip decrypt correcto; tabla `magic_tokens` sin tokens legibles.

## 6. Forzar la autenticación
- **Control**: autenticado por defecto; lo público es la excepción explícita.
- **Implementación**:
  - API: dependencia `get_current_user` como default del router `/api/v1`. **Allow-list público (13)**: `GET /health`, `GET /ready`, `POST /auth/register`, `POST /auth/login` (email+password), `POST /auth/password-recovery`, `POST /auth/reset-password`, `POST /auth/magic-link` (planeado), `POST /auth/verify` (planeado), `POST /auth/purchase/redeem` (planeado), `GET /auth/google/nonce`, `POST /auth/google/signin` (login-CSRF + nonce), `POST /webhooks/whatsapp` (valida firma), `GET /webhooks/whatsapp/verify`. Capability links con token: `GET /pdf/{token}`, `GET /public/orders/{token}` y `GET`/`POST /public/order-emails/unsubscribe` (US-MAIL-01: token HMAC firmado con clave derivada de `SECRET_KEY` y el propósito; solo apaga los avisos de pedidos, no abre sesión). La lista vigente es `PUBLIC_ROUTES` en `tests/integration/api/test_public_routes_allowlist.py`.
  - Web: `ProtectedRoute` redirige a `/login?from=…` sin sesión; es solo experiencia de uso, la autorización real la hace la API.
  - Respuesta 401 genérica (sin revelar por qué falló): `get_current_user` responde siempre `"Sesión inválida o vencida"` (`INVALID_SESSION_DETAIL`) y deja el motivo en el log, sin el token. Los guards de rol responden 403 `FORBIDDEN_DETAIL` sin nombrar roles. El login con Google responde un único 401 (`GOOGLE_SIGNIN_FAILED_DETAIL`) para token inválido, nonce o identidad, y el texto de google-auth solo va al log (US-SEC-13).
  - Errores no controlados: `UnhandledErrorMiddleware` (`api/v1/unhandled_errors.py`, dentro de CORS) responde 500 `{"detail": "<texto genérico en español>", "error_id": "<uuid>"}`, sin tipo, mensaje ni traza; la traza va al log con el mismo `error_id`, el método y el path. El front muestra "Ocurrió un error. Código: <error_id>" (US-SEC-13).
- **Dónde**: `api/presentation/auth.py`, `frontend/src/components/auth/ProtectedRoute.tsx` · F0.
- **Verificación**: pytest iterativo: cada ruta del OpenAPI no incluida en el allow-list, sin cookie → **401**. `tests/integration/api/test_auth_error_details.py` (mismo 401 en los cuatro casos, 403 sin roles) y `test_unhandled_errors.py` (500 sin fugas, `error_id` en el log, headers CORS).

## 7. Restringir el acceso a registros (IDOR)
- **Control**: todo objeto pertenece al tenant de la sesión; imposible leer/modificar registros de otro tenant.
- **Implementación**:
  - Repositorios filtran por `tenant_id` + RLS (ítem 4).
  - Objeto ajeno o inexistente → **404** (nunca 403, no se revela existencia).
  - Los responses no exponen `tenant_id` ni ids internos en links públicos.
- **Dónde**: todos los routers · F0 (convención) → F3 (recursos completos).
- **Verificación**: matriz IDOR en pytest por recurso (ingredient, product, customer, order, budget): usuario A + id del tenant B → 404; usuario A + id propio → 200.

## 8. Bloquear manipulación de campos
- **Control**: el cliente no puede inyectar campos que no le corresponden ni valores computados.
- **Implementación**:
  - Pydantic v2: esquemas **Create / Update / Response** separados; `model_config = ConfigDict(extra="forbid")`.
  - **Solo el servidor escribe**: `id`, `tenant_id`, `created_at`, `seq`, `price`, `costs`, `total`, `breakdown`, `final_price` (motor de precio), `stock_qty` (solo vía `POST /ingredients/{id}/stock`), `status` (solo vía endpoints de transición con máquina de estados).
  - Secuencias (`#000NN`) vía Postgres (row lock por tenant).
- **Dónde**: `api/presentation/schemas/` · F0 (convención) → F3.
- **Verificación**: pytest: payload con campos extra → **422**; pedido enviado con `total` propio del cliente → el precio final siempre sale del motor (assert numérico contra la fórmula).
- **Vigilancia (US-SEC-14)**: `tests/integration/api/test_request_schemas_hardening.py` recorre el OpenAPI que arma `app.openapi()` (sirva o no `/openapi.json`) y falla si un body de request no tiene `extra="forbid"`. Las excepciones viven en `EXEMPT_REQUEST_BODIES`, cada una con su motivo; hoy solo los tres uploads multipart (imports, comprobante de pago, imagen de producto), acotados por tamaño de archivo y por `MaxBodySizeMiddleware`.

## 9. Proteger Session cookies
- **Control**: sesión en cookie con flags estrictos y vida corta.
- **Implementación**:
  - `Set-Cookie: access=…; HttpOnly; Secure; SameSite=Strict; Path=/` con TTL corto (15–30 min) + rotación en cada `verify`. Strict es compatible con ambos flujos (magic link y GIS son navegaciones top-level).
  - Logout: invalidación server-side (blocklist con TTL = expiración del token).
  - Rotación de refresh: cada `POST /auth/refresh` consume el token presentado y emite un sucesor en la misma familia (consume → emitir → registrar el vínculo, en ese orden). Reuso del token anterior dentro de la ventana de gracia de 30 s (`REFRESH_REUSE_GRACE_SECONDS`) devuelve el sucesor ya emitido, sin token nuevo, solo si ese sucesor sigue vivo; fuera de la ventana o con `jti` desconocido se revoca la familia; un token vencido responde 401 sin revocar la familia (el vencimiento no prueba robo). Sin sesión en `localStorage` (RNF-P1-03, ya en spec de P1).
- **Dónde**: `api/presentation/auth.py` · F0.
- **Verificación**: pytest + curl: la cookie tiene `HttpOnly`, `Secure`, `SameSite=Strict`; E2E: `document.cookie` no la expone.

## 10. Hashear contraseñas
- **Control**: nada en plaintext; regla explícita para el futuro.
- **Implementación**:
  - **Auth por contraseña implementada (2026-12)**: passwords con **argon2id** (`argon2-cffi`, `PasswordHasher` defaults), salt por usuario, comparación en tiempo constante, **rehash transparente** (`check_needs_rehash` tras verify exitoso). Prohibido MD5/SHA-1/SHA-256-sin-salt para passwords. Cuenta solo-Google: `users.password_hash` NULL (login por contraseña responde 401 genérico contra hash dummy, timing igualado).
  - Tokens (magic link / compra / **reset de password**): generación con `secrets.token_urlsafe(32)` (≥256 bits) y almacenamiento **solo como hash SHA-256** (ítem 5). Reset: TTL 1 h, single-use, revoca todas las sesiones del user al canjear.
- **Dónde**: `domain/auth/passwords.py` + `api/v1/auth/router.py` + `data/mail/` (Resend) · P1.
- **Verificación**: pytest: `password_reset_tokens` sin plaintext (solo hash); entropía del token ≥256 bits; parámetros argon2id verificados; reset single-use + replay rechazado.

## 11. Rate limiting
- **Control**: throttling por endpoint, por email/usuario/IP.
- **Implementación** (limitador propio `SlidingWindowRateLimiter` in-memory; tabla de límites en `api_endpoints.md` §0):
  | Endpoint | Límite |
  |---|---|
  | `POST /auth/magic-link` | 3/h por email · 10/h por IP |
  | `POST /auth/verify` | 10/h por IP |
  | `GET /auth/google/nonce` | 60/h por IP |
  | `POST /auth/google/signin` | 10/h por IP |
  | `POST /auth/purchase/redeem` | 5/h por IP |
  | `POST /auth/google/link` | 10/h por usuario |
  | `POST /auth/login` | **10 fallos en 1 h → lockout 1 h**: un cupo por email para clientes desconocidos (todas las IPs juntas) y otro por navegador de confianza (cookie firmada `login_device`, OWASP device cookies), así un atacante no puede dejar afuera al dueño; los intentos en vuelo cuentan (sin carrera); el reset de contraseña desbloquea e invalida las cookies de confianza anteriores (van atadas al hash vigente); estado in-memory por proceso, con tope de entradas que nunca desaloja un bloqueo activo · 30/h por IP |
  | `POST /auth/register` | 10/h por IP |
  | `POST /auth/password-recovery` | 5/h por IP |
  | `POST /auth/reset-password` | 10/h por IP |
  | `GET`/`POST /public/order-emails/unsubscribe` | 20/min por IP |
  | `GET /auth/me`, `POST /auth/refresh`, `POST /auth/logout` | sin límite (corren en cada carga de página; US-SEC-04) |
  | `POST /contact` (si existe) | 5/h por IP |
  | `POST /ingredients/import` | 10/h por usuario |
  | Escrituras (POST/PATCH/DELETE) | 60/min por usuario |
  | Global | 300/min por IP |
  - Exceso → **429** + `Retry-After` + headers `X-RateLimit-*`.
- **Riesgos aceptados del lockout de cuenta** (2026-12, `odd/tasks/login-email-password.md`): por **cuenta y no por IP** (un ataque multi-IP no bloquea a la víctima; el límite global por IP sigue cubriendo barridos); **sin email de aviso** al bloquearse (confirmaría existencia de cuentas al atacante, contradice la anti-enumeración — aviso solo por UI: 429 + countdown; deuda GS-11); **single-worker** (uvicorn default): restart resetea lockouts activos (fail-open) y multi-worker no comparte estado (deuda declarada D8/RNF-P1-10); la IP se toma de `request.client.host` sin headers de proxy (afecta solo al límite global por IP, F6).
- **Dónde**: `api/presentation/rate_limit.py` (dependency por endpoint) · F0 (auth) → F4 (todas las escrituras).
- **Verificación**: pytest (TestClient): agotar el límite → 429 con `Retry-After`; test manual en staging.

## 12. Protección contra bots
- **Control**: verificación humana en entradas públicas y autenticación de webhooks.
- **Implementación**:
  - **hCaptcha** con validación server-side (`secretkey`): `POST /auth/magic-link` (y `POST /contact` si existe).
  - **Honeypot** (campo oculto) en formularios públicos: si se completa → se descarta silenciosamente (202, sin enviar email).
  - **Login Google (GIS)**: nonce server-issued de un solo uso atado a cookie pre-auth (anti-replay) + **login-CSRF**: solo same-origin (`Sec-Fetch-Site`), fail-closed, decidido antes de verificar el token (skill `google-signin`).
  - `POST /webhooks/whatsapp`: **verificación de firma** de la Cloud API + dedupe por id de evento (anti-replay).
  - Producción: `/docs` y `/openapi.json` **desactivados o detrás de auth**; `robots.txt` sin indexar rutas sensibles.
- **Dónde**: F0 (auth) · F3 (webhook) · F4 (docs).
- **Verificación**: pytest: magic-link sin captcha válido → 403; webhook con firma inválida → 401; honeypot completado → no se dispara envío de email.

## 13. Parametrizar queries
- **Control**: ninguna SQL con concatenación de strings.
- **Implementación**:
  - SQLAlchemy Core/ORM **exclusivamente con bind parameters**.
  - Filtros dinásticos (`q`, `status`, fechas) construidos con `where()` tipado; búsqueda con `pg_trgm` (índice), no string-mangling.
  - `set_config` de RLS (ítem 4) con parámetro, nunca interpolado.
  - Prohibido `text()` con f-strings (excepción: migraciones, y solo parametrizadas).
- **Dónde**: `api/data/` · F0 → F3.
- **Verificación**: regla de ruff/grep en CI que bloquea `text(f"…")`/f-strings en `execute(`; mypy strict.

## 14. Validar inputs
- **Control**: validación tipada y acotada en toda entrada.
- **Implementación** (Pydantic v2):
  - Allow-lists: `unit ∈ {kg,g,L,ml,unidad}`, `status ∈ enum`, `reason ∈ {compra,merma,ajuste}`, `calc_mode ∈ {cost_plus,manual}`.
  - Longitudes máximas: `name ≤ 120`, `notes ≤ 2000`, `description ≤ 5000`.
  - Montos `Decimal`: `≥ 0`, máximo 9 dígitos + 2 decimales; cantidades enteras `≥ 1`; fechas válidas; email con formato (el flujo de magic link lo verifica con el uso).
  - `extra="forbid"` en todos los esquemas (ítem 8).
- **Dónde**: `api/presentation/schemas/` · F0 (primeros formularios) → F3.
- **Verificación**: pytest por schema: payload inválido → 422 con campo; bordes (longitud máxima, monto negativo, cantidad 0).
- **Topes en todo body (US-SEC-14)**: el meta-test del ítem 8 también falla si un texto no tiene `max_length` o una lista no tiene tope. Se aceptan sin tope de largo los valores cerrados (`Literal`/`Enum`), las fechas y los montos `Decimal` (`Money`/`Qty`/`Pct`).
  - Ids: `MAX_ID_LENGTH = 36` (`api/v1/request_limits.py`).
  - Listas de documentos que arma el admin (pedidos, presupuestos, facturas, recetas de costos, vista previa de precio): `MAX_ADMIN_LIST_ITEMS = 200`.
  - Los largos salen de la columna o del dominio cuando existen (nombre y apellido de perfil 60; solicitud de negocio 60/80/120/80; CUIT 11). Los que no tienen fuente quedan en una constante con su motivo: credencial de Google 4096, línea de import de ingredientes 500, DNI tal como se escribe 12, teléfono antes de normalizar 30, fecha ISO 10.
  - `customer_type` del formulario de contacto es `Literal["consumer", "business"]`.

## 15. Sanitizar contenido
- **Control**: todo contenido generado por el usuario se trata como **texto inerte**, nunca como HTML/código.
- **Implementación**:
  - Web: escaping por defecto de React; **prohibido** `dangerouslySetInnerHTML` con datos de usuario.
  - PDF: inserción de texto nativa (ReportLab); si se usa WeasyPrint (HTML), el contenido de usuario pasa por `bleach` (allow-list vacía de tags).
  - WhatsApp: mensaje plain-text; el template escapea/cita los campos de usuario.
  - Prohibido `eval` / `new Function` / ejecución dinámica de contenido.
- **Dónde**: `web/modules/*`, `api/presentation/pdf.py` · F2 (pedidos) → F3 (PDF/WhatsApp).
- **Verificación**: test XSS: `name`/`notes` con `<img src=x onerror=alert(1)>` → renderiza como texto literal en UI, PDF y mensaje de WhatsApp (sin tag ejecutable).

## 16. Restringir archivos
- **Control**: acceso controlado a archivos; sin subidas arbitrarias.
- **Implementación**:
  - **v1: sin uploads de usuario**, con la excepción del **upload de imagen de producto** (P12): admin-only (403 a roles de portal), multipart con validación por **magic bytes** (JPEG/PNG/WebP — el `Content-Type` del cliente no basta), ≤15 MB (tope de body de 16 MiB solo en esa ruta; el resto de la API sigue en 6 MiB, DI7), dimensiones mínimas, tope de 40 MP leído del header antes de decodificar (contra bombas de descompresión) y **re-encode** a WebP 85 fuera del event loop: se descartan EXIF (GPS incluido), XMP y perfil ICC, los WebP animados se rechazan y nunca se guarda el archivo subido tal cual (US-IMG-02); nombre de archivo = clave versionada `products/<product_id>/<sha256[:16]>.webp` (nunca el nombre enviado por el cliente; el storage rechaza claves que salgan de la raíz), storage en disco fuera del webroot, sin ejecución, sin listing de directorio, `/media` con `nosniff` (spec `p12_product_media.md`).
  - **Excepción de comprobante de transferencia (O5, 2026-11-25)**: `POST /orders/{id}/receipt` — multipart con validación por **magic bytes** (PDF/JPEG/PNG — el `Content-Type` del cliente no basta; un GIF con header `image/jpeg` → 422), ≤5 MiB, nombre de archivo derivado del pedido + extensión (nunca el nombre enviado), storage en disco fuera del webroot, sin ejecución, sin listing. Solo el **owner del pedido** sube (pedido ajeno → 404 anti-sondeo, igual para POST y GET); solo el pedido puede llevar 1 comprobante, inmutable (re-carga → 409, el original no se toca). Descarga binaria `Content-Disposition: inline` para owner/admin (404 anti-sondeo); `receipt_viewed_at` solo lo setea el admin. Borrado físico+lógico **admin only** y solo en `delivered` (409 antes) (ODD `odd/tasks/transfer_receipt_verification.md`, S3).
  - PDF: solo vía `GET /budgets/{id}/pdf` **autenticado** o mediante URL firmada (expiración ≤ 1 h, single-use). Sin directorio estático de PDFs alcanzable por path.
  - Edge: `X-Content-Type-Options: nosniff` (ítem 18); sin listing de directorios.
- **Dónde**: F3 (PDF) · F4 (edge).
- **Verificación**: pytest: path directo de PDF sin sesión ni URL válida → 403/404; URL firmada expirada → 410; upload con tipo no permitido (magic bytes, content-type falsificado) → 422; upload de imagen con token de cliente → 403; JPEG con GPS → guardado sin EXIF; header de más de 40 MP → 422 sin decodificar. E2e R1–R16 (`backend/e2e/cases.py`): comprobante con tipo falsificado (GIF + header `image/jpeg`) → 422, >5 MiB → 422, pedido ajeno → 404 (POST y GET), re-carga → 409 con original intacto, reenvío tras rechazo → 409 (R16), borrado solo en `delivered`.

## 17. Devolver datos necesarios
- **Control**: exposición mínima; los datos internos nunca salen hacia el cliente final.
- **Implementación**:
  - Esquemas **Response** explícitos (solo los campos que consume la UI); sin `*` ni dumps de entidad completa.
  - `costs`, `breakdown`, `total_costos`, `margin`/`ganancia`: **solo** en responses al usuario del tenant. **Nunca** en PDF, ni en el template de WhatsApp, ni en links públicos.
  - **RBAC por endpoint (P12)**: todo endpoint que sirve datos de gestión (costos, recetas, márgenes, stock, precios de compra, PII de clientes, pedidos ajenos, settings, calculadora) exige `require_admin` (403 explícito) — no basta con ocultar en UI. Los endpoints de portal validan pertenencia (404 anti-sondeo). Matriz completa en la sección **RBAC**.
  - Listados siempre paginados (ítem 3 del contrato); `GET /me` sin campos innecesarios.
- **Dónde**: `api/presentation/schemas/` · F0 → F3.
- **Verificación**: pytest: el PDF y el template de WhatsApp no contienen campos de costos/margen; los responses no incluyen campos internos no declarados.

## 18. Security headers
- **Control**: hardening de headers en todas las respuestas.
- **Implementación** (servidor de borde — autoridad única: el front es estático y no puede enviar headers, así que **sin esta configuración no hay ninguno**):
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload`
  - **Pendiente (US-SEC-18)**: `Content-Security-Policy` adaptada a la SPA (`'self'`; más `https://accounts.google.com` en `script-src`, `connect-src` y `frame-src` para el botón GSI)
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY` (+ `frame-ancestors 'none'` en CSP)
  - `Referrer-Policy: strict-origin-when-cross-origin`
  - `Permissions-Policy: geolocation=(), camera=(), microphone=()`
- **Dónde**: `frontend/openship.json` (`routes.headers`) para la web. Los de la API siguen pendientes (US-SEC-18).
- **Verificación**: `frontend/src/openship-config.test.ts` fija la lista en CI; tras cada deploy, `curl -sI` sobre `/` y una ruta profunda como `/contact`.

## 19. Forzar HTTPS
- **Control**: solo TLS en producción.
- **Implementación**:
  - Caddy con TLS automático (ACME); redirect **301** http→https; HSTS (ítem 18); sin mixed content (recursos absolutos `https://` o protocol-relative).
  - Probadores internos (`/health`) accesibles solo desde la red interna de Docker.
- **Dónde**: `infra/Caddyfile` · F0.
- **Verificación**: CI: `http://…` devuelve 301 a `https://…`; header HSTS presente; grep del bundle sin URLs `http://` absolutas.

### CORS (US-SEC-12)
- **Control**: la API solo acepta pedidos con credenciales desde los orígenes de Toscana.
- **Implementación**:
  - `CORS_ORIGINS` (variable de entorno, separada por comas) es la única lista de orígenes. `Settings.validate_for_startup()` corta el arranque si tiene `*` (en cualquier entorno) y, en `prod`, si está vacía o si algún origen no es exactamente `https://host[:puerto]`, en minúsculas, sin path, query ni barra final.
  - `CORSMiddleware` con métodos (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`) y headers (`Content-Type`, `Idempotency-Key`) explícitos, `Content-Disposition` expuesto para las descargas y preflight cacheado 600 s. Constantes en `backend/src/core/config.py`.
  - Un origen fuera de la lista no recibe `Access-Control-Allow-Origin`; el navegador bloquea la respuesta. Starlette igual manda `Access-Control-Allow-Credentials: true`, que sin el origen no tiene efecto.
  - El login con Google usa la misma lista cuando falta `Sec-Fetch-Site`.
- **Dónde**: `backend/src/core/config.py`, `backend/src/main.py`.
- **Verificación**: `backend/tests/unit/test_startup_config.py`, `backend/tests/integration/api/test_cors.py`, `backend/tests/unit/domain/test_google_csrf.py`.

## 20. Escanear dependencias
- **Control**: vulnerabilidades conocidas bajo control continuo.
- **Implementación**:
  - CI (cada PR + schedule semanal): `pip-audit` (API) y `pnpm audit --audit-level=high` (web).
  - Dependabot: actualizaciones semanales de dependencias npm y de GitHub Actions (`dependabot.yml`).
  - Lockfiles comprometidos (`uv.lock`/`requirements.txt` + `pnpm-lock.yaml`); CI instala **desde lockfile** (reproducibilidad).
  - Política: CI **falla** con critical/high explotables; imágenes base actualizadas trimestralmente (opcional: `docker scout`).
- **Dónde**: `.github/workflows/ci.yml`, `.github/dependabot.yml` · F0 (desde el primer PR).
- **Verificación**: step de CI rojo ante CVE high; reportes de `pip-audit`/`pnpm audit` archivados como artifacts.

---

## RBAC — matriz de roles por endpoint (P12, 2026-11-08)

> Cierre de fugas: antes de este cambio, 27 endpoints de gestión respondían con `get_current_user` (solo sesión) sin verificar rol — un token de `cliente`/`negocio` podía leer recetas con costo por línea, proveedores, stock, PII de clientes, pedidos ajenos y el dashboard de márgenes. Regla: **la fuga es 403 (o 404 por pertenencia), nunca ocultación en UI**. Test de regresión permanente: `backend/tests/integration/api/test_admin_rbac_matrix.py` (matriz parametrizada por endpoint: token de `cliente`/`negocio` → 403, anónimo → 401, admin → 200, catálogo por audiencia → 200). La matriz rol×audiencia de precios vive en `test_audience_rbac_matrix.py` (ex `test_rbac_matrix.py`).

| Endpoint | Dato expuesto | Guard |
|---|---|---|
| `GET /ingredients`, `GET /ingredients/{id}`, `GET /ingredients/{id}/movements` | precios de compra, stock, historial | admin |
| `GET /tenant/settings` | horas, margen, markup, branding | admin |
| `GET /products` (sin `audience`), `GET /products/{id}` (sin `audience`) | receta, costos por línea, margen | admin |
| `GET /customers`, `GET /customers/{id}` | PII de todos los clientes | admin |
| `GET /orders`, `GET /orders/{id}` | pedidos de todos, margen, PII | admin |
| `GET /budgets`, `GET /budgets/{id}`, `GET /api/v1/pdf/budgets/{id}/pdf` | presupuestos con costos | admin |
| `GET /calc/settings`, `/calc/material-categories`, `/calc/product-categories`, `/calc/suppliers`, `/calc/default-costs`, `/calc/materials`, `/calc/materials/{id}`, `/calc/materials/{id}/cost-history`, `/calc/products`, `/calc/products/price-list`, `/calc/products/price-list/export`, `/calc/products/{id}`, `/calc/products/{id}/versions`, `/calc/dashboard` (14) | costos, proveedores, dashboard de márgenes | admin |
| `POST /orders/{id}/payment`, `GET /orders/{id}/payment` | estado de pago del pedido | rol portal + **pertenencia** (pedido ajeno → 404) |
| `GET /products?audience=`, `pricelist/*` | precio de la audiencia propia | rol portal |
| `POST|DELETE /products/{id}/image` | imagen del producto | admin |
| `POST|DELETE /cart*`, `GET /orders/mine*`, `/customers/me/addresses` | carrito y pedidos propios | rol portal + pertenencia |

### Matriz P13 — Facturación ARCA (2026-11-11)

> Módulo nuevo: emisión de comprobantes fiscales. Regla: **admin-only sin excepciones** — un token de sesión `cliente`/`negocio` no puede emitir ni leer comprobantes ni el PDF, ni desde consola ni con cookie de sesión de otro rol. Kill-switch: sin CUIT+punto de venta configurados (`invoicing_settings`) y sin credenciales legibles, la emisión devuelve 503 con código explícito (`invoicing_not_configured` / `afip_credential_missing` / `afip_unavailable`) — nunca 500. Test de regresión permanente: `backend/tests/integration/api/test_invoicing_rbac_matrix.py`.

| Endpoint | Dato expuesto | Guard |
|---|---|---|
| `POST /api/v1/invoices` | CAE, importes, receptor (PII) — **acción financiera irreversible** | `require_admin` + kill-switch 503 |
| `GET /api/v1/invoices` | CAE, receptor (PII) | `require_admin` |
| `GET /api/v1/invoices/{id}` | CAE, receptor (PII), observaciones de ARCA | `require_admin` |
| `GET /api/v1/invoices/{id}/pdf` | PDF fiscal completo (CUIT, CAE, importe) | `require_admin` |
| `GET /api/v1/invoicing/settings` | datos fiscales del emisor (CUIT, domicilio, IB) | `require_admin` |
| `PUT /api/v1/invoicing/settings` | modifica datos fiscales del emisor | `require_admin` |

> Credenciales AFIP (certificado, clave privada, token WSAA) **nunca** viajan por la API ni aparecen en responses/logs: solo por variables de entorno del backend (`AFIP_*`, ítems 1–2). El CUIT y el punto de venta no son secretos (van impresos en todo comprobante) y viven en la tabla de settings.

---

## 21. Anti-patterns observados en producto de referencia (no aplicar)

> Recon de `elclubdelosaludable.ar` (2026-10-23, skill `web-product-recon`; Angular/MERN/JWT, operativo en producción). Padece los tres anti-patterns abajo. Documentado para justificar las premisas de este doc (ítems 9–10, RNF-P1-03) y para no retroceder por imitar a la referencia.

| Anti-pattern (observado en el bundle) | Riesgo | Postura Toscana |
|---|---|---|
| Access token JWT en `localStorage` (`access_token`) | Cualquier XSS lee el token → sesión robada | Sesión solo en cookie `HttpOnly` (ítem 9, RNF-P1-03); cero datos de sesión en storage del navegador |
| JWT sin `exp` tratado como válido (el código lo acepta para rol admin) | Token vivo indefinido; sin revocación por vencimiento | `exp` obligatoria en todo token (interceptor + `verify`); logout invalida server-side (ítem 9) |
| Rol (`admin`/`client`) derivado y expuesto en `localStorage` | La UI decide seguridad con datos del cliente | Roles/permisos siempre desde el servidor (`GET /me`); la UI nunca decide por storage local |

---

## Matriz de trazabilidad (ítem → fase → verificación)

| # | Ítem | F0 | F1 | F2 | F3 | F4 |
|---|---|---|---|---|---|---|
| 1 | Ocultar API keys | ● | | | | ● (auditoría build) |
| 2 | Eliminar secretos de Git | ● | | | | |
| 3 | Key pública para DB | ● | | | | |
| 4 | Row-Level Security | ● (RLS activada) | ● | ● | ● | ● (tests cross-customer) |
| 5 | Encriptar datos sensibles | ● (tokens) | | ● (Fernet phone/email) | | |
| 6 | Forzar la autenticación | ● | ● | ● | ● | |
| 7 | Restringir acceso a registros | ● (convención) | ● | ● | ● | ● (matriz IDOR) |
| 8 | Bloquear manipulación de campos | ● (convención) | ● | ● | ● | |
| 9 | Proteger Session cookies | ● | | | | ● (verificación) |
| 10 | Hashear contraseñas | ● (tokens hash; decisión sin password) | | | | |
| 11 | Rate limiting | ● (auth) | | ● (import) | | ● (todas escrituras) |
| 12 | Protección contra bots | ● (hCaptcha + GIS nonce/CSRF) | | | ● (webhook firma) | ● (docs cerrados) |
| 13 | Parametrizar queries | ● | ● | ● | ● | |
| 14 | Validar inputs | ● | ● | ● | ● | |
| 15 | Sanitizar contenido | | | ● | ● (PDF/WhatsApp) | |
| 16 | Restringir archivos | | | | ● (PDF firmado) | ● (edge) |
| 17 | Devolver datos necesarios | ● (convención) | ● | ● | ● (PDF/WhatsApp) | |
| 18 | Security headers | ● | | | | ● (verificación) |
| 19 | Forzar HTTPS | ● | | | | ● (verificación) |
| 20 | Escanear dependencias | ● (desde 1er PR) | ● | ● | ● | ● (política) |

## Checklist de conformidad (20/20)

- [x] 1. Ocultar API keys — §1 (build scan en CI, allow-list de `VITE_*`)
- [x] 2. Eliminar secretos de Git — §2 (gitleaks pre-commit + CI + runbook)
- [x] 3. Key pública para DB — §3 (red interna, usuario dedicado, sin puerto expuesto)
- [x] 4. Row-Level Security — §4 (RLS por rol + `set_config`, tests cross-customer)
- [x] 5. Encriptar datos sensibles — §5 (Fernet campo, tokens solo hash)
- [x] 6. Forzar la autenticación — §6 (default auth, allow-list de 9)
- [x] 7. Restringir el acceso a registros — §7 (repo + RLS, 404 anti-sondeo)
- [x] 8. Bloquear manipulación de campos — §8 (extra=forbid, campos computados server-only)
- [x] 9. Proteger Session cookies — §9 (HttpOnly/Secure/SameSite=Strict, TTL corto + rotación)
- [x] 10. Hashear contraseñas — §10 (sin passwords en v1; tokens ≥256 bits como hash; argon2id de futuro)
- [x] 11. Rate limiting — §11 (slowapi, tabla de límites, 429 + Retry-After)
- [x] 12. Protección contra bots — §12 (hCaptcha, honeypot, GIS nonce + login-CSRF, firma de webhook, docs cerrados)
- [x] 13. Parametrizar queries — §13 (SQLAlchemy bind params, regla CI)
- [x] 14. Validar inputs — §14 (Pydantic v2: allow-lists, longitudes, bordes)
- [x] 15. Sanitizar contenido — §15 (texto inerte: React/ReportLab/WhatsApp, test XSS)
- [x] 16. Restringir archivos — §16 (sin uploads v1 salvo imagen de producto P12: admin-only, magic bytes, ≤5 MB; PDF solo URL firmada)
- [x] 17. Devolver datos necesarios — §17 (schemas Response explícitos; costos solo al tenant)
- [ ] 18. Security headers — §18 (web en OpenShip: HSTS/nosniff/DENY/Referrer/Permissions; faltan CSP y headers de la API, US-SEC-18)
- [x] 19. Forzar HTTPS — §19 (TLS automático, 301, HSTS preload)
- [x] 20. Escanear dependencias — §20 (pip-audit + pnpm audit + Dependabot, fail on high)
