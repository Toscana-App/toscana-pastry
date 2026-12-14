# US-SEC-17 — Escaneo de secretos en el build del front

Objetivo: que CI falle si el bundle de producción del front contiene una clave o un secreto, y que solo existan las variables `NEXT_PUBLIC_*` permitidas.
Branch: sugerida `fix/us-sec-17-escaneo-build`, **sobre `main` con #113 mergeado** (`ci.yml` y `security.yml`). Delivery: ask-on-risk. Runners: CI completo, `npm run build`.
Capas: CI + frontend (test) + docs. Un solo PR. Esfuerzo: S. Riesgo: medio.
Medida de Gaspar: 17 "Ocultá tus API keys".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que una clave nunca llegue al código que descarga el navegador
PARA que nadie la copie desde la web.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 17.
- `docs/specs/security.md` §1 (step `secret-scan-build` sobre `.next/static` con gitleaks y patrones `sk-`, `AIza`, `xoxb`, `Bearer`, connection strings; "cero `NEXT_PUBLIC_*` en v1").
- PR #113 (US-SEC-11): gitleaks sobre el historial (`secret-scan-repo`); su descripción aclara que `secret-scan-build` todavía no existe.
- Código verificado en `main` (`c6f2c36`): el front lee solo `NEXT_PUBLIC_API_URL` (`frontend/src/lib/api.ts`). `next.config.ts` no inyecta variables.

## Specs

- S1. Job o paso de CI después de `npm run build` que escanea `.next/static` (y el HTML de salida) con gitleaks y los patrones de §1, con `--redact`. Falla el PR si encuentra algo.
- S2. Test del front que falla si aparece una variable `NEXT_PUBLIC_*` fuera de una allow-list con nombre. Allow-list inicial: `NEXT_PUBLIC_API_URL` (P27).
- S3. Docs: §1 con el job real y la allow-list.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | CI | `secret-scan-build` (S1) | `.github/workflows/security.yml` o `ci.yml` | #113 | Probado en rojo en el PR con una clave falsa en un archivo de prueba del bundle; verde sin ella | pending |
| T2 | frontend | Allow-list de `NEXT_PUBLIC_*` (S2) | test nuevo en `frontend/src/` | P27 | Rojo con una variable no permitida; verde con la lista | pending |
| T3 | docs | `security.md` §1 (S3) | `docs/specs/security.md` | T1, T2 | Sin afirmaciones sobre controles que no existen | pending |

## DoD

- [ ] Cada job o test nuevo probado en rojo al menos una vez en el PR.
- [ ] Sin secretos en los logs de CI.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #113. Si US-SEC-19 suma una `sitekey` pública de captcha, se agrega a la allow-list ahí.

## Preguntas abiertas

- P27: ¿actualizamos §1 para permitir `NEXT_PUBLIC_API_URL` (pública por diseño)?

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 17 de Gaspar.
