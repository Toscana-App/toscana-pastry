# mypy estricto en domain primero, no en todo el backend

- Estado: Aceptada
- Decidida: 2026-12-28
- Decisor: Gaspar Spalla (product owner); Hermes (propuesta)
- Fuente: [Python Code Quality](https://realpython.com/python-code-quality/)

## Contexto

`AGENTS.md` exige tipado estricto, pero ningún checker lo comprueba. La fuente
propone mypy o Pyright. Con mypy 2.5.0 sobre `origin/main` (08b49e24):

| Alcance | Modo | Errores |
|---|---|---|
| Todo `src` | normal | 804, de los que 718 están en `data/models.py` y `data/repositories/` |
| `src/domain` | estricto | cerca de 95 |

Los de `data` vienen en su mayoría de modelos ORM con `Column(...)` clásico,
que mypy no puede tipar como el valor de la fila. Son deuda del ORM, no bugs
uno por uno.

## Decisión

mypy, en modo estricto, sobre `src/domain`. Ahí viven precios, stock y estados
de pago, y es Python puro. El resto se suma por capa: `api` después, `data`
cuando sus modelos usen `Mapped[...]`.

```toml
[tool.mypy]
python_version = "3.12"
strict = true
files = ["src/domain"]
mypy_path = "src"
explicit_package_bases = true

[[tool.mypy.overrides]]
module = ["api.*", "core.*", "data.*"]
follow_imports = "silent"

[[tool.mypy.overrides]]
module = ["zxcvbn.*"]
ignore_missing_imports = true
```

Reglas para código nuevo, en cualquier capa:

- Toda firma lleva tipos, incluido `-> None`.
- `X | None`, `list[X]`, `dict[K, V]`; no `Optional`, `List` ni `Dict`.
- Sin `Any` en `domain`. En los bordes (JSON de un proveedor) se valida y se
  convierte a un tipo propio enseguida.
- `# type: ignore[codigo]` con el motivo al lado. Nunca sin código.
- Modelos ORM nuevos con `Mapped[...]` y `mapped_column(...)`.

## Alternativas descartadas

- **mypy en todo el backend desde el día uno**: 804 errores; terminaría en
  `type: ignore` masivos, que esconden los errores reales.
- **Pyright**: sirve igual de bien, pero suma Node al entorno del backend. Se
  puede usar en el editor; el que decide es mypy.

## Consecuencias

- + Los errores de `None` y de tipos en reglas de dinero se ven antes del test.
- − Hay que corregir unos 95 errores antes de activar el gate (ADR 0008). La
  mayoría son anotaciones faltantes; los `union-attr` y `arg-type` se revisan de a
  uno, porque pueden ser bugs. El número exacto se vuelve a medir con el entorno
  sincronizado: la medición se hizo sin `argon2` instalado.
- − `api` y `data` siguen sin verificación automática hasta su turno.
