# Gates de calidad del backend: el CI decide, el hook avisa antes

- Estado: Aceptada
- Decidida: 2026-12-28
- Decisor: Gaspar Spalla (product owner); Hermes (propuesta)
- Fuente: [Python Code Quality](https://realpython.com/python-code-quality/)

## Contexto

El CI del backend solo corre pytest. Hay controles escritos que nadie ejecuta:

- `AGENTS.md` pide más de 90% de cobertura en `domain`, pero no se mide.
- `docs/specs/security.md` §20 da por hecho `pip-audit` en CI (y lo marca
  completo), pero `ci.yml` no lo corre. Corrido a mano el 2026-12-28, encuentra
  una vulnerabilidad: `pillow` 13.0.0, CVE-2026-137940, sin versión corregida.

## Decisión

El CI es el gate que decide. Con todos los gates activos, el backend corre, en este orden y desde
`backend/`:

```bash
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q
uv run pytest -q tests/unit --cov=domain --cov-fail-under=90
uv export --frozen --no-dev -q -o requirements-audit.txt
uv run pip-audit -r requirements-audit.txt --disable-pip --require-hashes
```

- **Dependencias**: `ruff`, `mypy`, `pytest-cov` y `pip-audit` entran al grupo
  `dev` y quedan fijadas en `uv.lock`. Agente y CI usan la misma versión.
- **Cobertura**: solo `domain`, medida con los tests unitarios. Sin umbral
  global, que premia tests de relleno.
- **Vulnerabilidades**: `pip-audit` no filtra por severidad, así que falla con
  cualquiera. Una sin arreglo se exceptúa con `--ignore-vuln <ID>`, con motivo y
  fecha de revisión al lado. Corre también una vez por semana.
- **Ruff en pre-commit**: `.githooks/pre-commit` revisa el contenido en stage de
  los `.py` del backend y bloquea el commit si un archivo queda con más avisos
  que en `HEAD`. Así la deuda existente no frena el trabajo, pero no crece. Un
  archivo nuevo entra limpio. No revisa el formato hasta que se mergee el PR
  mecánico del ADR 0004. Se activa una vez por clon:
  `git config core.hooksPath .githooks`.
- **Sin el framework `pre-commit`**: el repo ya usa `.githooks/`; no se suma una
  segunda configuración. El hook se puede saltear con `--no-verify`, por eso no
  reemplaza al CI.
- **Rendimiento**: sin gate. Primero se mide (`cProfile` para CPU, `EXPLAIN
  ANALYZE` para consultas) y el número va en el PR.

Cada gate se activa cuando su deuda llega a cero, de a uno: Ruff, mypy,
cobertura, `pip-audit`. En CI no se activa nada como aviso no bloqueante: los avisos
se ignoran.

## Consecuencias

- + "Pasa los gates" significa lo mismo para el agente, el reviewer y el CI.
- + `security.md` §20 pasa a ser cierto.
- − Hasta que cada gate se active, un agente no puede informarlo como corrido: el
  gate vigente es el de `.github/workflows/ci.yml`.
- − La cobertura actual de `domain` no se conoce. Se mide antes de activar el
  umbral; si da menos de 90, primero se escriben los tests.
- − Una vulnerabilidad nueva puede frenar un PR que no tiene relación con ella.
