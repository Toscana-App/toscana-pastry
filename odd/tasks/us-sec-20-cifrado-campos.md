# US-SEC-20 — Cifrado de datos sensibles por campo

Estado: **BLOQUEADA por P21** (qué campos y qué pasa con la búsqueda). El cifrado en tránsito y del volumen depende de D1.

Objetivo: que los datos personales sensibles se guarden cifrados en la base, con la clave fuera del repo y rotación posible, como pide §5.
Branch: sugerida `feat/us-sec-20-cifrado-campos`, sobre `main` con US-SEC-02 (#118) y sabores mergeados (migraciones desde la siguiente libre). Delivery: ask-on-risk. Runners: `uv run pytest -q`, `python backend/e2e/run.py`.
Capas: DB + backend + docs (+ ADR). Un solo PR. Esfuerzo: L. Riesgo: alto.
Medida de Gaspar: 9 "Encriptá datos sensibles".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que los datos personales de mis clientes estén cifrados en la base
PARA que un backup filtrado o un acceso indebido a la base no exponga teléfonos, emails ni documentos.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 9.
- `docs/specs/security.md` §5 (TLS en tránsito; volumen en reposo; `phone` y `email` con Fernet de `cryptography`, clave en el entorno, rotación con doble clave; verificación con `SELECT` directo que muestra el valor cifrado).
- Código verificado en `main` (`c6f2c36`):
  - No hay módulo de cifrado de campos (§5 nombra `api/domain/crypto.py`, que no existe). `cryptography` ya es dependencia (`backend/pyproject.toml`).
  - En claro: `users.phone` (y nombre, apellido, fecha de nacimiento; `domain/models.py` `User`), `business_applications.dni` y dirección (`business_applications/schemas.py`), email y teléfono de leads (`leads/schemas.py`), teléfono de direcciones (`customers/schemas.py` `AddressCreate`).
  - Hay búsquedas por texto sobre clientes y leads (`data/accent.py`, PR #106); con cifrado dejan de funcionar por coincidencia parcial.
- El tránsito (TLS) y el volumen dependen de cómo corre producción (D1).

## Specs

- S1. ADR nuevo (propuesto por la arquitectura): campos que se cifran (P21), algoritmo (§5 dice Fernet), clave en el entorno, rotación con `MultiFernet`, estrategia de búsqueda (por ejemplo índice ciego HMAC para coincidencia exacta) y qué pasa con el orden y los filtros.
- S2. El cifrado vive en la capa `data` (tipo de columna o repositorio); `domain` no se entera.
- S3. En `prod`, el arranque falla sin la clave de cifrado.
- S4. Migración de los datos existentes: script por lotes, idempotente, con runbook (backup antes, US-SEC-21).
- S5. Tests: `SELECT` directo muestra valor ≠ texto plano; ida y vuelta correcta; rotación (dato viejo se lee con la clave vieja, se reescribe con la nueva); búsqueda por coincidencia exacta funciona.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | docs | ADR de cifrado (S1) | `docs/adr/NNNN-field-encryption.md` | P21 | ADR en estado propuesto con campos, clave, rotación y búsqueda | blocked (P21) |
| T2 | backend | Cifrado en `data` + config (S2, S3) | `backend/src/data/` (según ADR), `backend/src/core/config.py`, tests unitarios | T1 | Ida y vuelta, rotación y arranque sin clave en `prod` probados | blocked (P21) |
| T3 | DB | Columnas e índice ciego (S1) | `backend/migrations/NNNN_*.sql`, `backend/src/data/models.py` | T1 | Migración probada sobre una base con datos; downgrade escrito | blocked (P21) |
| T4 | backend | Repositorios y búsquedas (S5) | repositorios de usuarios, leads, solicitudes y direcciones | T2, T3 | Tests de integración con `SELECT` directo cifrado; búsquedas exactas verdes | blocked (P21) |
| T5 | backend | Migración de datos existentes (S4) | script en `backend/` + runbook en `security.md` §5 | T3, US-SEC-21 | Corre dos veces sin romper; cuenta filas migradas | blocked (P21) |
| T6 | docs | `security.md` §5 | `docs/specs/security.md` | T1-T5 | Texto alineado con el código | blocked (P21) |

## DoD

- [ ] Tests escritos primero y vistos en rojo; `uv run pytest -q` y e2e verdes.
- [ ] La clave no aparece en el repo, en logs ni en respuestas.
- [ ] Runbook de migración y de rotación escrito.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- Después de #118 y de los PRs de sabores (numeración de migraciones).
- Antes de migrar datos reales: backup (US-SEC-21).

## Preguntas abiertas

- P21: ¿qué campos se cifran y aceptás que la búsqueda por email o teléfono sea solo por coincidencia exacta?
- D1: TLS y cifrado del volumen dependen de cómo corre producción.

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 9 de Gaspar.
