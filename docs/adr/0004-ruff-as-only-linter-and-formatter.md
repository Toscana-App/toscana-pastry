# Ruff como único linter y formatter del backend

- Estado: Aceptada
- Decidida: 2026-12-28
- Decisor: Gaspar Spalla (product owner); Hermes (propuesta)
- Fuente: [Python Code Quality](https://realpython.com/python-code-quality/)

## Contexto

`AGENTS.md` pide PEP 8, pero nada lo verifica: el CI del backend solo corre
pytest. `.claude/rules/fastapi.md` dejó la adopción de Ruff como "decisión
aparte"; es esta. La fuente propone un linter, un formatter y un ordenador de
imports, y lista Pylint, Flake8, Black, isort y Ruff.

Medido con Ruff 0.17.8 sobre `origin/main` (08b49e24), con la configuración de
abajo: 158 avisos en `src` y 167 en `tests`; 212 de los 325 se corrigen solos.
`ruff format` cambiaría 336 de 471 archivos.

## Decisión

Ruff es la única herramienta de lint, formato e imports. No se suman Black,
isort, Flake8, Pylint ni Bandit: Ruff cubre lo que usaríamos de ellos con una
sola configuración, en `backend/pyproject.toml`:

```toml
[tool.ruff]
target-version = "py312"
line-length = 88
src = ["src", "tests"]
extend-exclude = ["scripts", "e2e"]

[tool.ruff.lint]
select = ["F", "E4", "E7", "E9", "I", "B", "ASYNC", "S", "BLE", "C901", "DTZ", "T20", "TID251"]

[tool.ruff.lint.flake8-bugbear]
extend-immutable-calls = [
    "fastapi.Depends", "fastapi.Query", "fastapi.Path", "fastapi.Header",
    "fastapi.Cookie", "fastapi.File", "fastapi.Form", "fastapi.Body",
    "api.v1.dependencies.require_role",
]

[tool.ruff.lint.mccabe]
max-complexity = 15

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"api".msg = "domain must not import api"
"data".msg = "domain must not import data"
"fastapi".msg = "domain must not import FastAPI"
"sqlalchemy".msg = "domain must not import SQLAlchemy"
"pydantic".msg = "domain must not import Pydantic"

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S", "DTZ", "TID251"]
"src/{api,core,data}/**" = ["TID251"]
"src/main.py" = ["TID251"]
```

| Regla | Qué protege |
|---|---|
| `F`, `E4`, `E7`, `E9`, `I` | Errores reales, imports sin uso y su orden |
| `B`, `BLE` | `raise ... from exc` y no tragar `Exception` |
| `ASYNC` | Llamadas bloqueantes dentro de `async def` |
| `S` | Patrones inseguros (lo que haría Bandit) |
| `DTZ`, `T20` | Fechas sin zona horaria y `print()` |
| `C901` | Funciones con complejidad mayor a 15 |
| `TID251` | La regla de capas: `domain` no importa `api`, `data` ni frameworks |

Un `noqa` lleva siempre el código y el motivo:
`# noqa: BLE001 - cleanup must never mask the original error`. Un `noqa` sin
código no se acepta.

Quedan afuera `D` (docstrings, ver ADR 0006), `ANN` (lo cubre mypy, ver ADR
0005) y `UP` (706 avisos, casi todos `Optional[X]` por `X | None`: ruido sin
bugs; se puede sumar después).

## Adopción

La configuración y el hook de pre-commit (ADR 0008) entran junto con este ADR. Después:

1. Un PR solo mecánico: `ruff check --fix` y `ruff format`, sin cambios de
   comportamiento, con la suite completa en verde. Su hash va a
   `.git-blame-ignore-revs`.
2. Un PR con los avisos que piden criterio (57 `raise` sin `from`, 4 `except
   Exception`, 2 funciones demasiado complejas, 1 import de `data` en `domain`).
3. Recién ahí, el paso bloqueante en CI (ADR 0008).

El PR 1 se mergea con la cola de PRs vacía: toca unos 7 de cada 10 archivos y
genera conflictos con cualquier rama abierta.

## Consecuencias

- + La regla de capas deja de depender del review. Ya encontró una violación:
  `domain/use_cases/request_password_recovery.py` importa `data.mail.templates`.
- + El review deja de discutir estilo.
- − `git blame` necesita `.git-blame-ignore-revs` para saltear el commit de formato.
- − `TID251` no ve `core`: `domain/auth/` importa `core.config` en tres archivos.
  Se tolera por ahora; prohibirlo exige pasar la configuración por parámetro.
