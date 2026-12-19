# US-BAJA-05 — Documentación de la eliminación de cuenta

Objetivo: que specs, seguridad y textos legales digan lo mismo que el código: endpoints nuevos, permisos, RLS, rate limits y el plazo de 5 días hábiles en lugar de los 30 días que prometen hoy la política de privacidad y los términos.
Branch: sugerida `docs/us-baja-05-documentacion`, sobre `main`. Puede ir en el mismo ciclo que US-BAJA-04; los textos legales tienen que estar en `main` antes de que la baja salga a producción. Delivery: ask-on-risk. Runner: revisión de diffs (solo Markdown).
Capas: docs. Esfuerzo: S.

## Historia

COMO dueño de Toscana
QUIERO que la documentación y los textos legales describan la baja tal como funciona
PARA no prometer plazos que no cumplimos y que quien mantenga el código sepa qué endpoints y permisos existen.

## Fuente de verdad

- **Arquitectura:** https://claude.ai/artifact/AaKC3FDixoCFJ2q3MLXeTg (secciones 5, 7 "Supuestos legales", 8 y 14 "US-BAJA-04").
- US de producto: https://claude.ai/artifact/SfYu8NPwwouC2kBWreD9yX (Definition of Done: "Política de privacidad actualizada con el plazo y el botón en lugar de 'escribinos a [EMAIL]' (texto que define Gaspar)").
- Decisión de Gaspar (2026-12-19, vía principal-engineer): plazo de 5 días hábiles; esta US corrige la política de privacidad (línea 29) y los términos (§9), que dicen 30 días, y la política que promete 10 días hábiles para los derechos.
- Archivos verificados en `main` (2d9243d):
  - `docs/specs/legal_privacy_policy.md:29`: "eliminamos tus datos en un plazo de 30 días"; "Tus derechos": "escribinos a [EMAIL]. Respondemos dentro de 10 días hábiles".
  - `docs/specs/legal_terms_and_conditions.md:63-68` (§9 "Cierre de cuenta"): "Escribinos a [EMAIL]" y "Eliminamos tus datos en 30 días".
  - `docs/specs/api_endpoints.md`: "Auth (P1)" (línea 84), "Rate limiting por endpoint" (línea 40), "Leads" (línea 344).
  - `docs/specs/security.md`: §4 RLS (línea 40), §11 Rate limiting (línea 108), "RBAC — matriz de roles por endpoint" (línea 221).
  - `docs/specs/p01_auth.md`: login y recuperación de contraseña.
  - `PREGUNTAS.md`: registro de decisiones.
- Supuesto legal de la arquitectura (no es asesoramiento legal): Ley 25.326 art. 16 da 5 días hábiles para suprimir y permite conservar lo que una ley obliga a guardar.

## Specs

- S1. `api_endpoints.md`: las seis rutas nuevas (preview, solicitud, restore, listado admin, completar, posponer) con rol, códigos de respuesta y `code` donde aplica; en Auth, el 409 `deletion_pending` de `/auth/login` y `/auth/google/signin` y la cookie `account_restore`; rate limits nuevos en la tabla.
- S2. `security.md`: §4 las tablas `account_deletion_requests` y `account_deletion_events` con política dueño + admin; §9 la cookie `account_restore`; §11 los límites de solicitud y restore (3/h); matriz RBAC con las rutas nuevas; chequeo de `users.status` en `get_current_user` y `/auth/refresh`.
- S3. Política de privacidad: "Cuánto los guardamos" con 5 días hábiles desde la solicitud y el botón "Eliminar mi cuenta" en Mi cuenta; qué se conserva (pedidos, facturas y comprobantes de pago sin datos personales; backups hasta 90 días); "Tus derechos" alineado con el plazo de supresión. Texto: el propuesto en PB2, aprobado por Gaspar el 2026-12-19; antes del merge lo revisa quien lo asesore en lo legal.
- S4. Términos §9: cerrar la cuenta desde "Eliminar mi cuenta" en Mi cuenta, sin escribir a un mail; 5 días hábiles; recuperación durante el plazo de gracia.
- S5. `p01_auth.md`: caso de uso de login con baja pendiente (pantalla 3b) y de recuperación.
- S6. `PREGUNTAS.md`: una entrada cerrada por decisión con D2-D8, D10-D14, ADR 0004 y PB1-PB4, con fecha y fuente.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | docs | Endpoints (S1) | `docs/specs/api_endpoints.md` | US-BAJA-02, 03, 04 (contratos finales) | Cada ruta nueva figura con método, ruta, rol, respuestas y rate limit, igual que en el código mergeado | pending |
| T2 | docs | Seguridad (S2) | `docs/specs/security.md` | US-BAJA-01..04 | §4, §9, §11 y la matriz RBAC listan las piezas nuevas; la matriz coincide con `test_admin_rbac_matrix.py` | pending |
| T3 | docs | Política de privacidad (S3) | `docs/specs/legal_privacy_policy.md` | — | Ya no dice "30 días"; "Cuánto los guardamos" usa el texto aprobado de PB2; "Tus derechos" deja el mail para ver, corregir u oponerse y manda la eliminación a Mi cuenta con 5 días hábiles; sin prometer borrado total | pending |
| T4 | docs | Términos §9 (S4) | `docs/specs/legal_terms_and_conditions.md` | — | §9 sin "Escribinos a [EMAIL]" para cerrar la cuenta y sin "30 días"; coherente con la política | pending |
| T5 | docs | Spec de auth (S5) | `docs/specs/p01_auth.md` | US-BAJA-03 | Caso de uso nuevo con el 409 `deletion_pending`, la pantalla 3b y la recuperación | pending |
| T6 | docs | Registro de decisiones (S6) | `PREGUNTAS.md` | — | Entrada `[CERRADA por decisión] 2026-12-19` con cada decisión y su fuente | pending |

## DoD

- [ ] Textos legales con el texto aprobado de PB2 y revisados por quien asesore a Gaspar en lo legal antes del merge.
- [ ] Specs coinciden con el código mergeado de US-BAJA-01..04 (rutas, códigos, roles, límites).
- [ ] Un PR, revisado por code-reviewer. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- T3, T4 y T6 no dependen de código y pueden arrancar ya; T1, T2 y T5 esperan los contratos finales.
- `api_endpoints.md` y `security.md` también los tocan #113, #115, #117, #126, #128-#132, #136, #139 y #172: rebase al final.

## Preguntas abiertas

- Ninguna. PB2 cerrada (2026-12-19): Gaspar aprobó el texto propuesto, con revisión de quien lo asesore en lo legal antes del merge. Texto aprobado para "Cuánto los guardamos": "Mientras tengas cuenta. Podés eliminarla cuando quieras desde Mi cuenta, con el botón Eliminar mi cuenta. Completamos la eliminación dentro de los 5 días hábiles desde tu solicitud. Guardamos sin tus datos personales lo que la ley nos obliga a conservar (pedidos, facturas y comprobantes de pago), y la copia de respaldo se elimina al expirar su ciclo (máximo 90 días)." Para "Tus derechos": dejar el mail para ver, corregir u oponerse, y aclarar que la eliminación se pide desde Mi cuenta y se completa en 5 días hábiles.

## Log

- L1 (2026-12-19): backlog creado por el Scrum Master desde la arquitectura, la US de producto y las decisiones de Gaspar.
- L2 (2026-12-19): Gaspar aprobó las recomendaciones ("Sí, todo como recomendás", 04:01 UTC). PB2 cerrada: se usa el texto propuesto, con revisión legal antes del merge.
