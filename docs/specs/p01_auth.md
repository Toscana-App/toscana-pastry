# P1 — Auth / Crear cuenta
Módulo: `web/modules/auth` · Rutas: `/login` (login email+password / Google), `/registro` (alta email+password), `/recuperar` (recuperación y reset), `/onboarding/tenant` (configurar negocio) · Fase: **0**

## Contexto
La usuaria paga fuera de la app y recibe un email con un link de creación de cuenta (flujo verificado en el FAQ del producto original). Primera sesión = alta de cuenta + configuración mínima del negocio.

## User story
> Como **repostera que acaba de comprar**, quiero **crear mi cuenta con el link del email sin recordar contraseñas**, para **empezar a configurar mi negocio en menos de 5 minutos**.

**Criterios de aceptación**
- [ ] Con el link del email: creo cuenta sin contraseña (magic link de un solo uso).
- [ ] Sin link: puedo iniciar sesión escribiendo mi email (me llega un nuevo magic link).
- [ ] Si el tenant no existe: me guío por onboarding de 3 campos (nombre del negocio, moneda, ciudad) y sigo a la home vacía.
- [ ] Si ya tengo sesión: el magic link me lleva directo a la home (no duplica cuenta).
- [ ] Al cerrar sesión, la sesión queda invalidada en todos los dispositivos.

## Casos de uso
| UC | Actor | Flujo principal |
|---|---|---|
| UC-01 Crear cuenta por compra | Compradora | Click link → canjea token → cuenta creada → onboarding tenant |
| UC-02 Ingresar por email | Usuaria | Escribe email → recibe link (15 min) → click → sesión |
| UC-03 Configurar negocio | Usuaria | Onboarding: nombre, moneda, ciudad → tenant creado |
| UC-04 Reenviar link | Usuaria | "No te llegó el link" → reenvía (máx. 3/hora) |
| UC-05 Cerrar sesión | Usuaria | Avatar → cerrar sesión → invalida tokens |
| UC-06 Entrar con Google | Usuaria existente | Botón Google → consentimiento → sesión (sin email ni contraseña) |
| UC-07 Enlazar Google | Usuaria existente | Primer login con Google → email coincide con su cuenta → re-autentica su cuenta local (sesión activa) + token Google verificado + match de email en servidor → enlazado |
| UC-08 Registrarse con email y contraseña | Nueva usuaria | Form en `/registro` (email, password ≥8, nombre) → cuenta creada con rol customer → sesión |
| UC-09 Ingresar con email y contraseña | Usuaria existente | Form en `/login` (email + password) → verificación argon2id → sesión |
| UC-10 Recuperar contraseña | Usuaria existente | "¿Olvidaste tu contraseña?" → email → link por email (1 h, un solo uso) → form de nuevo password → sesiones previas invalidadas |

