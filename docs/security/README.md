# Seguridad

Los 20 controles están en [`security.md`](../specs/security.md). Esa spec mezcla lo implementado con lo planificado y
cita archivos que no existen: antes de dar un control por cumplido, buscar su código y su test.

El repo es **público**: ni secretos, ni datos personales, ni capturas con datos reales.

## Controles con código que los respalda

| Control | Dónde se aplica |
|---|---|
| Todo cerrado por defecto | `test_public_routes_allowlist.py` |
| Aislamiento de clientes en la base | [Políticas RLS](../database/README.md#rls); `test_rls_policies.py` |
| Rol de base sin privilegios | `assert_restricted_role` en `backend/src/data/db.py` |
| Configuración insegura no arranca | `validate_for_startup` en `backend/src/core/config.py` |
| Secretos fuera del navegador | `frontend/src/public-env.test.ts` y búsqueda en el build |
| Límites de uso | `backend/src/api/v1/rate_limit.py`, en memoria |
| Tope de tamaño de cuerpo y archivos | `body_size.py` y `uploads.py`, en `backend/src/api/v1/` |
| Errores sin información interna | `backend/src/api/v1/unhandled_errors.py` |
| Redirecciones y enlaces externos | `safeRedirectTarget`, `toTrustedCheckoutUrl` |
| Cabeceras HTTP del sitio | `frontend/openship.json` |

**Todavía no existen**: cifrado por campo de teléfono y email, captcha y CSP del sitio. No describirlos como activos.

## Revisar en cada cambio

- [ ] El endpoint comprueba rol **y** dueño del objeto.
- [ ] Todo texto, lista y número de entrada tiene tope.
- [ ] La respuesta devuelve solo lo que ese rol necesita: sin costos, márgenes ni la otra lista de precios.
- [ ] Los archivos se validan por contenido y su nombre no lo elige el cliente.
- [ ] El texto de usuarios que sale a un CSV pasa por `csv_safe`.
- [ ] Los enlaces públicos no se pueden adivinar, vencen o se revocan, y llevan `no-store`.
- [ ] Los logs no tienen tokens, contraseñas, CUIT, teléfonos ni emails.
- [ ] Una dependencia nueva está justificada y aprobada.

## Datos personales

Hay datos de personas en cuentas, clientes, direcciones, pedidos, presupuestos, consultas, solicitudes de negocio,
facturas, comprobantes de transferencia y documentos ARCA. Agregar otro obliga a revisar la
[política de privacidad](../specs/legal_privacy_policy.md).

## Si se filtra un secreto

Avisar enseguida, revocarlo en el proveedor y reemplazarlo. Borrarlo del último commit no alcanza: ya es público.
No abrir un issue público con una vulnerabilidad.
