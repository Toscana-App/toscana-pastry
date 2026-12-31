# Mapa de la documentación

Punto de entrada para trabajar en Toscana Pastry. Dice dónde está cada cosa y qué leer según la tarea.
Los README por área fijan el lineamiento y enlazan al detalle; no lo repiten ([ADR 0007](./adr/0007-markdown-docs-without-mkdocs-site.md)).

## Leer siempre

1. [`AGENTS.md`](../AGENTS.md): reglas obligatorias, comandos, prohibiciones y trampas conocidas.
2. [Arquitectura](./architecture/README.md): servicios, capas e invariantes.
3. [Funcionalidades y módulos](./features/README.md): qué existe y en qué carpeta vive.
4. La fila de tu tarea en la tabla de abajo.

## Según la tarea

| Voy a… | Leer | Reglas de código |
|---|---|---|
| Levantar el proyecto o crear un worktree | [getting_started](./getting_started/README.md) | |
| Agregar una funcionalidad completa | [recipes/new_feature](./recipes/new_feature.md) | las de cada capa |
| Escribir o revisar código en general | [development](./development/README.md) | `.claude/rules/` |
| Tocar un endpoint | [api](./api/README.md), [auth](./auth/README.md) | [`fastapi.md`](../.claude/rules/fastapi.md), [`api-design.md`](../.claude/rules/api-design.md) |
| Tocar reglas de negocio, precios o stock | [architecture](./architecture/README.md), [features](./features/README.md) | [`python-backend.md`](../.claude/rules/python-backend.md) |
| Tocar tablas, consultas o migraciones | [database](./database/README.md) | [`database.md`](../.claude/rules/database.md) |
| Tocar una pantalla | [frontend](./frontend/README.md), [`DESIGN.md`](../DESIGN.md) | [`react.md`](../.claude/rules/react.md), [`chakra-ui.md`](../.claude/rules/chakra-ui.md) |
| Tocar cobros, comprobantes o facturas | [payments](./payments/README.md) | `fastapi.md`, `database.md` |
| Tocar mail, WhatsApp, PDF, ARCA o imágenes | [integrations](./integrations/README.md) | `fastapi.md` |
| Escribir o correr tests | [testing](./testing/README.md) | |
| Tocar sesión, permisos o datos personales | [auth](./auth/README.md), [security](./security/README.md) | |
| Desplegar o cambiar configuración | [deployment](./deployment/README.md) | |
| Tomar una decisión que otro podría deshacer | [adr](./adr/README.md) | |
| Abrir un PR | | [`pull-requests.md`](../.claude/rules/pull-requests.md) |

## Qué hay en cada carpeta

| Carpeta | Define | No va ahí |
|---|---|---|
| `getting_started/` | Entorno local, variables, worktrees | Reglas de código |
| `architecture/` | Servicios, capas, flujo de un request, invariantes | Detalle de cada pantalla |
| `development/` | Filosofía de desarrollo limpio, estándares, definición de terminado | Reglas por stack (`.claude/rules/`) |
| `features/` | Qué puede hacer cada rol y mapa de módulos | Requerimientos (`specs/`) |
| `api/`, `auth/`, `database/`, `frontend/` | Lineamientos de cada capa | Lista de endpoints (`specs/api_endpoints.md`) |
| `payments/`, `integrations/` | Contratos con servicios externos y qué pasa si fallan | Secretos o credenciales |
| `testing/`, `security/`, `deployment/` | Cómo se verifica, se protege y se publica | |
| `recipes/` | Pasos de una tarea repetida | Explicaciones largas |
| `specs/` | Requerimientos por pantalla (`pNN_*.md`) y contrato previsto | Estado de avance |
| `adr/` | Por qué se eligió algo | Instrucciones |
| `images/` | Logos oficiales | Capturas (`odd/evidence/`) |

Fuera de `docs/`: [`PRODUCT.md`](../PRODUCT.md) (usuarios y límites), [`DESIGN.md`](../DESIGN.md) (marca y tokens),
[`PREGUNTAS.md`](../PREGUNTAS.md) (decisiones consultadas), `odd/tasks/` y `odd/briefs/` (planes de trabajo), `kanvas.json` (tablero).

## Cuando dos fuentes se contradicen

1. Lo que la app **hace hoy** lo dicen el código de `main` y sus tests.
2. Lo que **debe** hacer lo dicen el PRD, `PRODUCT.md` y los ADR aceptados.
3. Cómo se escribe lo dicen `AGENTS.md` y, debajo, `.claude/rules/`.
4. Las specs describen el plan original. Partes de `master_plan.md`, `api_endpoints.md` y `security.md` nombran
   piezas que no existen en el repo (Next.js, Alembic, `slowapi`, `infra/`, `tenant_id` por fila).

Si la contradicción cambia el resultado de tu tarea, preguntá; no elijas en silencio.

## Mantener este mapa

- El cambio de documentación va en el mismo PR que el código que lo provoca.
- Módulo, servicio o carpeta nuevos: agregar la fila en [features](./features/README.md) o [architecture](./architecture/README.md).
- Cada dato vive en un solo lugar. Si ya está en una regla o spec, se enlaza.
- No escribir conteos, porcentajes de avance ni estados de tareas: envejecen sin que nadie lo note.
- Solo Markdown que GitHub muestra, enlaces relativos y rutas que existan. Carpetas y archivos nuevos en inglés y
  `snake_case`; los ADR siguen `NNNN-tema.md`.
