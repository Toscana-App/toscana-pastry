# Tests

TDD obligatorio. Comandos en [`AGENTS.md`](../../AGENTS.md#commands).

## Qué test escribir

| Cambio | Test | Ubicación |
|---|---|---|
| Regla, cálculo o transición | Unitario, sin base | `backend/tests/unit/domain/` |
| Endpoint o permiso | Integración contra Postgres | `backend/tests/integration/api/` |
| Consulta, bloqueo, RLS o migración | Integración contra Postgres | `backend/tests/integration/data/` |
| Ciclo completo de pedido o pago | e2e de API | `backend/e2e/` |
| Servicio, esquema o componente | Vitest y Testing Library | Junto al archivo: `Foo.test.tsx` |
| Ruta o layout nuevo | `routes.integration.test.tsx` | `frontend/src/router/` |
| Plantilla PDF | pytest | `pdfgenerator/tests/` |
| Emisión o documentos ARCA | Vitest | `arca-service/tests/`, `arca-processor/` |

## Lineamientos

- **El test prueba el comportamiento**: tiene que fallar si se quita la regla que cubre.
- **Aislamiento con prueba inversa**: crear datos de dos usuarios y comprobar que cada uno ve solo lo suyo. Con un solo
  usuario, un filtro ausente pasa inadvertido.
- **Carreras con Postgres real** y `asyncio.gather`. Nunca suponer quién gana: exactamente uno tiene éxito.
- **Parte de la suite usa SQLite en memoria.** Ahí no hay RLS, bloqueos ni `statement_timeout`: eso se prueba en Postgres.
  Un tipo exclusivo de Postgres en el modelo rompe esos tests; usar `JSON().with_variant(JSONB(), "postgresql")`.
- **El reloj se inyecta.** Un test que usa la fecha de hoy falla cerca de la medianoche por la diferencia entre UTC y Argentina.
  En el frontend, Vitest corre siempre en la zona de Argentina y arranca cada test a las 12:00 del 15/1/2027 (`frontend/src/test-clock.ts`). Un test que necesita otro momento usa `vi.setSystemTime`. Para probar la suite en otro momento o zona: `TEST_NOW=2027-01-01T01:30:00Z TEST_TZ=UTC npm test`.
- **Servicios externos simulados**; la base, no.
- **Sesión de prueba** con `login_as`, de `backend/tests/session_support.py`.
- **Buscar por rol y etiqueta** en el frontend, y limpiar el DOM con `cleanup` en `afterEach`.
- No repetir un test intermitente hasta que pase: se informa y se muestra que también falla en `main`.

## Qué corre en CI

| Área | Gates |
|---|---|
| Backend | Formato de Ruff y pytest en paralelo |
| Frontend | Auditoría de dependencias, ESLint, TypeScript, Vitest, build, búsqueda de secretos en el build y Lighthouse |
| `pdfgenerator/` | pytest |
| `arca-processor/` | Vitest |
| Siempre | Compose, scripts de CI, gitleaks y `pip-audit` |

En un PR corren solo las áreas tocadas; en `main`, todas.

**No corren en CI**, así que no se pueden dar por verificados: `backend/e2e/`, `frontend/e2e/`, los tests de
`arca-service/`, el lint de Ruff, mypy y la cobertura. Los tres últimos están decididos, pero no activos
([ADR 0008](../adr/0008-backend-quality-gates-in-ci.md)).
