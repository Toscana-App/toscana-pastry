# P12 — Medios del producto: imagen (upload multipart)

Módulo: `web/modules/products` + `web/components/catalog` · Rutas: `/productos/{id}` (admin), `/(portal)` (tienda) · Fase: **5 (P12)**

## Contexto
Cada producto de la tienda (budines, tortas, pasta frola, …) lleva una imagen. El envío es **multipart/form-data** hacia FastAPI (`UploadFile = File(...)`), admin only. La tienda del portal (P11, `odd/tasks/products-storefront.md`) vende **productos** con precio por audiencia; la imagen es parte del contrato de catálogo (`image_url`) y del detalle de tienda (P4 RF-P4-11).

## User story
> Como **administradora**, quiero **subir la foto de cada producto**, para **que el cliente la vea en la tienda antes de pedir**.

**Criterios de aceptación**
- [ ] Subo una imagen (JPEG/PNG/WebP ≤ 15 MB) desde el detalle de producto; veo preview, estado de carga y error con motivo.
- [ ] La tienda recibe siempre un WebP liviano (lado mayor ≤ 2048 px), derecho y sin datos de ubicación (US-IMG-02).
- [ ] Al reemplazar, la tienda muestra la foto nueva enseguida (URL nueva) y la anterior se borra del storage después de guardar el cambio.
- [ ] Puedo quitar la imagen (DELETE → 204); `image_url` queda `null`.
- [ ] Un token de `cliente`/`negocio` no puede subir ni borrar (403).
- [ ] Tipo o tamaño inválido → 422 con motivo; el archivo nunca toca el disco.

## Requerimientos funcionales
- **RF-P12-01**: `POST /api/v1/products/{id}/image` — `multipart/form-data`, campo `file`, **admin only** (403 para `negocio`/`cliente`; 401 sin sesión). Validaciones, en este orden: producto existe (404) → tipo real por **magic bytes** (JPEG/PNG/WebP; el `Content-Type` enviado por el cliente no confunde la validación) → tamaño ≤ 15 MB (422 `image_too_large`, DI4) → dimensiones mínimas 200×200 px (422 `image_too_small`). Lectura con tope (`read_upload_capped`, US-SEC-06). Después se **normaliza** (US-IMG-02, `domain/image_normalize.py`, en `anyio.to_thread` con un limitador propio de 2 a la vez, porque una foto de 40 MP RGBA ocupa unos 160 MB decodificada): más de 40 MP leídos del header → 422 `image_too_large_dimensions` sin decodificar (`Image.MAX_IMAGE_PIXELS` también fijado); WebP animado → 422 `image_animated`; archivo que no decodifica → 422 `image_unreadable`; se aplica la orientación EXIF, se pasa a sRGB RGB/RGBA (CMYK incluido, la transparencia se mantiene), el lado mayor se lleva a 2048 px si lo pasa (DI3) y, si después de achicarla el lado corto queda por debajo de 200 px (una foto muy alargada, por ejemplo 4000×200), → 422 `image_too_small` y se re-encodea a WebP calidad 85 sin EXIF, XMP ni perfil ICC. No se guarda el original. Orden del guardado (US-IMG-01): (1) clave nueva `products/<product_id>/<sha256[:16]>.webp`, con el hash de los bytes normalizados; (2) `storage.put` de la nueva; (3) se actualiza la fila y se commitea; (4) si la DB falla, se borra la clave nueva y la fila no cambia; (5) recién después del commit se borra la clave vieja (si falla, se loguea y la respuesta sigue siendo 201). Una imagen por producto; subir los mismos bytes deja la misma clave. (UC upload)
- **RF-P12-02**: `DELETE /api/v1/products/{id}/image` — **admin only** → 204; primero limpia la fila (`image_url` pasa a `null`) y commitea, después borra el archivo (si falla, se loguea y responde 204). Producto sin imagen → 404.
- **RF-P12-03**: Almacenamiento detrás del puerto `ImageStorage` (`domain/image_storage.py`), elegido por `IMAGE_STORAGE` (`local`: `LocalImageStorage` escribe en `MEDIA_ROOT/<clave>` con escritura atómica, permiso 0644 (lo puede leer Caddy con otro usuario) y fuera del event loop; `s3`: `S3ImageStorage` contra un bucket S3 compatible, Garage en producción, US-IMG-04). Clave versionada `products/<product_id>/<sha256[:16]>.webp` (desde US-IMG-02 todo se guarda como WebP; claves anteriores pueden terminar en `jpg|png`): una clave nunca cambia de contenido. La DB guarda la clave en `products.image_key` (string | null, migración `0031`), **nunca** el binario ni la URL. El directorio vive fuera del bundle y queda gitignoreado.
- **RF-P12-04**: Servicio: `MediaStaticFiles` montado en `/media` en `main.py`, con `Cache-Control: public, max-age=31536000, immutable` y `X-Content-Type-Options: nosniff`. Las respuestas de producto (list, detail, catálogo de audiencia, detalle de tienda) incluyen `image_url` **absoluta**, armada en la lectura con `MEDIA_PUBLIC_BASE_URL` + `/` + clave (dev: `http://localhost:8000/media/...`); sin imagen → `null`. En prod `MEDIA_PUBLIC_BASE_URL` es obligatoria y `https` (el arranque falla si no).
- **RF-P12-07**: Placeholder borroso (US-IMG-06): el upload genera con `make_blur_placeholder` (`domain/image_normalize.py`, en `anyio.to_thread`) un WebP de 16 px en el lado mayor como `data:image/webp;base64,...` (menos de 1 KB) y lo guarda en `products.image_placeholder` (TEXT, null; migración `0032`) en el mismo update que la clave. Reemplazo → placeholder nuevo; DELETE → `null`; editar el producto lo conserva. Toda respuesta con `image_url` (subida, list, detail, catálogo y detalle de tienda) suma `image_placeholder` (string o `null`). El cliente no lo puede mandar (`extra="forbid"` → 422). Fotos subidas antes de `0032` quedan en `null` hasta que se vuelvan a subir o corra el script de US-IMG-05 (DI13).
- **RF-P12-05**: `POST|PATCH /products` **no** acepta imagen en el body JSON (multipart no compite con `extra="forbid"`): la imagen siempre va por su endpoint propio.
- **RF-P12-06**: Límite de tamaño en el request (`api/v1/body_size.py`, US-SEC-06): el resto de la API corta en 6 MiB; solo `POST /api/v1/products/{id}/image` acepta hasta 16 MiB (15 MB de imagen más el sobre del multipart, DI7). Pasado ese tope → 413 con `detail` en español antes de tocar el disco. Si prod tiene un proxy adelante, su tope de body tiene que aceptar lo mismo (PR de deploy).

