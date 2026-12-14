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
- **RF-P12-03**: Almacenamiento detrás del puerto `ImageStorage` (`domain/image_storage.py`), elegido por `IMAGE_STORAGE` (hoy solo `local`: `LocalImageStorage` escribe en `MEDIA_ROOT/<clave>` con escritura atómica, permiso 0644 (lo puede leer Caddy con otro usuario) y fuera del event loop). Clave versionada `products/<product_id>/<sha256[:16]>.webp` (desde US-IMG-02 todo se guarda como WebP; claves anteriores pueden terminar en `jpg|png`): una clave nunca cambia de contenido. La DB guarda la clave en `products.image_key` (string | null, migración `0031`), **nunca** el binario ni la URL. El directorio vive fuera del bundle y queda gitignoreado.
- **RF-P12-04**: Servicio: `MediaStaticFiles` montado en `/media` en `main.py`, con `Cache-Control: public, max-age=31536000, immutable` y `X-Content-Type-Options: nosniff`. Las respuestas de producto (list, detail, catálogo de audiencia, detalle de tienda) incluyen `image_url` **absoluta**, armada en la lectura con `MEDIA_PUBLIC_BASE_URL` + `/` + clave (dev: `http://localhost:8000/media/...`); sin imagen → `null`. En prod `MEDIA_PUBLIC_BASE_URL` es obligatoria y `https` (el arranque falla si no).
- **RF-P12-07**: Placeholder borroso (US-IMG-06): el upload genera con `make_blur_placeholder` (`domain/image_normalize.py`, en `anyio.to_thread`) un WebP de 16 px en el lado mayor como `data:image/webp;base64,...` (menos de 1 KB) y lo guarda en `products.image_placeholder` (TEXT, null; migración `0032`) en el mismo update que la clave. Reemplazo → placeholder nuevo; DELETE → `null`; editar el producto lo conserva. Toda respuesta con `image_url` (subida, list, detail, catálogo y detalle de tienda) suma `image_placeholder` (string o `null`). El cliente no lo puede mandar (`extra="forbid"` → 422). Fotos subidas antes de `0032` quedan en `null` hasta que se vuelvan a subir o corra el script de US-IMG-05 (DI13).
- **RF-P12-05**: `POST|PATCH /products` **no** acepta imagen en el body JSON (multipart no compite con `extra="forbid"`): la imagen siempre va por su endpoint propio.
- **RF-P12-06**: Límite de tamaño en el request (`api/v1/body_size.py`, US-SEC-06): el resto de la API corta en 6 MiB; solo `POST /api/v1/products/{id}/image` acepta hasta 16 MiB (15 MB de imagen más el sobre del multipart, DI7). Pasado ese tope → 413 con `detail` en español antes de tocar el disco. Si prod tiene un proxy adelante, su tope de body tiene que aceptar lo mismo (PR de deploy).

## Requerimientos no funcionales
- **RNF-P12-01**: Cero ejecución: `/media` solo sirve archivos estáticos (sin listing de directorio, sin intérprete); `nosniff` del edge aplica (security #16/#18). La imagen no es dato sensible: `/media` es público (igual que el catálogo), sin auth.
- **RNF-P12-02**: El nombre de archivo nunca usa el nombre subido por el cliente (solo la clave versionada `products/<product_id>/<hash>.<ext>`); el storage rechaza claves con `..`, absolutas o con `\`: sin colisiones ni path traversal.
- **RNF-P12-03**: En prod, `/media` requiere **volumen persistente** en el contenedor del backend (documentar en el PR de deploy); al reemplazar se borra el archivo viejo después del commit (un huérfano por un borrado fallido no rompe nada y queda logueado).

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
