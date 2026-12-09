# Derivar el estado "pending" de la cuenta de negocio desde business_applications.status

- Estado: Aceptada
- Decidida: 2026-12-06
- Decisor: Gaspar Spalla (product owner); Hermes (implementación)

## Contexto

Un customer nuevo que elige vender completa una solicitud de negocio (datos
del representante) que un admin debe aprobar manualmente. Hasta la aprobación,
la cuenta no debe operar como negocio. Había que decidir dónde vive el estado
"pending" de esa cuenta. La tabla `business_applications` (migration 0025) ya
existe para llevar la solicitud y su decisión.

## Decisión

El estado de la cuenta se **deriva** de `business_applications.status`:

- Solicitud `pending` o `rejected` → la cuenta está "pendiente" (el usuario
  sigue siendo `CUSTOMER`, autenticado, con derechos de customer).
- La aprobación es la única transición que promueve el rol del usuario a
  `NEGOCIO`. Corre en una sola transacción: estado de la aplicación + rol del
  usuario (use case `DecideBusinessApplication`).

No se agrega columna `status` a `users`. `/auth/me` expone el valor derivado
como `business_application_status: str | None`.

## Consecuencias

- + Un solo source of truth (la solicitud); sin estado duplicado ni desincronizado
  en `users`.
- + `reject` deja al usuario intacto (rol CUSTOMER, sin datos a mitad de camino).
- − La lógica de autorización conoce `business_applications` (no solo `users`).
- − El gating del frontend lee el estado de `/auth/me`; no es legible desde
  `users` directamente.
- − Difícil de revertir: cambia el contrato de `/auth/me` y el flujo de
  post-login.
