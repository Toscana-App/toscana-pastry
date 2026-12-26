# Fortaleza de contraseñas — zxcvbn (validación en creación de password)

Estado: **spec aprobada; implementación pendiente** (T1 en espera de aprobación de dep backend; ver D4).
Ramas vinculadas: `feature/auth-email-password` (PR #1 backend, GS-05) y su frente frontend (PR #2, GS-06).

Objetivo: garantizar contraseñas seguras y robustas en la **creación** de password (registro + reset) con zxcvbn, en dos capas: gate de UX en el cliente con `@zxcvbn-ts` (core + language-common + language-es-es, feedback en español) y gate de seguridad autoritativo en el servidor con `zxcvbn` (Python, misma escala 0-4).

Branch: `feature/auth-email-password` (backend) / PR frontend (UI). Runners: `uv run pytest -q` / `npm test`.
Capas: backend + frontend. Esfuerzo: M (S + S).

## Historia

COMO clienta que crea mi cuenta
QUIERO saber en tiempo real si mi contraseña es segura o débil y poder mejorarla antes de enviarla
PARA no quedarme con una contraseña adivinable que ponga en riesgo mi cuenta y mis pedidos.

## Fuente de verdad

- Petición de Gaspar (2026-12-16): validación de creación de contraseña segura con `@zxcvbn-ts/core` + `@zxcvbn-ts/language-es-es`.
- `docs/specs/p01_auth.md` RF-P1-19 (política 8..72, sin composición) → esta spec la **refina** (supera "sin reglas de composición" por scoring realista; la longitud sigue vigente).
- Docs oficiales de zxcvbn-ts (getting started + best practices): `ZxcvbnFactory(options)`; `@zxcvbn-ts/language-common` **obligatorio** (passwords comunes, diceware, grafos de teclado); `check(password, userInputs)`; feedback en español vía `translations: zxcvbnEsPackage.translations`; lazy-load de dictionaries en browser; debounce al tipear; `useLevenshteinDistance: true`.
- Código existente: `validate_password` en `backend/src/domain/auth/passwords.py` (8..72); use cases `RegisterUser`/`ResetPassword`; forms `/registro` + `/recuperar` del PR frontend (zod + Chakra 3 + react-hook-form).

## Decisiones

- **D1. Dos capas; el cliente es SIEMPRE más estricto que el servidor.**
  - **Cliente** (gate de UX, bloquea el submit): `score >= 3` (escala 0-4).
  - **Servidor** (gate autoritativo, no se puede eludir): `score >= 2` + longitud 8..72.
  - Justificación: `language-es-es` agrega un diccionario propio (palabras y nombres en español) sobre `language-common`; el puerto Python no tiene ese diccionario ⇒ en casos comparables `score(cliente) <= score(servidor)`. Toda password que pasa el cliente (≥3) pasa necesariamente el servidor (≥2): **no existe el caso "pasó el meter y el servidor la rechaza"**. Llamadas directas a la API (sin cliente) quedan sujetas al piso 2.
- **D2. Solo en creación**: `POST /auth/register` y `POST /auth/reset-password` (`new_password`). **Nunca en `/auth/login`**: allí el check no agrega seguridad (ya hay argon2 + timing igualado contra `DUMMY_HASH` + límite de fuerza bruta) y suma costo por intento.
- **D3. Contexto de identidad (`userInputs`)**: `[email, first_name]` (first_name si se provee) — una password construida con los datos propios del usuario (ej. `gaspar@toscana.pa 2026`) se penaliza como patrón. El factory frontend además agrega palabras de la app al dictionary: `userInputs: ['Pastelería Toscana', 'toscana']` (penaliza passwords derivados de la marca).
- **D4. Dependencias.**
  - Frontend: `@zxcvbn-ts/core` + `@zxcvbn-ts/language-es-es` (aprobado por Gaspar) + **`@zxcvbn-ts/language-common`** (peer obligatorio: passwords comunes, diceware, grafos de teclado) — implícito en la aprobación.
  - Backend: **`zxcvbn` (PyPI)** — puerto Python con la misma escala 0-4 y parámetro `user_inputs`. **Pendiente aprobación de Gaspar** (regla: sin deps nuevas sin aprobación). Verificar en T1 versión y API actual. Si se rechaza → fallback: servidor = 8..72 + lista top-10k de passwords comunes (más débil; no recomendado).
- **D5. UI frontend (PR #2)**: componente `PasswordStrengthMeter` (Chakra 3; props/recipes vía MCP chakra-ui) en `/registro` y `/recuperar`:
  - Barra de 5 segmentos (score 0-4), etiquetas *Muy débil / Débil / Regular / Buena / Fuerte*, colores rojo → naranja → ámbar → verde.
  - Muestra `feedback.warning` + hasta 2 `feedback.suggestions` (en español, por `translations` de language-es-es). Feedback existe solo para score 0-2; 3-4 = sin advertencia.
  - Meter visible solo tras el primer carácter; factory **lazy** (los dictionaries son grandes → dynamic import al primer focus) y checks **debounced 300 ms** mientras se tipea.
  - `useLevenshteinDistance: true` (penaliza mutaciones tipo `p4ssw0rd!`).
  - Bloqueo del submit con regla zod (score < 3 → error con el warning en español).
  - a11y: contenedor de feedback `aria-live="polite"`; barra `role="progressbar"` + `aria-valuenow`.
- **D6. Contrato del servidor**: rechazo = **422**, evaluado **antes** que el check de email duplicado (password débil con email desconocido → mismo 422 ⇒ no se agrega fuga de existencia):
  `{"code": "password_too_weak", "message": "La contraseña es demasiado débil para una cuenta segura.", "suggestions": ["..."]}`
  (`suggestions` = feedback de zxcvbn en inglés, informativo para clientes de API; la UI web usa su propio feedback en español y las ignora). El check de longitud (8..72) corre primero: 7/73 chars → 422 de longitud existente; zxcvbn solo evalúa dentro de rango.
- **D7. Seguridad y privacidad.**
  - Nunca loguear la password, los matches ni los crack times (regla del DoD del ODD de auth).
  - Resultado del servidor stateless (no se persiste nada del scoring).
  - Login intocado (timing igualado inalterado). Costo: +1..5 ms por creación.
  - **Pwned matcher (`@zxcvbn-ts/matcher-pwned`, HIBP k-anonymity) fuera de scope v1** (mejora opcional futura; requiere `checkAsync`).
- **D8. Sin migración ni cambio de schema**: política pura en dominio (`domain/auth/passwords.py`) + wiring en use cases/API.

## Specs (fan-out)

- `docs/specs/p01_auth.md`: RF-P1-19 extendida con la política de dos capas — actualizada.
- `docs/specs/security.md`: sin cambios (hashing §10 no toca; la fortaleza es política de auth, vive en p01).
- `odd/tasks/auth-email-password.md`: cross-reference en D2 — actualizado.

## Tasks

[{"ID":"T0","Capa":"docs","Qué":"ODD + RF-P1-19 + cross-refs + kanvas notes","Archivos":"`odd/tasks/password-strength-zxcvbn.md`, `docs/specs/p01_auth.md`, `odd/tasks/auth-email-password.md`, `kanvas.json`","Depende de":"—","Criterio de aceptación":"Specs consistentes con las Decisiones","Estado":"done"},{"ID":"T1","Capa":"backend","Qué":"Dep `zxcvbn` (PyPI) + `uv lock` — **pendiente aprobación Gaspar**","Archivos":"`backend/pyproject.toml`, `uv.lock`","Depende de":"T0","Criterio de aceptación":"`uv sync --frozen` verde; versión y API (`user_inputs`) verificadas","Estado":"pending"},{"ID":"T2","Capa":"backend","Qué":"`validate_password_strength(password, user_inputs)` en dominio (pure: zxcvbn score ≥ 2, 8..72, suggestions, mensajes es)","Archivos":"`backend/src/domain/auth/passwords.py`","Depende de":"T1","Criterio de aceptación":"Unit: tabla de casos (débil, derivada de marca, derivada del email, fuerte) + interacción con `validate_password`","Estado":"pending"},{"ID":"T3","Capa":"backend","Qué":"Wiring en register + reset (antes del check de email duplicado) + tests de integración","Archivos":"`domain/use_cases/register_user.py`, `reset_password.py`, `api/v1/auth/router.py`, `tests/integration/api/*`","Depende de":"T2","Criterio de aceptación":"422 `password_too_weak` + suggestions; sin fuga de existencia; `uv run pytest -q` verde","Estado":"pending"},{"ID":"T4","Capa":"frontend (PR #2)","Qué":"Factory `zxcvbn.ts` (core+common+es, lazy) + `PasswordStrengthMeter` + forms `/registro` y `/recuperar` (bloqueo score < 3)","Archivos":"`frontend/src/lib/zxcvbn.ts`, `frontend/src/components/auth/password-strength-meter.tsx`, forms de auth","Depende de":"T3","Criterio de aceptación":"Meter en vivo con feedback ES, debounce 300 ms, submit bloqueado, tests componente verdes","Estado":"pending"}]

## DoD

- [ ] TDD por tarea; `uv run pytest -q` verde.
- [ ] Sin password ni resultado zxcvbn en logs.
- [ ] Contrato 422 (code + message + suggestions) probado en register y reset.
- [ ] Frontend: meter a11y (aria-live) y lazy-load verificados (dictionaries fuera del bundle inicial).
- [ ] Log actualizado + kanvas notes.

## Dependencias

- PR #1 (backend, GS-05): T1-T3 viajan en esa rama.
- PR #2 (frontend, GS-06): T4.
- `zxcvbn` (PyPI) pendiente de aprobación; si Gaspar la rechaza, aplica el fallback de D4 y el piso del servidor degrada a "8..72 + top-10k comunes".

## Log

- 2026-12-16: spec creada por petición de Gaspar (zxcvbn-ts core + language-es-es). API verificada contra docs oficiales de zxcvbn-ts: `ZxcvbnFactory(options)`, `language-common` obligatorio, feedback en español vía `translations`, `userInputs` para datos del usuario, lazy-load + debounce como best practice.
