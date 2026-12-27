# US-SEC-21 — Backups automáticos y prueba de restore

Estado: **BLOQUEADA por D1** (cómo corre producción) y P20 (frecuencia, retención, destino). Las tareas son provisorias y se re-planifican cuando D1 se cierre.

Objetivo: que la base de producción y los archivos privados tengan un backup automático, guardado fuera del servidor, y que un restore se pruebe solo y avise si falla.
Branch: sugerida `feat/us-sec-21-backups`. Delivery: ask-on-risk. Runners: según D1 (script de backup y restore contra una base throwaway).
Capas: infra + docs. Un solo PR. Esfuerzo: M. Riesgo: alto (pérdida de datos).
Medida de Gaspar: 4 "Backups automáticos".

## Historia

COMO dueño de Pastelería Toscana
QUIERO que la base y los comprobantes se copien solos todos los días y que la copia se pueda restaurar
PARA no perder pedidos, clientes ni facturas si se rompe el servidor o alguien borra datos.

## Fuente de verdad

- Pedido de Gaspar del 2026-12-13, medida 4. No hay ítem en `security.md` §1-§20.
- Código verificado en `main` (`c6f2c36`):
  - `docker-compose.yml`: solo la base de desarrollo (volumen `pgdata`) y AFRelay. No hay compose de producción ni tarea de backup.
  - Archivos en disco: `MEDIA_ROOT` (imágenes de producto, `core/config.py`), `backend/data/` (comprobantes de transferencia, privados, en `.gitignore`), `infra/afrelay/certs/` (certificados de ARCA, fuera del repo).
- D1 (abierta desde el backlog anterior): proxy, compose, rol de Postgres y pdfgenerator en producción.

## Specs

- S1. Backup automático de Postgres con la frecuencia de P20 (propuesta: diario). Si la base es administrada y ya tiene backups o PITR, se documenta y se prueba en vez de duplicarlo.
- S2. Backup de los archivos privados (comprobantes, imágenes de producto; certificados de ARCA si P20 lo incluye).
- S3. Copia fuera del servidor, cifrada, con la retención de P20 (propuesta: 7 diarios + 4 semanales).
- S4. Restore automático de prueba (propuesta: mensual) en una base throwaway: aplica el dump, cuenta filas de tablas clave y avisa si falla.
- S5. Aviso si un backup o un restore de prueba falla (canal a definir en P20).
- S6. Runbook de restore en `security.md` (sección nueva) o en `docs/`.
- S7. Las credenciales del destino viven en el entorno, nunca en el repo.

## Tasks

| ID | Capa | Qué | Archivos | Depende de | Criterio de aceptación | Estado |
|----|------|-----|----------|------------|------------------------|--------|
| T1 | infra | Backup de Postgres (S1, S3, S7) | según D1 (script o servicio en el compose de producción) | D1, P20 | Un backup corre solo y aparece en el destino externo, cifrado | blocked (D1) |
| T2 | infra | Backup de archivos (S2, S3) | según D1 | D1, P20 | Los directorios de S2 aparecen en el destino | blocked (D1) |
| T3 | infra | Restore de prueba (S4) | script + programación según D1 | T1 | Restore en base throwaway con conteo de filas; probado en rojo con un dump roto | blocked (D1) |
| T4 | infra | Aviso de fallas (S5) | según D1 y P20 | T1-T3 | Una falla forzada genera el aviso | blocked (D1) |
| T5 | docs | Runbook (S6) | `docs/specs/security.md` o `docs/` | T1-T4 | Paso a paso de restore probado por alguien que no lo escribió | blocked (D1) |

## DoD

- [ ] Un backup real y un restore de prueba hechos y registrados en el Log.
- [ ] Ninguna credencial en el repo ni en logs.
- [ ] Runbook escrito y probado.
- [ ] Un PR, CI verde. El merge lo hace Gaspar.
- [ ] Log actualizado.

## Dependencias

- D1. Conviene antes de US-SEC-20 (migración de datos cifrados) y de cualquier migración destructiva.

## Preguntas abiertas

- D1: cómo corre producción (base administrada o propia, servidor, compose).
- P20: frecuencia, retención, destino externo, qué archivos y dónde llega el aviso.

## Log

- L1 (2026-12-13): US creada por el Scrum Master desde la medida 4 de Gaspar.
