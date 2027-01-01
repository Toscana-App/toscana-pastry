# Decisiones de arquitectura

Un ADR explica una decisión que alguien podría deshacer porque el código no muestra el motivo.
Instrucciones, inventarios y configuración van en los README, las specs o el código.

| ADR | Decisión | Estado |
|---|---|---|
| [0001](./0001-derive-business-pending-from-application-status.md) | El estado "pendiente" de un negocio se deriva de su solicitud | Aceptada |
| [0002](./0002-varchar-identifiers-for-business-applications.md) | Identificadores `VARCHAR` en `business_applications` | Aceptada |
| [0003](./0003-atomic-writes-without-unit-of-work.md) | Escrituras atómicas sin Unit of Work | Propuesta |
| [0004](./0004-ruff-as-only-linter-and-formatter.md) | Ruff como único linter y formatter | Aceptada |
| [0005](./0005-mypy-strict-in-domain-first.md) | mypy estricto, primero en `domain` | Aceptada |
| [0006](./0006-selective-google-style-docstrings.md) | Docstrings solo donde agregan algo | Aceptada |
| [0007](./0007-markdown-docs-without-mkdocs-site.md) | Documentación en Markdown, sin sitio | Aceptada |
| [0008](./0008-backend-quality-gates-in-ci.md) | El CI es el gate que decide | Aceptada |
| [0009](./0009-order-status-email-outbox.md) | Avisos de estado del pedido con outbox y despachador | Propuesta |

## Escribir uno

- Archivo `NNNN-tema-corto.md`, en español, con el número siguiente al mayor. Mirar también los PRs abiertos.
- Contexto, decisión, alternativas descartadas con su motivo y consecuencias, incluido qué tiene que seguir siendo cierto.
- Nace como "Propuesta". Pasa a "Aceptada" cuando la confirma el product owner.
- Agregar la fila en esta tabla.

Un PR que contradice un ADR lo actualiza en el mismo cambio o no se mergea.