## Requerimientos no funcionales
- **RNF-P12-01**: Cero ejecución: `/media` solo sirve archivos estáticos (sin listing de directorio, sin intérprete); `nosniff` del edge aplica (security #16/#18). La imagen no es dato sensible: `/media` es público (igual que el catálogo), sin auth.
- **RNF-P12-02**: El nombre de archivo nunca usa el nombre subido por el cliente (solo la clave versionada `products/<product_id>/<hash>.<ext>`); el storage rechaza claves con `..`, absolutas o con `\`: sin colisiones ni path traversal.
- **RNF-P12-03**: En prod, `/media` requiere **volumen persistente** en el contenedor del backend (documentar en el PR de deploy); al reemplazar se borra el archivo viejo después del commit (un huérfano por un borrado fallido no rompe nada y queda logueado).

## Storage en producción: Garage (US-IMG-04)

Decisiones de Gaspar (2026-12-13): DI1 Garage self-hosted (API S3); DI14 el endpoint web se publica con un túnel de Cloudflare; DI15 las fotos usan un subdominio de la tienda solo para imágenes y el bucket se llama igual que ese hostname; DI16 el backend llega a la API S3 por red privada; DI17 backup del bucket con `rclone` al NAS. Lo marcado **(D1)** depende de dónde corra el backend y queda abierto.

En esta guía `fotos.<dominio-tienda>` es el hostname de DI15 (ejemplo; el real lo elige Gaspar). Los comandos son de la guía de inicio de Garage (imagen `dxflrs/garage`); confirmar con `garage --help` de la versión instalada.

1. **Configurar Garage** (`garage.toml`): `[s3_api]` con `s3_region` (por ejemplo `"garage"`) y `api_bind_addr = "[::]:3900"`; `[s3_web]` con `bind_addr = "[::]:3902"` y su `root_domain` (con DI15 no hace falta para elegir el bucket: se elige por su nombre exacto). Si el host no tiene IPv6, usar `0.0.0.0` en vez de `[::]`: con `[::]` la v2.6.0 se cae al arrancar. Un solo nodo no tiene réplica: por eso el paso 7. Antes de crear buckets, darle rol al nodo: `garage status` (ID del nodo), `garage layout assign -z dc1 -c <capacidad> <id>` y `garage layout apply --version 1`.
2. **Bucket**: `garage bucket create fotos.<dominio-tienda>`. El nombre tiene que ser el hostname público exacto, porque el endpoint web elige el bucket por el header `Host`.
3. **Acceso público de lectura**: `garage bucket website --allow fotos.<dominio-tienda>`. Solo sirve objetos por clave exacta: sin listado de directorios ni ejecución.
4. **Access key solo para ese bucket**: `garage key create toscana-backend-fotos` y `garage bucket allow --read --write fotos.<dominio-tienda> --key toscana-backend-fotos` (sin `--owner`). Garage no tiene ACL ni bucket policies: el permiso es por key y bucket, y el backend no manda ACL.
5. **Publicar las fotos (DI14)**: `cloudflared` con un hostname público `fotos.<dominio-tienda>` → `http://<host-de-garage>:3902`, sin abrir puertos del router. En Cloudflare: TLS, caché de `/products/*` (las claves son inmutables) y una regla de headers de respuesta que agregue `X-Content-Type-Options: nosniff`, porque el endpoint web de Garage no lo manda (probado con v2.6.0). `Cache-Control` y `Content-Type` sí los devuelve tal como los guarda el backend, así que no hace falta reescribirlos. La API S3 (3900) y la de admin (3903) **no** se publican.
6. **Backend → API S3 (DI16, (D1))**: por red privada (misma red o Tailscale) a `http://<host-de-garage>:3900`. Si el backend termina fuera de esa red, se publica la API S3 con otro hostname detrás del mismo túnel, siempre con la key del paso 4.
   Variables del backend: `IMAGE_STORAGE=s3`, `S3_ENDPOINT_URL` (paso 6), `S3_REGION` (la misma `s3_region` del paso 1), `S3_BUCKET=fotos.<dominio-tienda>`, `S3_ACCESS_KEY_ID` y `S3_SECRET_ACCESS_KEY` (paso 4), `S3_ADDRESSING_STYLE=path`, `MEDIA_PUBLIC_BASE_URL=https://fotos.<dominio-tienda>`. Con `s3` el arranque falla nombrando cualquiera que falte.
   El cliente corta a los 5 s si no conecta y a los 30 s sin respuesta, con hasta 3 reintentos (modo `standard`). Si Garage no responde, la subida devuelve `503` ("No se pudo guardar la foto. Reintentá en unos minutos.") y la foto anterior queda como estaba. Con `s3` la API no monta `/media`.
   Variable del front en Amplify: `NEXT_PUBLIC_MEDIA_BASE_URL=https://fotos.<dominio-tienda>` (arma `remotePatterns`). Las credenciales **nunca** van en variables `NEXT_PUBLIC_*` ni en Amplify.
7. **Backup (DI17)**: un remote S3 de `rclone` contra la API de Garage con una key propia de solo lectura (`garage key create toscana-backup-fotos` y `garage bucket allow --read fotos.<dominio-tienda> --key toscana-backup-fotos`) y un `rclone sync` periódico (cron o timer) del bucket a una carpeta del NAS. Entra en US-SEC-21.
8. **Chequeo**: subir una foto desde el admin y correr `curl -sI https://fotos.<dominio-tienda>/products/<id>/<hash>.webp`: `200`, `content-type: image/webp`, `cache-control: public, max-age=31536000, immutable` y `x-content-type-options: nosniff`. Un path que no existe → `404`, y `/` no lista nada. La API S3 sin firma → `403`.
9. **Volver a disco local**: `IMAGE_STORAGE=local` y `MEDIA_PUBLIC_BASE_URL` de vuelta a `https://<backend>/media`. Las fotos subidas a Garage no se copian solas: las filas apuntan a claves que el disco no tiene hasta copiarlas (por ejemplo `rclone copy` del bucket a `MEDIA_ROOT`). Mover las fotos ya cargadas es US-IMG-05.

## Migración de fotos existentes (US-IMG-05)

Las fotos subidas antes de US-IMG-02 quedaron como `products/<id>.<ext>` (o `products/<id>/<hash>.<jpg|png>` si se subieron con US-IMG-01) en el disco del servidor, sin normalizar. `backend/scripts/migrate_product_images.py` las pasa al formato nuevo: lee cada original, lo normaliza a WebP, lo sube al storage configurado con la clave `products/<id>/<hash>.webp`, guarda el placeholder borroso (US-IMG-06) y apunta la fila a la clave nueva, con un commit por producto. **Los originales no se borran** (DI12).

1. **Backup antes** (US-SEC-21): la base y la carpeta `MEDIA_ROOT`.
2. **Variables**: las mismas del backend que va a servir las fotos: `DATABASE_URL`, `IMAGE_STORAGE` (y las `S3_*` si es `s3`) y `MEDIA_PUBLIC_BASE_URL`. Se validan igual que al arrancar la app. Los originales se leen de `MEDIA_ROOT`, o de la carpeta que se pase con `--source` (por ejemplo, una copia del disco viejo).
3. **Primero en modo prueba**, desde `backend/`: `uv run python scripts/migrate_product_images.py --dry-run`. No escribe nada: dice qué fotos migraría y cuáles faltan.
4. **Corrida real**: el mismo comando sin `--dry-run`. Se puede repetir: lo que ya está al día no se toca. Guardar la salida.
5. **Leer el reporte**:
   - **Migradas**: producto, clave vieja y clave nueva.
   - **Placeholder agregado**: ya eran WebP normalizados (subidos entre el deploy de US-IMG-02 y el de US-IMG-06) y les faltaba el placeholder. Mantienen su clave; solo se sube el mismo archivo al storage (por si es `s3` y el bucket no lo tiene) y se guarda el placeholder.
   - **Ya al día**: ya tenían una clave `.webp` versionada y placeholder.
   - **Sin archivo**: la fila apunta a un original que no está en la carpeta. La fila queda igual; hay que volver a subir esa foto desde el admin.
   - **Con error**: el original no se pudo normalizar (por ejemplo, es más chico que 200 px o está dañado), no se pudo escribir en el storage o la base, o un admin subió otra foto mientras corría el script (gana la del admin). La fila queda como estaba.

   Si hubo alguno sin archivo o con error, el script termina con código 1.

   Si la subida al storage anda pero falla el `UPDATE` de la fila, el objeto nuevo queda huérfano en el storage (la fila sigue apuntando al original). No rompe nada: al volver a correr el script, la clave sale del contenido, así que es la misma y se reutiliza ese objeto.
6. **Verificar** en la tienda que se vean las fotos. Recién ahí se puede decidir si se borran los originales (paso aparte, cuando Gaspar lo confirme).

Las fotos con clave `.webp` pero sin placeholder también se procesan: si el archivo ya está normalizado solo se agrega el placeholder; si no (un WebP subido tal cual con US-IMG-01), se normaliza a una clave nueva. Los archivos se leen de `--source` (o `MEDIA_ROOT`): si alguna foto ya vive solo en Garage, copiarla antes a esa carpeta (por ejemplo `rclone copy` del bucket); si no está, sale como "Sin archivo".

## API (resumen — detalle en `api_endpoints.md` §FASE 1)
| Método | Ruta | Respuesta | Códigos |
|---|---|---|---|
| POST | `/api/v1/products/{id}/image` | `{image_url}` | 201 / 401 / 403 / 404 / 422 / 413 |
| DELETE | `/api/v1/products/{id}/image` | — | 204 / 401 / 403 / 404 |

## Tareas
- [ ] Backend: `image_url` en `ProductORM` (migración `0009` junto con `available`); validación de magic bytes (lectura de los primeros bytes — sin dependencia extra); endpoints admin; mount `StaticFiles` en `main.py`; `backend/media/.gitkeep` + `.gitignore`.
- [ ] Frontend: uploader en `modules/products` (FormData vía `apiFetch` — ya soporta FormData sin `Content-Type` explícito, `src/lib/api.ts`; preview local, reemplazo, borrado con confirmación); `image_url` en `types.ts`; card del portal con imagen (o placeholder).
- [ ] Tests: 201 + WebP guardado y `image_url` persistida; PNG 3000×2000 → WebP 2048×1365; JPEG con GPS → guardado sin EXIF; 422 animado, ilegible y > 40 MP; 422 tipo inválido (GIF y binario con `Content-Type` falsificado); 422 > 15 MB; 422 dimensiones < 200×200; 403 con token de `cliente`; reemplazo borra el archivo anterior; DELETE limpia `image_url` y el archivo.

## UI (Chakra v3 + DESIGN.md)
- Zona de imagen sobre los tabs: frame 4:3, placeholder "Sin imagen", overlay con acciones "Cambiar" / "Quitar" (quitar con diálogo de confirmación, es irreversible); input `file` oculto con `accept="image/jpeg,image/png,image/webp"` y `aria-label`.
- Estados: spinner de carga sobre el frame; error inline con motivo ("Solo JPEG, PNG o WebP · máx. 15 MB") + CTA "Reintentar"; éxito: preview + badge "Actualizada".
- En la tienda: `next/image` con `aspectRatio 4/3`, `loading="lazy"`, placeholder de marca si `image_url` es null.
