# Agregar una funcionalidad

De la regla a la pantalla, en el orden que permite probar cada paso. Saltear los que no correspondan.
Para copiar patrones, `ingredients` es el ejemplo completo: API, dominio, repositorio y módulo de frontend.

## 0. Antes de escribir

- Buscarla en el [mapa de módulos](../features/README.md), en `odd/tasks/` y en los PRs abiertos.
- Leer su spec. Si no hay requerimiento, pedirlo.
- Definir de quién es cada dato (del negocio o de un usuario), qué roles lo usan y qué no puede ver cada uno.

## 1. Dominio

`backend/src/domain/<concepto>.py`: dataclass `frozen`, reglas puras y errores propios, con su puerto si guarda datos.
Test primero, en `backend/tests/unit/domain/`. Si coordina varias escrituras, un use case en `domain/use_cases/`.

## 2. Datos

Modelo, migración numerada y repositorio en `backend/src/data/repositories/`. Seguir
[Cambiar el esquema](../database/README.md#cambiar-el-esquema). Si guarda datos de un cliente, política RLS y su test.

## 3. API

`backend/src/api/v1/<feature>/` con `schemas.py`, `dependencies.py` y `router.py`, registrado en `backend/src/main.py`.

- Elegir el permiso con la tabla de [auth](../auth/README.md#elegir-el-permiso-de-un-endpoint).
- Tests: éxito, 401, 403, 404, 422, objeto ajeno y 409 si puede haber carrera.
- Actualizar [`api_endpoints.md`](../specs/api_endpoints.md).

## 4. Módulo de frontend

`frontend/src/modules/<feature>/`: `types.ts`, `schema.ts` y `service.ts`, con tests de servicio y de esquema.

## 5. Pantalla

- Ruta en `frontend/src/routes/`, dentro del layout que ya protege la sección.
- Componentes de Chakra con tokens; estados de carga, error y vacío.
- Enlace en la navegación y test del componente por rol y etiqueta.
- Mirarla en el navegador, en ancho de teléfono si es del portal.

## 6. Cierre

- Fila en el [mapa de módulos](../features/README.md).
- [Definición de terminado](../development/README.md#terminado-significa) completa.
- Diseño Elyx sincronizado, si corresponde, y PR en borrador.
