# Sesión y permisos

Requerimientos en [p01](../specs/p01_auth.md). Código en `backend/src/api/v1/auth/`, `backend/src/domain/auth/` y
`frontend/src/contexts/AuthContext.tsx`.

## Cómo se entra

| Método | Notas |
|---|---|
| Google | ID token con nonce de un solo uso. La identidad es el `google_id`, no el email |
| Email y contraseña | Argon2, fuerza mínima con zxcvbn y bloqueo temporal por intentos fallidos |
| Recuperar contraseña | Enlace por mail con token de un solo uso, guardado como hash. La respuesta 202 sale antes del envío (background, sesión propia); sin mail configurado responde 503 |

El enlace mágico figura en las specs, pero no está implementado.

## Sesión

- Dos cookies `HttpOnly`, `Secure`, `SameSite=Strict`: acceso (JWT corto) y renovación, limitada a `/api/v1/auth`.
- La renovación rota en cada uso. Reutilizar una vieja fuera del margen de gracia revoca toda la familia.
- El frontend no lee ni guarda tokens. `lib/api.ts` renueva una vez ante un 401 y, si falla, avisa que la sesión terminó.
- `get_current_user` también acepta `Authorization: Bearer`; el frontend no lo usa y el código nuevo no debe depender de eso.

## Límites de uso

Toda ruta que **sin sesión** envía mails, crea cuentas, comprueba una credencial o escribe en la base lleva su propio
limitador. Excepciones actuales: el webhook de Mercado Pago, protegido por firma, y el cierre de sesión. El límite por IP no
alcanza contra quien usa muchas: el login suma un bloqueo por email.

## Elegir el permiso de un endpoint

| Dependencia | Deja pasar | Usarla para |
|---|---|---|
| `require_admin` | Solo admin | Gestión. Es la opción por defecto ante la duda |
| `require_role(...)` | Los roles listados | Carrito, direcciones, listas de precios |
| `require_admin_or_audience` | Admin, o cualquier rol si pide una audiencia | Lecturas del catálogo |
| `get_current_user` | **Cualquier sesión** | Solo datos propios, comprobando el dueño |
| ninguna | Cualquiera | Solo rutas de `PUBLIC_ROUTES` |

- **Objeto ajeno**: comprobar que pertenece al usuario y responder igual que si no existiera.
- **Precios**: la audiencia sale del rol con `resolve_audience`. Un rol que pide la lista del otro se rechaza.
- **Contadores y filtros** respetan la misma visibilidad que el listado: un número también filtra información.

## Segunda barrera: RLS

Al validar la sesión, el backend fija usuario y rol en la conexión, y Postgres filtra filas en carrito, direcciones,
pedidos y solicitudes de negocio. Es defensa extra: no reemplaza el control en el endpoint. Un proceso sin usuario
(webhook, tarea periódica) necesita su propio contexto acotado. Detalle en [database](../database/README.md#rls).

## En el frontend

`ProtectedRoute` y el layout `_portal` ordenan la navegación; no protegen datos. Para volver tras el login se usa
`safeRedirectTarget`, que descarta destinos fuera del sitio.

## Tests obligatorios

Sin sesión (401), rol equivocado (403), objeto de otro usuario y, si hay precios, los dos roles de cliente.
Modelos para copiar: `test_admin_rbac_matrix.py` y `test_audience_rbac_matrix.py`, en `backend/tests/integration/api/`.