## Requerimientos funcionales
- **RF-P1-01**: Magic link: token de un solo uso, TTL 15 min, enviado por email transaccional. (UC-01/02)
- **RF-P1-02**: Token de compra (del link de entrega) canjeable una sola vez → crea user+tenant. (UC-01)
- **RF-P1-03**: Sesión: JWT en cookie `httpOnly; Secure; SameSite=Strict`, refresh automático, logout invalida. (UC-05)
- **RF-P1-04**: Un email = una cuenta (validación de email real: doble opt-in opcional). (UC-01)
- **RF-P1-05**: Onboarding de tenant: nombre (requerido), moneda (default ARS), ciudad. (UC-03)
- **RF-P1-06**: Rate limit: 3 magic links/hora por email, 10 intentos de verify/ip. (UC-04)
- **RF-P1-07**: Reescritura de rutas: si autenticada, `/auth` → `/`.
- **RF-P1-08**: Login Google vía flujo GIS **ID token** (no authorization-code): solo resuelve "¿quién es?". Sin redirect URI y **sin client secret en la app** (UC-06).
- **RF-P1-09**: Identidad en `sub` (guardado como `google_id`), nunca en email. Nonce emitido por el servidor por cada render, de un solo uso, atado a cookie pre-auth (anti-replay) (UC-06).
- **RF-P1-10**: Exigir `email_verified=true`. **Enlace solo tras re-autenticar la cuenta local**: `POST /auth/google/link` exige sesión activa de la cuenta local + ID token Google verificado (mismo flujo nonce/CSRF de sign-in) + match de email (case-insensitive) validado en el servidor; idempotente si ya está enlazado al mismo `google_id`; 409 si alguna de las dos cuentas ya está enlazada a otra. Nunca auto-link por `email_verified` solo (UC-07).
- **RF-P1-11**: Google **no crea cuentas** (el registro es gated por compra). Sin cuenta → estado "revisá tu email de compra", nunca alta automática (UC-06).
- **RF-P1-12**: `GOOGLE_CLIENT_ID` público (env, inyectado server-side, única fuente de verdad). Si está vacío → botón oculto + respuesta "no configurado" (UC-06).
- **RF-P1-13**: En todo entorno (dev y prod), la creación de sesión es solo vía ID token Google verificado o email+password (RF-P1-15). El bootstrap `POST /auth/login` con solo email (sin credencial) se eliminó en US-SEC-01 (P3: borrar sin flag): sin password responde 422 y no crea cuenta ni sesión. Los tests crean la sesión con `tests/session_support.py::login_as` y el e2e con `start_session` sobre su base.
- **RF-P1-14**: Registro público por email+password: `POST /auth/register` crea cuenta con rol **customer** (negocio/admin solo a nivel de datos), sin tenant ni onboarding. Email ya registrado → 400 `email_already_registered` (única vía que revela existencia; login y recovery son genéricos). (UC-08)
- **RF-P1-15**: Login por contraseña: `POST /auth/login` con `{email, password}` verifica **argon2id** (argon2-cffi, salt por usuario, tiempo constante, rehash transparente). El campo `password` es obligatorio: sin password, 422 (RF-P1-13). 401 genérico para email inexistente / password mal / cuenta sin password (solo-Google); email inexistente verifica contra hash dummy para igualar timing. Fuerza bruta: 5 fallos / 5 min por email+IP (429 + `Retry-After`). (UC-09)
- **RF-P1-16**: Recuperación: `POST /auth/password-recovery` responde **202 genérico siempre** (anti-enumeración). Token `secrets.token_urlsafe(32)`, almacenado **solo como hash SHA-256** (security §5), TTL 1 h, un solo uso. Link por email transaccional (Resend): `{PUBLIC_APP_URL}/recuperar?token=*** La respuesta sale antes del envío: el trabajo (buscar usuario, crear token, enviar) corre en `BackgroundTasks` con sesión propia, para que el tiempo no distinga cuentas. Orden: crear token nuevo → enviar → revocar los anteriores solo si el envío salió bien; si Resend falla, el link anterior sigue sirviendo y el fallo se registra sin datos personales. Mail sin configurar → 503 `mail_not_configured` (estado global, idéntico para cualquier email, decidido antes de tocar la BD). (UC-10, F4)
- **RF-P1-17**: Reset: `POST /auth/reset-password` con token válido → nuevo hash + **revocación de todas las sesiones activas** del user y de sus demás links de recuperación vigentes. Token inválido/expirado/usado → 400 `invalid_token` genérico. (UC-10, F4)
- **RF-P1-18**: ~~Anti-fuerza bruta: 5 fallos de login por email+IP en 5 min → 429 + `Retry-After`; suma al límite global 30/120 s por IP de `/auth/*`.~~ (UC-09) — **reemplazado por RF-P1-20** (2026-12, `odd/tasks/login-email-password.md`). El límite global de `/auth/*` también se sacó: ahora hay 30/h por IP en `/auth/login` (US-SEC-04).
- **RF-P1-19**: Política de password: 8..72 caracteres + fortaleza realista con **zxcvbn en dos capas** (spec `odd/tasks/password-strength-zxcvbn.md`): el cliente (`@zxcvbn-ts` core+common+language-es-es) exige score ≥ 3 con feedback en español; el servidor (autoritativo, `zxcvbn` Python) exige score ≥ 2 con `user_inputs=[email, first_name]` ⇒ 422 `{code: password_too_weak, suggestions}`. El cliente es siempre más estricto que el servidor (no hay rechazo posterior al meter). Solo en creación (register/reset), nunca en login. (UC-08/10)
- **RF-P1-20**: Lockout por fuerza bruta: 10 verificaciones fallidas de `POST /auth/login` dentro de 1 h → bloqueo por 3600 s. Hay un cupo por **email normalizado** (`normalize_email`: `strip`+`lower`) que comparten todos los clientes desconocidos, sin importar la IP, y un cupo aparte por navegador de confianza (RF-P1-24). Chequear y contar es un solo paso sin `await` en el medio: los intentos en vuelo ocupan cupo, así pedidos simultáneos no prueban más de 10 contraseñas. Éxito de login resetea ese cupo; expiración implícita (comparación por request, sin cron); un bloqueo no se extiende con fallos que ya estaban en vuelo. La 10.ª fallida ya responde 429. Cuentan los fallos por email+password (incluida cuenta solo-Google); no cuentan el bootstrap dev (sin password) ni `/auth/google/signin`. (UC-09)
- **RF-P1-21**: Contrato 429 de lockout: `detail: "Demasiados intentos fallidos. Tu cuenta quedó bloqueada temporalmente."` + header `Retry-After` en segundos restantes exactos. El 429 del límite global 30/120 s por IP de `/auth/*` **también emite `Retry-After`**. (UC-09)
- **RF-P1-22**: UI de login: form email+contraseña en `/login` en **todos los ambientes**, bajo el botón Google en la card existente; hint genérico idéntico "Email o contraseña incorrectos." ante 401; ante 429: countdown mm:ss + botón deshabilitado; 200 → post-login por rol. (UC-09)
- **RF-P1-23**: Configuración del lockout: `LOGIN_MAX_FAILURES` (10), `LOGIN_LOCKOUT_SECONDS` (3600, también ventana de fallos), `LOGIN_LOCKOUT_MAX_ENTRIES` (10 000) y `LOGIN_DEVICE_TRUST_DAYS` (90) en settings, env-overridable. (UC-09)
- **RF-P1-24**: Navegador de confianza: login o reset exitoso setea la cookie `login_device` (JWT firmado con `SECRET_KEY`: HMAC del email y del hash de contraseña vigente, id aleatorio, vence en 90 días; cambiar la contraseña invalida todas las cookies emitidas antes; HttpOnly, Secure, SameSite=Strict, path `/api/v1/auth`; no se borra en logout). Un login que trae una cookie válida para ese email cuenta en su propio cupo, así los fallos de un atacante desde otro lado no bloquean al dueño en su navegador (OWASP device cookies). (UC-09)
- **RF-P1-25**: Reset exitoso (`POST /auth/reset-password`) borra todos los bloqueos de ese email: el usuario entra con la contraseña nueva sin esperar. (UC-10)

## Requerimientos no funcionales
- **RNF-P1-01**: El email llega en < 2 min (proveedor transaccional con SLA).
- **RNF-P1-02**: Tiempo total click→dentro de la app < 30 s (sin pasos intermedios).
- **RNF-P1-03**: Cero datos de sesión en localStorage (solo cookies httpOnly).
- **RNF-P1-04**: WCAG AA: labels visibles, focus visible, contraste del link en email verificable (email plano, sin layout HTML pesado).
- **RNF-P1-05**: Mobile-first: el 100% del flujo funciona a 375px con targets ≥ 44px.
- **RNF-P1-06**: Login-CSRF en el endpoint Google: solo same-origin (`Sec-Fetch-Site`), fail-closed, decidido **antes** de verificar el token.
- **RNF-P1-07**: El ID token de Google se verifica una vez (JWKS, `aud`, `iss`, `exp`) y nunca se almacena ni se loguea.
- **RNF-P1-08**: CSP permite `accounts.google.com` (script-src, connect-src, frame-src); el script GSI se carga desde Google (nunca vendored).
- **RNF-P1-09**: Rendimiento del lockout: el chequeo agrega < 1 ms al login (estado in-memory, cero round-trips a DB adicionales).
- **RNF-P1-10**: Memoria acotada: se borran las entradas vencidas, inactivas o con éxito, y al llegar a `LOGIN_LOCKOUT_MAX_ENTRIES` se desaloja la menos usada que no esté bloqueada ni con intentos en vuelo; si todas lo están, las claves nuevas sin cookie de confianza reciben 429 (un aluvión de emails al azar no puede borrar un bloqueo activo). Multi-worker: el estado del lockout vive en memoria **por proceso** (válido hoy: deploy single-worker, uvicorn default). Con N workers el límite efectivo sería 10×N y los lockouts no se comparten; escalar exige persistencia (tabla o Redis) — deuda declarada en `odd/tasks/login-email-password.md` (D8), fuera de este PR.
- **RNF-P1-11**: Reloj: `locked_until` en UTC; comparación por request, sin cron ni limpieza aparte.
- **RNF-P1-12**: Normalización: `domain/auth/emails.normalize_email()` (`strip` + `lower`) es la única normalización de email: registro, login, recuperación, Google, enlace y lockout (la FE usa `toLowerCase`). No `casefold`: convierte "ß" en "ss" y una cuenta guardada con "ß" no podría entrar nunca.
- **RNF-P1-13**: Observabilidad: `logger.warning` al iniciar lockout y en cada 429 por lockout (email + IP + segundos restantes); nunca password, hash ni token.
- **RNF-P1-14**: FE: el countdown del lockout sobrevive a reload de página (persistencia en `sessionStorage` por email; nunca `localStorage` — RNF-P1-03); un nuevo 429 reinicia el countdown con `Retry-After` (el servidor es la fuente de verdad).
- **RNF-P1-15**: Compatibilidad: sin cambios de contrato API fuera de los 429 descritos; el límite global 30/120 s por IP se conserva; el limitador 5/300 s por email+IP se elimina.

## Tareas
- [ ] API: `POST /auth/magic-link` (email) + `POST /auth/verify` (token)
- [ ] API: `POST /auth/purchase/redeem` (token de compra, idempotente)
- [ ] API: `POST /auth/logout`, `GET /me`
- [x] API: `GET /auth/google/nonce` + `POST /auth/google/signin` (GIS ID token)
- [x] API: `POST /auth/google/link` (enlace autenticado: sesión activa + token verificado + match de email en servidor; idempotente, 409 si ya enlazada)
- [x] API: `POST /auth/login` — email+password (RF-P1-15); sin password = 422 en todo entorno (RF-P1-13, US-SEC-01)
- [x] API: `POST /auth/register` (registro público, rol customer, 201 + sesión)
- [x] API: `POST /auth/login` con email+password (argon2id, 401 genérico, timing igualado, fuerza bruta por email+IP)
- [x] API: `POST /auth/password-recovery` (202 genérico, token SHA-256 1 h, mail Resend, 503 si mail sin configurar)
- [x] API: `POST /auth/reset-password` (token single-use, nuevo hash, revoca sesiones)
- [ ] API: lockout de cuenta en login — 10 fallos por email → 1 h (estado in-memory, reemplaza 5/300 s por email+IP; 429 + `Retry-After`; RF-P1-20/21)
- [ ] Web: form email+password en `/login` (todos los ambientes) + hint genérico + countdown de lockout (RF-P1-22, RNF-P1-14)
- [x] Data: `users.password_hash` (migración 0030) + tabla `password_reset_tokens` (fuera de RLS, como `users`/`refresh_tokens`)
- [ ] Data: `users.google_id` (única) + tabla `google_nonces` (nonce, expires_at, consumed_at)
- [ ] Data: `magic_tokens.purpose += 'google_link'` (bind account + google_id) — diferido: el enlace autenticado ya cubre UC-07; la variante magic link espera la decisión de infra de email
- [ ] Web: botón GSI con nonce del servidor, retry de render (20×150 ms) y `disableAutoSelect()` en logout
- [x] Web: estado de enlace (409 `link_pending`) → re-autenticación local → `POST /auth/google/link` → enlace completado
- [x] Web: formulario de email de desarrollo (solo `NODE_ENV !== "production"`) → `POST /auth/login`: re-autenticación local manual para el flujo de enlace (RF-P1-13)
- [x] Tests: verificación de ID token (aud/exp/iss/nonce), replay = 401, link sin re-auth = rechaza, sin cuenta = estado no_account
- [ ] API: `POST /tenant` (onboarding) + `PUT /tenant`
- [ ] Domain: entidad `user`, `tenant`; regla de canje único de token de compra
- [ ] Data: tabla `magic_tokens` (token_hash, email, purpose, expires_at, consumed_at), índice por email
- [ ] Web: formulario de email (zod: formato), botón con estado de carga
- [ ] Web: página de verificación con estados (enviado / esperando / link inválido / expirado)
- [ ] Web: wizard de onboarding de tenant (3 campos, validación inline)
- [ ] Web: guard de rutas (no autenticada → `/auth`; autenticada → `/`)
- [ ] Email: plantillas (nuevo link, link de compra) — texto plano + HTML simple
- [ ] Tests: pytest del canje de token (doble canje = 409), rate limits; Vitest del flujo de verificación
- [ ] GA4: evento `signup_completed`

## UI (Chakra v3 + DESIGN.md)
- Componentes: `Field.Root` (email, password), `Button` primary (gradient blue-400→500, única acción: "Entrar"), `Text` secundario, `Tabs` no aplica.
- Botón Google (GSI, secondary, bajo el CTA primary): se renderiza con nonce del servidor + retry; si `GOOGLE_CLIENT_ID` vacío no se renderiza (degradación honesta).
- Pantalla de login = una sola tarjeta centrada: logo, "Tu negocio, más simple.", form **email + password** (zod: email válido, password presente) + CTA "Entrar" + "¿Olvidaste tu contraseña?" (link → `/recuperar`) + botón Google (secondary). El primary sigue siendo el CTA único de acción; Google es la vía alternativa de identidad.
- `/registro` = misma tarjeta: email, password (≥8, con `type=password` y `show/hide`), nombre (opcional), CTA "Crear cuenta" + link "¿Ya tenés cuenta? Entrá" → `/login`.
- `/recuperar` = misma tarjeta, dos estados por query param: sin token → form de email + CTA "Enviar link" → estado "si el email está registrado te mandamos un link" (nunca confirma existencia); con `?token=` → form de nuevo password (zod: ≥8, confirmation) + CTA "Restablecer" → confirmación "password actualizado, ingresá".
- Estados de error: `Alert.Root` danger inline bajo el input, `aria-describedby`. Ante 401 de login: hint genérico "Email o contraseña incorrectos." (idéntico para toda causa, anti-enumeración). Ante 429: alerta "Demasiados intentos fallidos. Volvé a intentar en {mm:ss}" + CTA deshabilitado; el countdown sobrevive a reload (`sessionStorage` por email).
- Tokens: fondo `paper-50`, surface para tarjeta (outline 1px, radius 6px, sin shadow), texto `fg` / `fg-muted` (corregido a `#6F6F6F`).
