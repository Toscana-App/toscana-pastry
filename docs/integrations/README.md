# Integraciones

Un servicio externo entra por un puerto en `backend/src/domain/` y un adaptador en `backend/src/data/`. Las excepciones
están marcadas en la tabla.
Cobros y facturas están en [payments](../payments/README.md).

| Servicio | Puerto | Adaptador | Si falta o falla |
|---|---|---|---|
| Resend (mail) | `domain/email.py` | `data/mail/` | Recuperar contraseña responde 503 |
| `pdfgenerator` | `domain/pdf.py` | `data/pdf/client.py` | 503 en la descarga |
| WhatsApp | `domain/whatsapp_provider.py` | Enlace `wa.me`; no llama a ninguna API | |
| Imágenes de producto | `domain/image_storage.py` | `data/storage/`: disco o S3 | 503 al subir |
| `arca-processor` | Sin puerto de dominio: el backend reenvía cada llamada y agrega el token | `data/arca/processor_client.py` | 503 solo en documentos ARCA |
| Mercado Pago | `domain/checkout_provider.py` | `data/payments/mercadopago.py` | 502 al iniciar el pago; se puede reintentar |
| `arca-service` | `AfipClient` en `domain/invoicing.py` | `data/invoicing/arca_service_client.py` | 503 al facturar |
| Google Identity | `domain/auth/google.py` | `google-auth` | Queda el acceso con contraseña |
| Google Analytics 4 | | `frontend/src/lib/analytics.ts` | Sin medición |

## Lineamientos para un adaptador

1. **Traducir todos los errores**, también los de red y tiempo agotado, a un error del dominio. Un `httpx` crudo no sale de `data/`.
2. **Tiempo máximo y tope de respuesta** con constantes con nombre.
3. **Reusar el cliente** `httpx.AsyncClient` y cerrarlo al apagar la API.
4. **Falta de configuración**: la función se degrada con un 503 claro, no con un 500. Si es indispensable en producción, se
   valida en `validate_for_startup()`.
   Un grupo de credenciales se define completo o vacío: a medias es un error de configuración.
5. **Reintentar solo lo que es seguro repetir.**
6. **Nada de secretos ni datos personales** en logs o mensajes de error.
7. **Contrato entre servicios propios**: se prueba con el payload exacto que envía el backend contra el modelo del receptor.
8. **En los tests nunca se llama al servicio real**: `httpx.MockTransport` o `dependency_overrides`.

## Particularidades

- **WhatsApp** es el canal real de venta: el sistema arma el mensaje y el enlace, y registra el envío. El bot entrante de
  [p10](../specs/p10_whatsapp.md) no está en este repo.
- **PDF de presupuesto**: enlace firmado que vence, sin sesión. `pdfgenerator` recibe todo en el pedido y no accede a la base.
- **QR de entrega**: token propio guardado en la base, revocado al entregar. No muestra datos personales.
- **Imágenes**: se valida el contenido, se normalizan al subir y su clave sale del contenido, así que la URL se puede
  guardar en caché para siempre.
- **`arca-processor`** guarda sus datos en SQLite, en su propio volumen: necesita su propio respaldo.
