# Brief A1 — docs: spec P13 + log cruzado (T0)

Tarea: T0 de `odd/tasks/afrelay-migration.md`. Docs only, cero código. Deja la
spec de facturación coherente con la migración a AFRelay antes de que arranque
la Fase 2.

## Source de verdad
- `odd/tasks/afrelay-migration.md` (este diseño: Specs S1–S7, Decisones D1–D5,
  Estado actual).
- `docs/specs/p13_invoicing.md` (RNF-P13-01..08 + T1..T8, vigente en main).
- `odd/tasks/afip-invoicing.md` (task file del módulo P13; su sección Log es
  el destino del entry).
- Decisión del usuario en `PREGUNTAS.md` (2026-12-04, D3): default
  `receptor_condicion_iva=5` + catálogo — la spec debe dejarlo explícito.

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration` (desde `origin/main` @ `0a20630`).
- **No commitear ni pushar** — el orquestador lo hace.
- Solo markdown. No tocar nada más.

## TDD: RED primero
Docs only: el "rojo" es la revisión — leer el diff y verificar cada afirmación
contra `odd/tasks/afrelay-migration.md` (no inventar datos: números de error,
catalogos, envs deben salir del task file).

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `docs/specs/p13_invoicing.md` | REFACTOR LOCAL (3 zonas, ver reglas) |
| `odd/tasks/afip-invoicing.md` | APPEND: 1 entry en `## Log` |

## Reglas (testeables)
1. **RNF-P13-02** (secretos): actualizar — el backend **no** lleva
   `AFIP_PRIVATE_KEY_PATH`/`AFIP_CERT_PATH`/`AFIP_ENV`/overrides `AFIP_WSAA_URL`/
   `AFIP_WSFE_URL`; los secretos del módulo son `AFRELAY_URL` y
   `AFRELAY_JWT_SECRET` (secreto compartido con el servicio AFRelay). Las
   credenciales ARCA (cert + clave) viven **fuera** del backend, en el volumen
   `infra/afrelay/certs` del servicio AFRelay. Mantener la regla "cero secretos
   en el repo".
2. **RNF-P13-03** (homologación por default): actualizar — el backend siempre
   apunta a AFRelay; la elección homo/prod la hace **AFRelay** con
   `AFRELAY_ENV` (default `homo`; prod explícito). Prod del sistema (`ENVIRONMENT=prod`)
   exige `AFRELAY_URL` y `AFRELAY_JWT_SECRET` en el arranque (`validate_startup`).
3. **RNF-P13-09 (nueva)**: condición IVA del receptor — desde el 01/12/2026
   (RG 5616/2024) ARCA rechaza el CAE sin `CondicionIVAReceptorId` (error
   10246; 10242 valor no permitido; 10243 inconsistente con la clase).
   `POST /invoices` acepta `receptor_condicion_iva` (default **5** =
   Consumidor Final, catálogo `{1,4,5,6,7,8,9,10,13,15,16}`); presupuesto
   (`doc_tipo=99`) exige 5. Persistido en `invoices` (migración 0023).
4. En la sección de Tareas/estado de la spec: nota de que el cliente SOAP
   propio (WSAA/WSFEv1/ssl_session) fue reemplazado por AFRelay (puntero a
   `odd/tasks/afrelay-migration.md`).
5. `odd/tasks/afip-invoicing.md` → `## Log`: entry corto con fecha: módulo
   migrado al cliente AFRelay (task file `odd/tasks/afrelay-migration.md`,
   rama `feature/afrelay-migration`); el T8 (smoke homologación) queda
   reabierto como T5 de esa tarea.
6. No tocar RNF-P13-01/04/05/06/07/08, no renumerar, no cambiar la tabla de
   RFs salvo lo listado.

## Prohibiciones (safe mode)
1. No tocar código, tests ni ningún otro doc.
2. No inventar datos: todo lo citado (envs, errores, catálogo, fechas) debe
   existir en `odd/tasks/afrelay-migration.md` o en la spec actual.
3. No commitear ni pushar.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay
git status --short
git diff --stat
```
→ solo `docs/specs/p13_invoicing.md` y `odd/tasks/afip-invoicing.md`
modificados.

## Output esperado
1. Resumen de los hunks por archivo.
2. Dudas/bloqueantes.
