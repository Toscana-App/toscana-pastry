# API

REST bajo `/api/v1`, un paquete por funcionalidad en `backend/src/api/v1/`. Las reglas para escribir endpoints están en
[`api-design.md`](../../.claude/rules/api-design.md) y [`fastapi.md`](../../.claude/rules/fastapi.md).

## Cuál es el contrato

1. El código y `/docs` (OpenAPI, solo con `ENVIRONMENT=dev`) dicen lo que la API hace.
2. [`api_endpoints.md`](../specs/api_endpoints.md) es el contrato previsto, por fases. Se actualiza al agregar o cambiar
   un endpoint, pero sus convenciones generales son del plan original: no hay `slowapi`, `tenant_id` ni `problem+json`
   como formato común.

No hay tipos generados: `types.ts` y `schema.ts` del frontend repiten el contrato a mano, así que ambos lados cambian en el mismo PR.

## Lineamientos

- **Router fino**: parsear, autorizar, llamar al dominio, traducir errores.
- **Todo requiere sesión** salvo lo que figura en `PUBLIC_ROUTES`
  (`backend/tests/integration/api/test_public_routes_allowlist.py`). Una ruta pública nueva se agrega ahí con su motivo.
- **Elegir el permiso a conciencia**: tener sesión no es tener permiso. Ver [auth](../auth/README.md).
- **Entrada cerrada**: `extra="forbid"`, tope en cada texto y lista, enums para valores cerrados.
- **Errores**: `HTTPException` con `detail` en español, porque el usuario lo lee tal cual. Si el frontend tiene que
  distinguir el caso, se suma un campo `code`.
- **Reintentos**: crear un pedido del portal e iniciar su pago exigen el header `Idempotency-Key`.
- **Listados**: filtro, orden y paginación en la consulta, con un desempate único en el orden para no repetir ni saltear filas.

## Tipos que viajan

| Tipo | En JSON | Ejemplo |
|---|---|---|
| `Money` | Entero, en centavos | `310050` es $3.100,50 |
| `Qty` | Texto decimal | `"1.250"` |
| `Pct` | Texto decimal | `"40"` es 40 % |

Definidos en `backend/src/api/v1/money.py`.

## Códigos

`401` sin sesión · `403` rol equivocado · `404` no existe · `409` conflicto o carrera perdida · `413` cuerpo muy grande ·
`422` dato inválido o regla de negocio · `429` límite de uso, con `Retry-After` · `503` servicio externo caído o consulta
demasiado lenta. El código nuevo no usa `400`: un dato
inválido es `422`. Quedan casos anteriores en el router de sesión (email ya registrado y token de recuperación inválido);
el frontend puede depender de ellos, así que no se cambian de paso.

Un error no controlado responde 500 con un `error_id`; la traza queda en el log con ese mismo código.

## Salud

`GET /health` dice que el proceso vive. `GET /ready` comprueba la base y responde 503 si no contesta. Ninguna lleva `/api/v1`.
