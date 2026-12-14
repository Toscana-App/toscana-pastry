# US-SEC-19 — Captcha en formularios públicos

Estado: **BLOQUEADA por P19** (proveedor, formularios, comportamiento si el proveedor no responde, claves).

Objetivo: que los formularios públicos pidan una verificación humana validada en el servidor, además del honeypot y el límite de envíos de US-SEC-04.
Branch: sugerida `feat/us-sec-19-captcha`, **sobre `main` con #117 mergeado** (honeypot en `LeadForm` y `POST /leads`). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`, `npm test`, `npx tsc --noEmit`, `npx eslint src`, `npm run build`.
Capas: frontend + backend + docs. Un solo PR. Esfuerzo: M. Riesgo: medio.
Medida de Gaspar: 1 "Frená bots con captcha".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que los formularios públicos frenen a los bots
PARA no recibir consultas basura ni llenar la base con spam.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 1.
- `docs/specs/security.md` §1 (`sitekey` pública, `secretkey` solo en el servidor) y §12 (hCaptcha con validación server-side; verificación: sin captcha válido → 403).
- Decisión P4 (2026-12-12): honeypot + límite de envíos en US-SEC-04; captcha fuera de esa auditoría. Esta US lo suma encima.
- Código verificado en `main` (`c6f2c36`): no hay captcha. El único formulario público que escribe es el contacto (`frontend/src/components/contact/LeadForm.tsx` → `POST /api/v1/leads`). La solicitud de negocio (`POST /business-applications`) pide sesión. El login es solo Google (GIS ya tiene nonce y anti-CSRF).
- PR #117: honeypot `website` y 5/h por IP en `POST /leads`.

## Specs

- S1. Widget del proveedor elegido en los formularios que defina P19 (mínimo, el de contacto). La `sitekey` es pública y entra por configuración; la `secretkey` solo en el entorno del backend.
- S2. El backend valida el token con el proveedor antes de guardar. Token faltante o inválido → error sin guardar (código según §12 o la convención 422, lo define la arquitectura). El honeypot y el límite siguen igual.
- S3. Si el proveedor no responde, el comportamiento sale de P19 (rechazar o dejar pasar), con timeout como constante.
- S4. En `prod`, el arranque falla si falta la `secretkey` (mismo patrón que `validate_for_startup`).
- S5. Tests sin red: el cliente del proveedor es un puerto con fake en tests; el e2e usa las claves de prueba del proveedor.
- S6. El origen del proveedor entra en la CSP (US-SEC-18) y la `sitekey` en la allow-list de `NEXT_PUBLIC_*` (US-SEC-17), si esas US ya están.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | backend | Puerto y cliente del verificador (S2, S3, S5) | `backend/src/domain/` (puerto), `backend/src/data/` (cliente HTTP async), tests unitarios | P19 | Fake en tests; timeout como constante; tests de token válido, inválido y proveedor caído | blocked (P19) |
| T2 | backend | Validación en `POST /leads` (S2) | `backend/src/api/v1/leads/router.py`, `schemas.py`, `backend/tests/integration/api/test_leads_public_form_api.py` | T1, #117 | Sin token → error y nada guardado; token válido → 201; honeypot sigue dando 202 | blocked (P19) |
| T3 | backend | Config y arranque (S4) | `backend/src/core/config.py`, `backend/.env.example`, tests de arranque | T1 | `prod` sin `secretkey` → `RuntimeError` | blocked (P19) |
| T4 | frontend | Widget en `LeadForm` (S1) | `frontend/src/components/contact/LeadForm.tsx` (+ test), `frontend/src/services/leadsService.ts`, `frontend/src/types/leads.ts` | P19 | El envío manda el token; sin resolver el captcha el botón no envía; accesible por teclado; Lighthouse de `/contact` en umbrales | blocked (P19) |
| T5 | frontend/backend | Otros formularios de P19 | según P19 | T1-T4 | Mismo criterio que T2 y T4 | blocked (P19) |
| T6 | docs | `security.md` §1 y §12, `PREGUNTAS.md` (P4 → P19) | `docs/specs/security.md`, `PREGUNTAS.md` | T1-T5 | Texto alineado con el código | pending |

## DoD

- [ ] Tests escritos primero y vistos en rojo; backend, e2e y front verdes; Lighthouse en umbrales.
- [ ] Ninguna llamada real al proveedor en tests.
- [ ] La `secretkey` no aparece en el repo ni en el bundle (US-SEC-17).
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #117. Coordinar con US-SEC-17 y US-SEC-18.
- Gaspar crea la cuenta del proveedor y carga las claves en el entorno.

## Preguntas abiertas

- P19: proveedor (hCaptcha como dice §12, u otro); formularios (contacto; ¿solicitud de negocio?); si el proveedor no responde, ¿rechazar o dejar pasar?; ¿la política de privacidad (`docs/specs/legal_privacy_policy.md`) tiene que nombrar al proveedor?

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 1 de Gaspar.
