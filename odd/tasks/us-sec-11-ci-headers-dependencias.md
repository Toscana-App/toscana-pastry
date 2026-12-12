# US-SEC-11 — CI de seguridad, headers y dependencias

Objetivo: que CI detecte secretos y dependencias vulnerables en cada PR y cada semana, y que el frontend mande los headers de seguridad básicos.
Branch: sugerida `fix/us-sec-11-ci-headers-dependencias`. Delivery: ask-on-risk. Runners: CI completo, `uv run pytest -q`, `npm test`, `npm run build`, Lighthouse.
Capas: infra (CI) + backend (lockfile) + frontend (headers). Un solo PR. Esfuerzo: S.

## Historia

COMO dueño de Pastelería Toscana
QUIERO que cada cambio pase por un escaneo de secretos y de dependencias, y que la web mande headers de seguridad
PARA enterarme de un problema antes de que llegue a producción.

## Fuente de verdad

- Diseño: G11 y US-SEC-11 (A4, A5, dnspython), secciones Backend y Frontend. Decisión D8 (CSP aparte).
- Doble check: "A ajustar": falta el schedule semanal de `pip-audit` (§20) y gitleaks en pre-commit (§2); la parte de frontend no se debe perder.
- `docs/specs/security.md` §1, §2, §18, §20.
- Código verificado en `main`:
  - `.github/workflows/ci.yml`: jobs `frontend`, `frontend-lighthouse`, `backend`; sin gitleaks, `pip-audit` ni `npm audit`; sin `schedule`.
  - No existe `.github/dependabot.yml`.
  - `backend/uv.lock:428-429`: `dnspython` 2.9.1.
  - `frontend/next.config.ts`: sin `headers()`.
  - Hook local `.claude/hooks/validate-bash.sh`; no hay config de pre-commit.
  - El frontend usa npm (`package-lock.json`); `security.md` §20 dice `pnpm`.

## Specs

- S1. Job de gitleaks sobre el historial. Si encuentra un secreto real, se rota antes de pensar en reescribir historia.
- S2. `pip-audit` en backend y pdfgenerator en cada PR **y con schedule semanal**, fallando con high/critical.
- S3. `npm audit --audit-level=high --omit=dev` en el job `frontend`.
- S4. `.github/dependabot.yml` semanal para las dependencias Python, npm y GitHub Actions.
- S5. `dnspython` a 2.9.2 con `uv lock --upgrade-package dnspython`.
- S6. `headers()` en `next.config.ts` para todas las rutas: HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: geolocation=(), camera=(), microphone=()`. CSP fuera (D8).
- S7. Gitleaks en pre-commit (§2) o registro de que no se usa (P14).

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | infra (CI) | Gitleaks (S1) | `.github/workflows/ci.yml` | — | Job verde sobre el historial actual, o hallazgos reportados a Gaspar antes de seguir | pending |
| T2 | infra (CI) | `pip-audit` backend + pdfgenerator y schedule semanal (S2) | `.github/workflows/ci.yml` (o workflow aparte) | — | Job falla con una dependencia high conocida (probado en el PR) y corre por `schedule` | pending |
| T3 | infra (CI) | `npm audit` en `frontend` (S3) | `.github/workflows/ci.yml` | — | Paso presente y verde | pending |
| T4 | infra | Dependabot (S4) | `.github/dependabot.yml` | — | Archivo válido para los tres ecosistemas, frecuencia semanal | pending |
| T5 | backend | `dnspython` 2.9.2 (S5) | `backend/uv.lock` | — | `uv sync --frozen` y `uv run pytest -q` verdes; `pip-audit` sin el aviso | pending |
| T6 | frontend | Headers de seguridad (S6) | `frontend/next.config.ts` (+ test) | P17 | Test de `headers()` con los 5 headers; Lighthouse de `/` y `/contact` en umbrales | pending |
| T7 | infra/docs | Pre-commit o registro (S7) | config de pre-commit o `security.md` §2 | P14 | Lo que se decida queda escrito | blocked (P14) |
| T8 | docs | `security.md` §20 (npm, no pnpm) y §1/§2/§18 coinciden con lo que se agregó | `docs/specs/security.md` | T1-T6 | Sin afirmaciones sobre controles que no existen | pending |

## DoD

- [ ] CI verde con los jobs nuevos; cada job nuevo probado en rojo al menos una vez en el PR.
- [ ] `uv run pytest -q`, `npm test`, `npm run build` verdes; Lighthouse en umbrales.
- [ ] Sin secretos en logs de CI.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Independiente; conviene adelantarla porque protege los PRs siguientes.
- Comparte `ci.yml` con US-SEC-02 y US-SEC-03.

## Preguntas abiertas

- P14: ¿agregamos gitleaks en pre-commit (config de `pre-commit`) o dejamos escrito que no se usa?
- P17 (D8): ¿confirmás headers básicos ahora y CSP en una US propia?

## Log

- L1 (2026-12-12): backlog creado por el Scrum Master desde el diseño y el doble check.
