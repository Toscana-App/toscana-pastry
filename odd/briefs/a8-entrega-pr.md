# Brief A8 — entrega: push + PR (T7)

Tarea: T7 de `odd/tasks/afrelay-migration.md`. Cerrar la Fase 2: rama pushada,
PR abierta contra `main` con la justificación completa y el estado del smoke,
CI verificada.

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Status (estado de T5 y decisiones), Log.
- `PREGUNTAS.md` (2026-12-04): D1–D5 — el body del PR debe reportar cuáles se
  resolvieron con default documentado y cuáles quedaron abiertas.
- `docs/specs/p13_invoicing.md` (versión final, lo escribió A1).
- Regla del user: **justificar todo lo que se agrega** — el body del PR no es
  un changelog, es la justificación por hunk.

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`.
- Precondición: T1–T6 hechas, G1–G4 verdes, suite completa verde local,
  T5 en su estado final (CAE obtenido o pendiente declarado).
- **Acción externa visible** (push + PR): requiere aprobación explícita de
  Gaspar antes de ejecutar — el orquestador confirma con el user y lo ejecuta.
  El subagente (si hace la mecánica) no pusha ni abre PR por su cuenta.

## TDD: RED primero
El "rojo" es la checklist de pre-PR; todo debe pasar **antes** de pushar:
1. `git log --oneline origin/main..HEAD` → solo commits de las tareas T0–T6,
   convención conventional, uno por task (docs/feat/test/chore).
2. `git status --short` → limpio (nada pendiente de commitear; nada de
   `infra/afrelay/certs/*` o `infra/afrelay/xml/*` trackeado salvo
   `.gitkeep`).
3. Suite completa backend verde local (`cd backend && python -m pytest -q`).
4. Suite pdfgenerator verde local (invariante — verificar que existe y pasa).
5. G4 completo (los 3 greps vacíos).
6. `grep -rn "default-secret-change-me\|PRIVATE KEY\|BEGIN CERTIFICATE"
   infra/ docker-compose.yml .env.example` → sin credenciales reales (el
   default público puede aparecer solo como texto en README/compose comments).
7. Baseline del diff: `git diff --stat origin/main...HEAD` revisado — todo
   archivo del diff aparece en el "Alcance (archivos)" de algún brief.

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| (rama) `feature/afrelay-migration` | push a origin |
| PR | **nuevo**: `feature/afrelay-migration → main`, título conventional |
| `odd/tasks/afrelay-migration.md` | APPEND (solo si corresponde): Status → Fase 2 completa + link del PR en el Log |

## Body del PR (estructura obligatoria)
1. **Objetivo** (2–3 líneas): reemplazo del cliente ARCA por AFRelay + RG
   5616/2024 (por qué es urgente).
2. **Motivación regulatoria**: RG 5616/2024 — desde 01/12/2026 ARCA rechaza CAE
   sin `CondicionIVAReceptorId` (10246/10242/10243); con el código anterior no
   se podía emitir.
3. **Decisiones** (tabla): D1–D5 con estado (aprobada / default documentado /
   abierta).
4. **Justificación por hunk**: agrupar por archivo (o por área cuando el
   archivo es grande) — qué se agrega/borra/cambia y por qué, apuntando a la
   spec del diseño (`odd/tasks/afrelay-migration.md` S#) cuando corresponda.
5. **Tests**: counts (baseline main → final), qué cubre la suite nueva
   (10 S1 + 17 client/config + 3 reconciliación), T5 en su estado (CAE
   obtenido con evidencia / pendiente de credenciales).
6. **Infra**: qué necesita el despliegue (certs ARCA en `infra/afrelay/certs/`,
   `AFRELAY_JWT_SECRET` sin default, `AFRELAY_ENV`), y que `docker compose up`
   trae db + afrelay.
7. **Riesgo/rollback**: la rama toca solo `data/` + config + infra; el
   contrato público no cambió (campo opcional con default); rollback = revert
   de la rama (la migración 0023 deja la columna inofensiva en el rollback
   manual, documentarlo).

## Reglas (testeables)
1. Un solo push por rama; el PR se abre contra `main` (no contra `develop` ni
   otras ramas — verificar el target).
2. CI de GitHub: verificar el estado de los checks al abrir el PR; si algún
   check falla por el PR, no se cierra la tarea: se reporta (fix en rama con
   commit `fix(invoicing): …`).
3. El PR no se **mergea** — el merge lo hace Gaspar (o el orquestador con su
   aprobación).
4. Nada de credenciales en el diff del PR (gate 6).

## Prohibiciones (safe mode)
1. No mergear el PR.
2. No force-push (la rama ya tiene commits limpios por task; si hace falta
   reacomodar, se resuelve con el orquestador antes).
3. No tocar archivos fuera del alcance (solo el entry de Status/Log del task
   file si corresponde).
4. No pushar sin la aprobación explícita de Gaspar (ver Árbol de trabajo).

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay
git log --oneline origin/main..HEAD
git status --short
```
→ commits T0–T6 limpios; working tree limpio; PR abierta con CI en ejecución/
verde; body con las 7 secciones.

## Output esperado
1. URL del PR.
2. Resultado de cada item de la checklist de pre-PR.
3. Estado del CI (checks y su estado).
4. Resumen final (≤5 líneas, para el user): link PR, tests pasados/total,
   decisiones tomadas/pendientes, estado T5.
5. Dudas/bloqueantes.
