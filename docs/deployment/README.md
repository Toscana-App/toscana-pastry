# Despliegue

El pipeline de GitHub Actions verifica, pero **no despliega**. Mergear a `main` no publica por sí solo el backend ni
aplica migraciones.

## Qué se publica

| Pieza | Cómo |
|---|---|
| `frontend/` | OpenShip construye y sirve `dist/`, según `frontend/openship.json`. Pasos en su [README](../../frontend/README.md#hosting) |
| `backend/` | Sin `Dockerfile` ni definición de despliegue en el repo |
| `pdfgenerator/` | Ídem |
| `arca-service/` | `Dockerfile` y servicio en el compose de la raíz |
| `arca-processor/` | `Dockerfile` y compose propio |

Las `VITE_*` quedan fijas al compilar: cambiar una exige volver a construir el sitio.

## Antes de publicar el backend

1. **Variables**: `ENVIRONMENT=prod` exige secretos propios y fuertes, `DATABASE_URL`, orígenes `https` exactos, webhook de
   Mercado Pago, `arca-service` y URL pública de imágenes. Si falta algo, la API no arranca y dice qué.
2. **Base nueva**: correr `backend/scripts/init_schema.py` como dueño y después las migraciones de roles y RLS que indica ese script.
3. **Base existente**: aplicar en orden las migraciones pendientes, con respaldo previo. No hay registro automático de cuáles se aplicaron.
4. **Rol**: conectar la API como `toscana_app`, nunca como superusuario.
5. **Proxy**: uvicorn necesita `--proxy-headers` y `FORWARDED_ALLOW_IPS` con la IP del proxy. Sin eso, todos los usuarios
   comparten el mismo límite de uso.
6. **Red**: la base y los tres servicios auxiliares no se exponen a internet.
7. **Mails de estado del pedido** (US-MAIL-01, [ADR 0009](../adr/0009-order-status-email-outbox.md)): `RESEND_API_KEY`,
   `EMAILS_FROM_EMAIL`, `PUBLIC_APP_URL` (link a Mis pedidos), `PUBLIC_BASE_URL` (link de baja) y
   `ORDER_EMAILS_ENABLED=true`. Para que el aviso de la cancelación a 24 h sin pago salga a tiempo, también
   `PAYMENT_EXPIRY_SWEEP_ENABLED=true`. SPF, DKIM y DMARC del dominio remitente en Resend: pendientes de la info de
   producción (D1); sin ellos los mails pueden caer en spam.

## Orden

Migración compatible con la versión actual → backend → frontend. Volver el código atrás no deshace una migración.

Nada de esto es atómico: la versión anterior sigue atendiendo mientras se publica, y quien tenía el sitio abierto sigue
usando el frontend viejo contra la API nueva. Por eso se agrega primero y se quita en una entrega posterior, tanto en
columnas como en campos de la API.

## Después

- `GET /ready` responde 200.
- Un enlace profundo del sitio, como `/contact`, responde 200 con las cabeceras de seguridad.
- Login, catálogo con cada rol de cliente y un pedido de prueba.

## Cada PR con pasos manuales

Lleva una "Checklist de despliegue" con los comandos en orden. Es el único registro de lo que hay que hacer en producción.
