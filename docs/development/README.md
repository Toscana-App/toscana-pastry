# Desarrollo limpio

Cómo trabajamos. Las reglas concretas por stack están en `.claude/rules/`; acá está el criterio que las ordena.

## Filosofía

1. **Primero el test.** Test que falla, código mínimo, refactor. Un arreglo empieza reproduciendo el error.
2. **El negocio vive en el dominio.** Si una regla está en el router, en el SQL o en la pantalla, está en el lugar equivocado.
3. **Lo simple gana.** Sin abstracciones para un solo caso, sin dependencias ni infraestructura nuevas sin aprobación.
4. **Un concepto, un nombre, un lugar.** Buscar el helper existente antes de escribir otro.
5. **Cambio mínimo.** Cada línea del diff responde a la tarea. Lo que encuentres de paso se informa, no se arregla en ese PR.
6. **Fallar cerrado y a la vista.** Configuración ausente, permiso dudoso o error externo terminan en un rechazo claro,
   nunca en un valor por defecto silencioso.
7. **No inventar.** Un requerimiento que falta se busca en el código, después se pregunta.

## Estándares

| Tema | Regla | Fuente |
|---|---|---|
| Idioma | Código, comentarios y commits en inglés. Textos de UI, errores de API, PRs, specs y ADR en español | [`AGENTS.md`](../../AGENTS.md#code-style) |
| Nombres | `snake_case` en Python, `PascalCase` en componentes, sustantivo para valores y verbo para funciones | [`python-backend.md`](../../.claude/rules/python-backend.md) |
| Funciones | Una tarea por función, retornos tempranos, complejidad máxima 15 | [ADR 0004](../adr/0004-ruff-as-only-linter-and-formatter.md) |
| Tipos | Firma completa siempre; sin `Any` en `domain` ni `any` en TypeScript | [ADR 0005](../adr/0005-mypy-strict-in-domain-first.md) |
| Inmutabilidad | Dataclasses `frozen` y `dataclasses.replace` | [`python-backend.md`](../../.claude/rules/python-backend.md) |
| Tiempo | `now` entra por parámetro, siempre con zona horaria | [`python-backend.md`](../../.claude/rules/python-backend.md) |
| Errores | Excepción específica de dominio, traducida en el router con `raise … from exc` | [`fastapi.md`](../../.claude/rules/fastapi.md) |
| Comentarios | Solo el porqué que el código no puede decir | [ADR 0006](../adr/0006-selective-google-style-docstrings.md) |
| Constantes | Límites, topes y mensajes con nombre; lo que el negocio puede cambiar sale de su configuración | [`python-backend.md`](../../.claude/rules/python-backend.md) |

## Flujo de trabajo

1. Leer el brief en `odd/briefs/` y el Log de su `odd/tasks/`, si existen.
2. Rama desde `origin/main` actualizado: `feature/`, `bugfix/`, `hotfix/`, `chore/` o `docs/`.
3. Commits convencionales con scope: `feat(orders): …`.
4. PR en borrador, con el cuerpo que pide [`pull-requests.md`](../../.claude/rules/pull-requests.md).
5. Los agentes abren PRs; el merge lo decide el product owner.

## Terminado significa

- [ ] El test nuevo falla sin el cambio y pasa con él.
- [ ] Pasan los gates de las áreas tocadas, corridos de verdad. El que manda es `.github/workflows/`.
- [ ] Permisos probados: sin sesión, rol equivocado y objeto ajeno.
- [ ] Si hay precios, probado con los dos roles de cliente.
- [ ] Spec, contrato y README del área actualizados en el mismo PR.
- [ ] Si tocó una pantalla reflejada en Elyx, el diseño quedó sincronizado.
- [ ] El PR dice qué no se verificó.
