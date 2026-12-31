# Base de datos

PostgreSQL 16 con SQLAlchemy async. Reglas de transacciones, carreras, SQL y migraciones en
[`database.md`](../../.claude/rules/database.md).

## Dónde está cada cosa

| Pieza | Ruta |
|---|---|
| Modelos ORM | `backend/src/data/models.py` |
| Consultas | `backend/src/data/repositories/sql_*.py`; la calculadora en `repositories/calc/` |
| Puertos | `backend/src/domain/repositories.py` o el módulo del concepto |
| Sesión, rollback y limpieza de RLS | `backend/src/data/db.py` |
| Migraciones | `backend/migrations/NNNN_name.sql` |

## Lineamientos

- Tablas en plural y `snake_case`; fechas con zona horaria y sufijo `_at`; dinero en columnas numéricas exactas.
- Los modelos nuevos usan `Mapped[...]` ([ADR 0005](../adr/0005-mypy-strict-in-domain-first.md)).
- **Cero reglas de negocio en SQL.** El repositorio lee, bloquea y guarda lo que el dominio ya decidió.
- Una operación de negocio es una transacción con un solo `commit`. Hoy no hay Unit of Work general y
  sumar uno es una decisión abierta ([ADR 0003](../adr/0003-atomic-writes-without-unit-of-work.md), propuesta): no introducirlo por tu cuenta.
- Leer, decidir y escribir sin protección es una carrera: `FOR UPDATE`, o una guarda sobre el estado esperado y 409 si no afectó filas.
- Ningún bloqueo se mantiene durante una llamada HTTP. Cada consulta tiene un tiempo máximo.

## Cambiar el esquema

1. Cambiar `models.py`.
2. Crear `NNNN_name.sql`. Antes de tomar el número, mirar `main` y los PRs abiertos.
3. Si toca roles, políticas o datos, agregar `backend/tests/integration/data/test_migration_NNNN.py`.
4. Aplicarla a mano, una vez por base, en orden. No hay ejecutor ni registro de lo aplicado.
5. Poner el comando en la checklist de despliegue del PR.

> [!WARNING]
> Los tests y el entorno `dev` crean tablas desde los modelos y no corren las migraciones. Que la suite pase no
> prueba que la migración funcione, y una tabla existente nunca se altera sola.

En producción la API no crea tablas: comprueba que existan y se niega a arrancar si falta alguna. Una base nueva se arma
con `backend/scripts/init_schema.py`. Una migración aplicada no se edita: se corrige con otra.

## RLS

- La API de producción usa el rol `toscana_app`, sin superusuario ni permiso para crear objetos. Si el rol puede
  saltear RLS, no arranca.
- Las políticas están solo en las migraciones, no en los modelos. La lista está en [`AGENTS.md`](../../AGENTS.md); para
  verificarla, buscar `CREATE POLICY` en `backend/migrations/`.
- Una tabla nueva con datos de un cliente necesita su política y un test que conecte como `toscana_app`
  (`backend/tests/integration/test_rls_policies.py`). En local, conectado como `postgres`, RLS no filtra nada.
