# Documentación en Markdown dentro del repo, sin sitio MkDocs

- Estado: Aceptada
- Decidida: 2026-12-28
- Decisor: Gaspar Spalla (product owner); Hermes (propuesta)
- Fuente: [Project Documentation With MkDocs](https://realpython.com/python-project-documentation-with-mkdocs/), [Documenting Python Code](https://realpython.com/documenting-python-code/)

## Contexto

La fuente propone MkDocs con mkdocstrings y el tema Material para generar un
sitio desde Markdown y docstrings, publicado en GitHub Pages. Su caso es un
paquete que otros instalan e importan.

Este backend no es una biblioteca: es una API privada con un solo frontend. La
documentación la leen los agentes y el equipo, directo desde el repo. La
referencia de la API ya la genera FastAPI en `/docs`, solo en desarrollo.

## Decisión

No se adopta MkDocs, mkdocstrings ni Sphinx. Se conserva de las fuentes la
separación por propósito (tutorial, guía, referencia, explicación), aplicada a
lo que ya existe:

| Propósito | Dónde vive |
|---|---|
| Orientarse (mapa) | `docs/README.md` y un `README.md` por área en `docs/` |
| Empezar (tutorial) | `README.md`, `docs/getting_started/` |
| Cómo hacer algo (guía) | `AGENTS.md` (comandos y trampas), `.claude/rules/` y `docs/recipes/` |
| Referencia | OpenAPI en `/docs`, `docs/specs/api_endpoints.md` |
| Por qué (explicación) | `docs/adr/`, `docs/PRD-toscana-pastry.md` |

Cada dato vive en un solo lugar y los demás lo enlazan. El cambio de
documentación va en el mismo PR que el cambio de código que lo provoca.

## Cuándo revisar

Si un tercero consume la API, o si parte del backend se publica como paquete.
En ese caso, MkDocs con mkdocstrings es la primera opción: el Markdown y los
docstrings del ADR 0006 se reutilizan sin cambios.

## Consecuencias

- + Cero dependencias, build y hosting nuevos.
- + No se publica por accidente la estructura interna de la API.
- − No hay buscador ni navegación web de la documentación.
