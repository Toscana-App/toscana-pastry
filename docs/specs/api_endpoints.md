# Endpoints API — FastAPI (plan por fases P1–P10)

> Documento de **planificación** de la superficie REST. Cada endpoint queda con método, ruta, propósito, payload/respuesta, auth, códigos y notas.
> Stack: FastAPI + SQLAlchemy (async) + Postgres + Pydantic v2. Contratos generados a TS en CI (OpenAPI).
> Fuente: `master_plan.md` §2 (mapeo) + tareas de cada `pXX_*.md`.
> Estado: **propuesta** — pendiente de revisión por Gaspar antes de Fase 0.

---

## 0. Convenciones transversales (se aplican a TODOS los endpoints)

| Aspecto | Regla |
|---|---|
| Versionado | Prefijo `/api/v1`. Rompes → `/api/v2`. |
| Base | `https://<host>/api/v1` (TLS forzado, HSTS). |
| Multi-tenancy | `tenant_id` **inyectado por dependencia** desde la sesión. NUNCA lo acepta el cliente en body/query. Middleware + repositorio verifican el scope. |
| Auth | JWT en cookie `httpOnly; Secure; SameSite=Strict`. Dependencia `get_current_user` → `(user, tenant)`. Endpoints públicos marcados explícitamente. |
| Paginación | `?page` (1-based) + `?page_size` (default 50, max 200). Respuesta envuelta: `{ "items": [...], "total": N, "page": n, "page_size": n }`. |
| Filtros | Query params (`q`, `status`, `category`, `from`, `to`). Búsqueda `q` case/acento-insensitive (pg_trgm). |
| Errores | Envelope `application/problem+json`: `{ "type", "title", "status", "detail", "errors": [ {field, msg} ] }`. 422 para validación de schema (FastAPI), 409 para conflictos de negocio. |
| Idempotencia | Header `Idempotency-Key` obligatorio en: `purchase/redeem`, `orders/` (creación portal), `orders/{id}/status` (confirmar), `budgets/{id}/send`, `orders/{id}/payment` (iniciar pago MP). Re-intento con misma key = mismo resultado. |
| Rate limiting | `slowapi`: `auth/*` y formularios públicos con tope por IP+email (ver §F0/F4). |
| Anti-spam | hCaptcha en `auth/magic-link` (público) y contacto. Honeypot oculto. |
| Login Google | Flujo GIS **ID token** (no authorization-code): `sub` → `google_id` (identidad, nunca email); nonce server-issued de un solo uso; `email_verified`; **link solo tras re-auth** (`magic-link` → `verify` con `purpose=google_link`); Google no crea cuentas. `GOOGLE_CLIENT_ID` público; client secret inexistente en la app. (skill `google-signin`) |
| Dinero | El dominio opera con `Decimal` + `ROUND_HALF_UP` al paso configurado. En la API el dinero viaja como **entero de centavos** (310050 = $3.100,50); se rechaza con 422 cualquier string, float o bool. Cantidades (`Qty`) y porcentajes (`Pct`) viajan como string decimal. |
| OpenAPI | `GET /openapi.json` + docs `/docs` (FastAPI) — **fuente** de los tipos TS de `web/lib`. En producción: cerrados o detrás de auth (security #12). |
| Links públicos | Dos familias: PDF de presupuesto (HMAC sin estado, `PUBLIC_BASE_URL`) y QR de entrega de pedido (token `uuid4` en base, `PUBLIC_APP_URL`, revocado al entregar). Ambos con rate limit por IP, `no-store` y mensaje genérico ante token inválido. El QR no expone PII: sólo código y estado, y muere como link de seguimiento al entregar. |
| RLS | Postgres **Row-Level Security** en toda tabla de tenant; `set_config('app.tenant_id')` por transacción. Objeto de otro tenant → 404 (security #4, #7). |
| Queries | Solo SQLAlchemy con **bind parameters**; prohibido SQL concatenado (security #13). |
| Validación | Pydantic v2 estricto: allow-lists (`unit`, `status`, `reason`), longitudes máximas, bordes de montos; `extra="forbid"` en todos los esquemas (security #8, #14). |
| Campos computados | `price`, `total`, `breakdown`, `seq`, `stock_qty`, `status` = **solo-escritura del servidor** (motor de precio + secuencias Postgres). Nunca llegan del cliente (security #8). |
| Cifrado | Fernet en `customer.phone`/`customer.email` (rotación doble clave); tokens de auth **solo como hash SHA-256**, ≥256 bits (security #5, #10). |
| Sesión | JWT httpOnly con **TTL corto (15–30 min) + rotación** en verify; logout invalida server-side (security #9). |
| Datos devueltos | Schemas **Response** explícitos; `costs`/`breakdown`/margen **solo** al usuario del tenant — nunca en PDF ni WhatsApp (security #17). |
| Archivos | v1 **sin uploads de usuario**, con la excepción del **upload de imagen de producto** (P12: multipart admin-only, magic bytes JPEG/PNG/WebP, ≤5 MB, nombre de archivo por id, servido en `/media` sin auth); PDF solo autenticado o URL firmada (expiración ≤ 1 h, single-use) (security #16). |
| Headers / HTTPS | Edge (Caddy): HSTS preload, CSP, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`; TLS con redirect 301 (security #18, #19). |
| Secrets | Cero `NEXT_PUBLIC_*`; Postgres en red interna con usuario dedicado (sin puerto expuesto); `gitleaks` en repo y en el build (security #1–3). |
| Dependencias | `pip-audit` + `pnpm audit` en CI (fail on high) + Dependabot; lockfiles comprometidos (security #20). |

### Rate limiting por endpoint (`slowapi` — security #11)
| Endpoint | Límite | Exceso |
|---|---|---|
| `POST /auth/magic-link` | 3/h por email · 10/h por IP | 429 + `Retry-After` |
| `POST /auth/verify` | 10/h por IP | 429 |
| `GET /auth/google/nonce` | 60/h por IP | 429 |
| `POST /auth/google/signin` | 10/h por IP | 429 |
| `POST /auth/purchase/redeem` | 5/h por IP | 429 |
| `POST /auth/google/link` | 10/h por usuario | 429 + `Retry-After` |
| `POST /auth/login` | **10 fallos en 1 h → lockout 1 h** por email para clientes desconocidos (todas las IPs comparten el cupo) y aparte por navegador de confianza (cookie `login_device`) · intentos en vuelo cuentan · 30/h por IP | 429 + `Retry-After` |
| `POST /auth/register` | 10/h por IP | 429 + `Retry-After` |
| `POST /auth/password-recovery` | 5/h por IP | 429 + `Retry-After` |
| `POST /auth/reset-password` | 10/h por IP | 429 + `Retry-After` |
| `GET /auth/me`, `POST /auth/refresh`, `POST /auth/logout` | sin límite (US-SEC-04) | — |
| `POST /contact` (si existe) | 5/h por IP | 429 |
| `POST /ingredients/import` | 10/h por usuario | 429 |
| Todas las escrituras (POST/PATCH/DELETE) | 60/min por usuario | 429 |
| Global (todas las rutas) | 300/min por IP | 429 |

Headers en cada respuesta: `X-RateLimit-Limit`, `X-RateLimit-Remaining`; en 429 agrega `Retry-After`.
Protección contra bots (security #12): hCaptcha server-side en `magic-link` (y contacto) + honeypot oculto; webhook de WhatsApp con verificación de firma y dedupe.

### Estructura de routers (un `APIRouter` por módulo)
```
api/presentation/routers/
├── system.py      # health/ready
├── auth.py        # F0
├── tenant.py      # F0 (info) + F1 (settings)
├── ingredients.py # F1
├── products.py    # F1
├── customers.py   # F2
├── orders.py      # F2
├── budgets.py     # F3
├── pdf.py         # F3
└── webhooks.py    # F3/F4 (whatsapp)
```

---

## FASE 0 — Fundaciones
> Objetivo: staging vivo con login. 10 endpoints core.

### System
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/health` | Liveness (sin dependencias). | — → `{"status":"ok"}` | 200 | Sin auth. Para probe de contenedor. |
| GET | `/api/v1/ready` | Readiness (chequea DB). | — → `{"status":"ready","db":true}` | 200/503 | 503 si DB caído. Sin auth. |

### Auth (P1)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/auth/magic-link` | Solicita magic link por email. | `{email, captcha?}` → `{"sent":true}` | 202 | **Siempre 202** (evita enumeración). TTL 15 min. Rate: 3/hora por email. hCaptcha. |
| POST | `/api/v1/auth/verify` | Verifica token del link → sesión. | `{token}` → `{user, redirect}` + cookie httpOnly | 200 / 400 | Token un solo uso. Si cuenta nueva → `redirect=/onboarding/tenant`. Si ya hay sesión → `redirect=/`. Si `purpose=google_link` → completa el enlace Google y emite sesión. Rate: 10/ip. |
| GET | `/api/v1/auth/google/nonce` | Nonce GIS pre-auth para el botón Google. | — → `{nonce}` + cookie pre-auth httpOnly | 200 | Público. Nonce server-issued, TTL ≈ 5 min, **un solo uso**. Rate: 60/ip. |
| POST | `/api/v1/auth/google/signin` | Login GIS: verifica ID token y resuelve identidad/enlace. | `{credential}` → `{user?, state?}` + cookie sesión | 200 / 401 | Público (login-CSRF: `Sec-Fetch-Site` same-origin, fail-closed, **antes** de verificar). Verifica JWKS, `aud`, `iss`, `exp`, `email_verified`, nonce == cookie (pop, un solo uso). Estados: `no_account` (no crea — registro gated por compra) / `needs_reauth` (link pendiente vía `magic-link` + `verify`) / sesión. Rate: 10/ip. |
| POST | `/api/v1/auth/purchase/redeem` | Canjea token de compra (idempotente). | `{token}` → `{user, tenant}` | 201 / 409 | Crea user+tenant. Doble canje = 409. Header `Idempotency-Key`. |
| POST | `/api/v1/auth/register` | Registro público email+password. | `{email, password (8..72), first_name?}` → `{user_id, email, role, google_id?}` + cookies httpOnly | 201 / 400 / 422 | 201 + sesión. Email ya registrado → 400 `email_already_registered`. Rol siempre `customer` (RF-P1-14). |
| POST | `/api/v1/auth/login` | Login email+password (reemplaza el bootstrap de dev, RF-P1-13 superado). | `{email, password}` → `{user_id, email, role, google_id?}` + cookies httpOnly | 200 / 401 / 429 | Verificación argon2id (rehash transparente). 401 genérico (email inexistente / password mal / cuenta solo-Google), timing igualado con hash dummy. Fuerza bruta: **10 fallos en 1 h → lockout 1 h** (RF-P1-20/21/24): un cupo por email (normalizado) para todos los clientes desconocidos y un cupo aparte por navegador con cookie `login_device` válida para ese email, así un atacante no bloquea al dueño en su navegador. 429 + `Retry-After` (segundos exactos restantes). Éxito → setea `login_device` (HttpOnly, Secure, SameSite=Strict, path `/api/v1/auth`, 90 días; atada al hash de contraseña vigente, un cambio de contraseña la invalida). Estado in-memory por proceso, acotado (deuda multi-worker declarada). Rate global: 30/120 s por IP, 429 también con `Retry-After`. |
| POST | `/api/v1/auth/password-recovery` | Solicita link de reset por email. | `{email}` → `{"sent":true}` | 202 / 503 | **Siempre 202** (evita enumeración). Token ≥256 bits, solo como hash SHA-256, TTL 1 h, single-use. Mail: Resend. Sin `RESEND_API_KEY` → 503 `mail_not_configured` (estado global). |
| POST | `/api/v1/auth/reset-password` | Restablece password con token del link. | `{token, new_password (8..72)}` → `{"reset":true}` | 200 / 400 | Token un solo uso; inválido/expirado/usado → 400 `invalid_token` genérico. Éxito → nuevo hash + revocación de todas las sesiones activas del user + **desbloquea el login de ese email** y setea `login_device` en ese navegador (RF-P1-25). |
| POST | `/api/v1/auth/logout` | Invalida la sesión. | — → `204` | 204 | Borra/invalidate token (todos los dispositivos). |
| GET | `/api/v1/me` | Perfil del usuario actual. | — → `{user, tenant_id}` | 200 / 401 | |
| PATCH | `/api/v1/me` | (opcional) actualiza perfil. | `{display_name?}` → `{user}` | 200 | |
| GET / PATCH | `/api/v1/profile` | Datos del cliente y preferencia `order_status_emails` (US-MAIL-01). | PATCH `{first_name?, last_name?, birthdate?, phone?, order_status_emails?: bool}` → perfil | 200 / 401 / 422 | `order_status_emails` es `true` por defecto; `false` frena también los avisos ya en cola (se mira al despachar). Booleano estricto: `"no"` → 422. Campo extra → 422. El PATCH escribe solo los campos que recibe (no pisa una baja hecha al mismo tiempo); pasar `order_status_emails` de `false` a `true` guarda `order_emails_enabled_at`. |

### Tenant (onboarding P1)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/tenant` | Alta de negocio (onboarding 3 campos). | `{name*, currency(=ARS), city?}` → `{tenant}` | 201 | Si ya existe para el usuario → 409. |
| GET | `/api/v1/tenant` | Info del tenant. | — → `{tenant}` | 200 / 404 | |
| PUT | `/api/v1/tenant` | Actualiza nombre/moneda/ciudad. | `{name?, currency?, city?}` → `{tenant}` | 200 | Los costos/márgenes van por `/settings` (F1). |

**Criterio de salida F0**: con `magic-link` + `verify` + `tenant` el usuario entra al shell; el botón Google funciona como vía alternativa cuando `GOOGLE_CLIENT_ID` está configurado (de lo contrario, oculto).

---

## FASE 1 — Motor de precio + catálogo
> Objetivo: el negocio calcula costos reales. ~16 endpoints.

### Settings / costos (P5)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/tenant/settings` | Config de costos por defecto. | — → `{hourly_rate, margin_pct, round_step, include_labor, include_gas, gas_pct, include_waste, waste_pct, urgent_surcharge_pct}` | 200 | Defaults del motor de precio. |
| PUT | `/api/v1/tenant/settings` | Actualiza config. | `{...settings}` → `{settings, affected_products: N}` | 200 | Dispara **recálculo global** (derivado). `affected_products` = precios re-derivados. |
| POST | `/api/v1/tenant/settings/recalculate` | Fuerza recálculo global (idempotente). | — → `{recalculated: N}` | 200 | (opcional) Task asíncrona si catálogo grande. |
| GET | `/api/v1/tenant/order-window` | Ventana de pedidos (corte). | — → `{open, reopens_at?, message?}` | 200 | Auth. Alimenta el banner de P6. (RF-P5-07) |
| PATCH | `/api/v1/tenant/order-window` | Abre/cierra pedidos. | `{open*, reopens_at?, message?}` → `{order_window}` | 200 / 422 | Cerrar sin `reopens_at` → 422 con sugerencia. `message` ≤ 200 chars. (RF-P5-07) |

### Ingredientes (P2)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/ingredients` | Lista con búsqueda/paginación. | `?q,page,page_size,status?` → `{items,total,...}` | 200 | Item: `id,name,unit,price_per_unit,stock_qty,low_stock_threshold,status(OK/LOW/EMPTY)`. pg_trgm. |
| POST | `/api/v1/ingredients` | Crea ingrediente. | `{name*,unit,price_per_unit,stock_qty?,low_stock_threshold?}` → `{ingredient}` | 201 | `unit ∈ {kg,g,L,ml,unidad}`. |
| GET | `/api/v1/ingredients/{id}` | Detalle. | — → `{ingredient, movements?}` | 200 / 404 | |
| PATCH | `/api/v1/ingredients/{id}` | Edita (nombre/unidad/precio/umbral). | `{...}` → `{ingredient}` | 200 | Cambia precio → marca productos "incompleto/obsoleto". |
| DELETE | `/api/v1/ingredients/{id}` | Elimina. | — → `204` | 204 / 409 | Si participa en recetas activas → 409 + `{impacted_recipes:N}`. Sin recetas → soft delete + undo. |
| POST | `/api/v1/ingredients/import` | Import por lista (carga rápida). | `{lines:["harina 0000, 5, 2800",...]}` → `{created:N, errors:[{line,msg}]}` | 201 | (RF-P2-07). Parsing tolerante; reporta filas en error. |
| POST | `/api/v1/ingredients/{id}/stock` | Ajuste de stock (+/−). | `{delta, reason(compra/merma/ajuste), ref?}` → `{stock_qty, movement}` | 200 / 422 | Registra `stock_movement`. No negativo (422). |
| GET | `/api/v1/ingredients/{id}/movements` | Historial de movimientos. | `?page,page_size` → `{items,total,...}` | 200 | `{qty_delta, reason, ref, created_at}`. |

### Productos (P3 listado + P4 detalle)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/products` | Listado con filtros. | `?q,category,tags,page,page_size,audience` → `{items,total,...}` | 200 | Item (rama admin): `id,name,category,tags[],price(final, derived),available,image_url,image_placeholder`. `tags` = lista (AND): el producto debe tener **todos** los tags pedidos; comparación case-insensitive, máx. 10 tags de 1–30 chars (`422` fuera de rango). Precios del motor. **Rama de tienda** con `audience ∈ {revendedores, consumidor_final}` (rol portal): devuelve **productos publicados** (`available=true`) y completos — `id,name,category,description,image_url,image_placeholder,price,servings?,prep_time_min,tags[]` — con el precio de la audiencia (`derive_audience_price`; `consumidor_final` aplica `consumer_markup_pct`); los no publicados o incompletos **no aparecen** (listado y detalle: 404 anti-sondeo). `q` filtra por nombre (accent-insensitive) y la paginación se aplica igual. **Búsqueda estricta (seguridad)**: `q` ≤120 chars, substring literal (accent-fold), insensible a acentos; metacaracteres de LIKE (`%`,`_`,`\`) se tratan como texto, no wildcards; `q` vacío/solo espacios, con control/invisible (cat. C de Unicode: NUL, bidi, zero-width) o >120 → **422**. La búsqueda viaja como parámetro bind (nunca SQL interpolado) y se trata solo como dato inerte. **Sabores (US-SAB-02):** cada fila de tienda suma `variant_count` y `sellable`; con sabores, `price` es el del sabor más barato ("desde") y `price_per_serving` el de ese sabor. Con algún sabor encendido, el producto aparece solo si alguno encendido tiene precio completo. **Todos los sabores apagados (PS4):** si alguno tiene precio completo, el producto aparece con `sellable: false` ("Sin stock"), `variant_count` y `price` de esos sabores; si ninguno tiene precio, no aparece. `categories` solo nombra categorías con algún producto `sellable`. La lista de precios (CSV/PDF) deja afuera los productos "Sin stock". |
| GET | `/api/v1/products/categories` | Chips de categoría. | — → `{categories:[{name,count}]}` | 200 | Distinct por tenant sobre productos no eliminados. Para `negocio` y `cliente` (con `?audience=`) solo cuenta productos disponibles (`available`). |
| GET | `/api/v1/products/tags` | Chips de tags (restricciones). | — → `{tags:[{name,count}]}` | 200 | Distinct por tenant sobre productos no eliminados (allow-list sugerida + libres); para `negocio` y `cliente` solo cuenta productos disponibles (`available`); orden alfabético case-insensitive. |
| GET | `/api/v1/products/variants` | Sugerencias de sabores (admin, US-SAB-01). | — → `{names:[string]}` | 200 / 403 | Nombres de sabores vivos de productos no eliminados, una vez cada uno sin distinguir mayúsculas, orden alfabético. `negocio` y `cliente` → 403. Declarado antes de `/{id}`. |
| POST | `/api/v1/products` | Crea producto + receta. | `{name*,description?,category*,type?,storage?,prep_time_min*,servings?,difficulty?,labor_hours*,tags[]?,available?(default false),recipe_items:[{ingredient_id,qty,unit}]}` → `{product, costs}` | 201 | Validación ≥1 insumo; `tags[]` 0–10, ≤ 30 chars c/u. `available` (P12): el producto nace oculto; `available=true` con receta incompleta → 409 `missing_ingredients`. Devuelve desglose del motor. La imagen no va en el body (endpoint multipart propio, P12). **Sabores (US-SAB-01):** `variants?:[{name (2–40), available? (default true), extras?:[{ingredient_id,qty,unit}]}]`, máx. 10, nombres únicos sin mayúsculas, un extra no puede repetir un insumo de la base y base + extras ≤ 30 líneas → si no, 422 con `detail` en español. `id` no se acepta al crear. |
| GET | `/api/v1/products/{id}` | Detalle con receta + costos (admin). | `?audience?` → `{product, recipe_items, costs_breakdown}` | 200 / 404 | `costs_breakdown`: materials, labor, gas, waste, base, margin_pct, final, rounded. `product` incluye `available`, `image_url` (URL absoluta armada con `MEDIA_PUBLIC_BASE_URL`, o `null`) e `image_placeholder` (`data:image/webp;base64,...` de 16 px y menos de 1 KB para mostrar borroso mientras carga la foto, US-IMG-06; `null` sin foto o en fotos subidas antes de la migración `0032`; solo lectura, el cliente no lo puede mandar). **Con `audience` (rol portal) = detalle de tienda** (P12): solo `{id,name,category,description,image_url,image_placeholder,price,servings?,prep_time_min,tags[]}` — sin receta, costos ni margen; no publicado o incompleto → 404. **Sabores (US-SAB-01):** `variants[]` con `{id,name,available,position,extras[],complete,missing_ingredients,price,price_per_serving,prices:{revendedores,consumidor_final}}`, precios de la receta efectiva (base + extras), derivados en cada lectura; `price`/`prices` null si falta el precio de un insumo. El listado de admin suma `variant_count`. **Tienda (US-SAB-02):** con `audience` suma `variants:[{id,name,price,available}]` en orden, solo sabores encendidos con precio completo, `price` de la lista del rol; `available=false` si la receta efectiva no alcanza para 1 unidad ("Sin stock"). Con todos los sabores apagados (PS4), trae los que tienen precio completo, todos con `available=false`. Nunca expone extras, costos ni la otra lista. El `price` del producto es el del sabor más barato. Sin sabores: `variants: []`. |
| PATCH | `/api/v1/products/{id}` | Edita (cualquier tab). | `{...campos, tags[], available?, recipe_items?}` → `{product, costs}` | 200 / 409 | Receta editada → recálculo automático. `available` = switch de publicación (P12): publicar incompleto → 409 `missing_ingredients`; cambiar otros campos no toca la disponibilidad. **Sabores (US-SAB-01):** `variants?` reemplaza la lista completa: con `id` actualiza ese sabor (renombre, disponible, extras), sin `id` lo crea, los que faltan quedan borrados lógicamente (`deleted_at`). Omitir `variants` los deja igual. Un `id` que no es de este producto → 422. Publicar con un sabor disponible sin precio completo → 409 `missing_ingredients`. |
| DELETE | `/api/v1/products/{id}` | Elimina. | — → `204` | 204 / 409 | Soft delete si tiene pedidos históricos. |
| POST | `/api/v1/products/{id}/recalculate` | Recalcula desglose (en vivo). | — → `{costs_breakdown}` | 200 | < 50 ms hasta 50 insumos. (RF-P4-04) |
| POST | `/api/v1/products/{id}/image` | Sube imagen (multipart, admin — P12). | `multipart/form-data`, campo `file` → `{image_url, image_placeholder}` | 201 / 403 / 404 / 422 / 413 | Magic bytes JPEG/PNG/WebP, ≤15 MB (body ≤16 MiB solo en esta ruta), ≥200×200 px, ≤40 MP; se re-encodea a WebP 85 de ≤2048 px sin metadatos (`image_animated`, `image_unreadable`, `image_too_large_dimensions` → 422); `image_url` absoluta con clave versionada `.webp`; reemplaza (la clave anterior se borra después del commit). Detalle: `p12_product_media.md`. |
| DELETE | `/api/v1/products/{id}/image` | Quita imagen (admin — P12). | — → `204` | 204 / 403 / 404 | Limpia `image_url` e `image_placeholder` (commit) y después borra el archivo; sin imagen → 404. |

**Criterio de salida F1**: 20 insumos + 5 productos → cada producto muestra costo y precio final correctos (verificados contra la fórmula).

---

## FASE CC — Calculadora de costos (rol administrador)
> Refactor de `E:/toscana/calculadora-costos-toscana` manteniendo funcionalidad. **Todos los endpoints requieren auth Y rol administrador** (`403` para no-admin; `401` sin sesión). Conviven con F1: otro namespace, otra fórmula de precio, sin tocar los módulos legacy. Specs: P2-CC, P3-CC, P4-CC, P5-CC.

### CC Settings / configuración (P5-CC)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/calc/settings` | Config general de la calculadora. | — → `{business_name, main_currency_name, main_currency_symbol, default_margin_percent, default_discount_percent, default_tax_percent, rounding_mode}` | 200 | Devuelve defaults del sistema si no hay fila persistida (nunca 404). |
| PUT | `/api/v1/calc/settings` | Reemplazo completo atómico. | `{...config}` → `{config}` | 200 / 422 | `extra="forbid"`; rangos: percents 0–100, `rounding_mode ∈ {none, integer, multiple_10, commercial_99}`. Upsert singleton. |
| GET | `/api/v1/calc/material-categories` | Lista categorías de materiales. | `?q,page,page_size` → `{items,total,page,page_size}` | 200 | Item: `id,name,description?`. |
| POST | `/api/v1/calc/material-categories` | Crea categoría. | `{name*,description?}` → `{category}` | 201 / 409 | Nombre único (case-insensitive) → 409. |
| PATCH | `/api/v1/calc/material-categories/{id}` | Edita. | `{name?,description?}` → `{category}` | 200 / 404 / 409 | Requiere ≥1 campo. |
| DELETE | `/api/v1/calc/material-categories/{id}` | Elimina. | — → `204` | 204 / 404 / 409 | Con materiales que la referencian → 409 + `{in_use_by:N}`. |
| GET | `/api/v1/calc/product-categories` | Lista categorías de productos. | `?q,page,page_size` → `{items,total,page,page_size}` | 200 | Mismas reglas que material-categories. |
| POST | `/api/v1/calc/product-categories` | Crea. | `{name*,description?}` → `{category}` | 201 / 409 | |
| PATCH | `/api/v1/calc/product-categories/{id}` | Edita. | `{name?,description?}` → `{category}` | 200 / 404 / 409 | |
| DELETE | `/api/v1/calc/product-categories/{id}` | Elimina. | — → `204` | 204 / 404 / 409 | |
| GET | `/api/v1/calc/suppliers` | Lista proveedores. | `?q,page,page_size` → `{items,total,page,page_size}` | 200 | Item: `id,name,contact_name?,phone?,email?,notes?`. |
| POST | `/api/v1/calc/suppliers` | Crea. | `{name*,contact_name?,phone?,email?,notes?}` → `{supplier}` | 201 / 422 | `email` validado; longitudes máximas por P5-CC RF. |
| PATCH | `/api/v1/calc/suppliers/{id}` | Edita. | `{...}` → `{supplier}` | 200 / 404 / 422 | Requiere ≥1 campo. |
| DELETE | `/api/v1/calc/suppliers/{id}` | Elimina. | — → `204` | 204 / 404 / 409 | Con materiales que lo referencian → 409. Con una orden de compra abierta (`draft`/`sent`/`partially_received`, Ola 1 D10) → 409 sin cambios; solo con órdenes `closed` se puede borrar. |
| GET | `/api/v1/calc/default-costs` | Lista costos por defecto. | `?q,type?,page,page_size` → `{items,total,page,page_size}` | 200 | Item: `id,name,type,default_unit_cost_or_rate,default_quantity_or_minutes,status`. |
| POST | `/api/v1/calc/default-costs` | Crea. | `{name*,type,default_unit_cost_or_rate*,default_quantity_or_minutes*,status?}` → `{default_cost}` | 201 / 422 | `type ∈ {labor, extra_cost}`; money Qty/Money. |
| PATCH | `/api/v1/calc/default-costs/{id}` | Edita. | `{...}` → `{default_cost}` | 200 / 404 / 422 | |
| DELETE | `/api/v1/calc/default-costs/{id}` | Elimina. | — → `204` | 204 / 404 | |

### CC Materiales (P2-CC)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/calc/materials` | Listado. | `?q,category_id?,supplier_id?,status?,page,page_size` → `{items,total,page,page_size}` | 200 | Item incluye `unit_cost` (derivado, string) y `status` (derivado: `incomplete` si falta precio o cantidad). |
| POST | `/api/v1/calc/materials` | Crea. | `{name*,internal_code?,category_id?,supplier_id?,unit_of_measure?,purchase_total_price?,package_quantity?,notes?}` → `{material}` | 201 / 422 | FK inválidas → 404. `package_quantity` > 0 si se envía. |
| GET | `/api/v1/calc/materials/{id}` | Detalle. | — → `{material}` | 200 / 404 | |
| PATCH | `/api/v1/calc/materials/{id}` | Edita. | `{...}` → `{material}` | 200 / 404 / 422 | Cambio de precio que altere `unit_cost` → registra `material_cost_history`. |
| DELETE | `/api/v1/calc/materials/{id}` | Elimina. | — → `204` | 204 / 404 / 409 | Usado en productos → 409 + `{impacted_products:N}`. |
| GET | `/api/v1/calc/materials/{id}/cost-history` | Historial de costos. | `?page,page_size` → `{items,total,page,page_size}` | 200 | `{previous_unit_cost, new_unit_cost, changed_at}`. |

### CC Productos (P4-CC + P3-CC)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/calc/products` | Listado. | `?q,category_id?,status?,sort?,dir?,page,page_size` → `{items,total,page,page_size}` | 200 | `sort ∈ {name, cost, price, margin}`. |
| POST | `/api/v1/calc/products` | Crea producto + líneas. | `{name*,sku?,category_id?,description?,notes?,margin_percent?,discount_percent?,tax_percent?,status?,materials:[{material_id*,quantity_used}],labor:[{activity_name*,hourly_rate*,minutes_required*}],extra_costs:[{concept_name*,unit_cost*,quantity*}]}` → `{product, costs}` | 201 / 404 / 422 | Snapshots de `unit_cost` al guardar. `costs` = desglose (P4-CC RF-03). |
| GET | `/api/v1/calc/products/{id}` | Detalle. | `?include_versions?` → `{product, materials, labor, extra_costs, costs, versions?}` | 200 / 404 | |
| PATCH | `/api/v1/calc/products/{id}` | Edita cualquier parte. | `{...campos, materials?,labor?,extra_costs?}` → `{product, costs}` | 200 / 404 / 422 | Líneas enviadas = reemplazo completo del set (transacción única). |
| DELETE | `/api/v1/calc/products/{id}` | Elimina (soft delete). | — → `204` | 204 / 404 | `deleted_at` set; versiones históricas preservadas. |
| POST | `/api/v1/calc/products/{id}/recalculate` | Recalcula desglose. | — → `{product, costs}` | 200 / 404 | Si `final_sale_price` cambió → nueva versión en histórico. |
| GET | `/api/v1/calc/products/{id}/versions` | Historial de versiones. | `?page,page_size` → `{items,total,page,page_size}` | 200 | `{version_number, product_total_cost, profit_amount, discount_amount, adjusted_profit_amount, tax_amount, final_sale_price, changed_at}`. |
| POST | `/api/v1/calc/products/recalculate-all` | Recálculo global. | — → `{recalculated:N}` | 200 | Solo productos `active`. |
| GET | `/api/v1/calc/products/price-list` | Lista de precios (activos). | `?q,category_id?,page,page_size` → `{items,total,page,page_size}` | 200 | Solo `status=active`; incluye categoría y precio final redondeado. |
| GET | `/api/v1/calc/products/price-list/export` | Export CSV. | `?q,category_id?` → `text/csv` | 200 | Columnas: id, name, category, cost, margin_pct, final_price. |
| GET | `/api/v1/calc/dashboard` | Stats del admin. | — → `{active_materials, active_products, draft_products, incomplete_materials, avg_product_cost, avg_final_price, top_by_price, bottom_by_margin}` | 200 | `top_by_price[5]`, `bottom_by_margin[5]`.

**Criterio de salida FASE CC**: con settings persistidas, un material con paquete y un producto con 2 materiales + 1 labor + 1 extra → `final_sale_price` coincide con la fórmula de `src/lib/pricing.js` de la app de origen (paridad verificada en tests).

---

## FASE 2 — Pedidos y stock
> Objetivo: operación diaria de pedidos. ~13 endpoints.

### Clientes (necesario para pedidos)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/customers` | Lista de clientes. | `?q,page,page_size` → `{items,total,...}` | 200 | `{id,name,phone,email}`. |
| POST | `/api/v1/customers` | Crea cliente. | `{name*, phone?, email?, delivery_address?}` → `{customer}` | 201 / 409 | **Sin duplicados exactos** por (name+phone) → 409. (RF-P6-08) |
| GET | `/api/v1/customers/{id}` | Detalle. | — → `{customer, orders?}` | 200 / 404 | |
| PATCH | `/api/v1/customers/{id}` | Edita. | `{...}` → `{customer}` | 200 | |
| DELETE | `/api/v1/customers/{id}` | Elimina. | — → `204` | 204 / 409 | 409 si tiene pedidos. |

### Pedidos (P6)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/orders` | Lista con filtros. | `?customer,status,paid,from,to,q,page,page_size` → `{items,total,...}` | 200 | Item: `id,customer,status,paid,final_price,date`. |
| POST | `/api/v1/orders/` | Crea pedido (dueña o portal). | Header `Idempotency-Key` (obligatorio, RF-P11-02) + `{customer_id*, date?, margin_pct?(override), items:[{product_id,qty,portion_note?}], phone*(portal: tel. del cliente), payment_method*(portal; admin: default cash), delivery_address?, pickup?, coupon_code?}` → `{order, breakdown}` | 201 / 409 / 422 | **No descuenta stock** (descuenta al confirmar). `payment_method` es **requerido** desde el portal (422 si falta); `default cash` aplica solo al rol admin (RF-P6-12). Snapshot de precios. Si `order_window_open=false` → 409 `order_window_closed` + mensaje (RF-P6-09). `coupon_code` → valida y snapshotea `discount_amount` (RF-P11-14). Idempotencia: misma key + mismo body (mismo user) → mismo pedido (replay); misma key con body distinto → 422; TTL 24h. (RF-P11-02) US-SAB-04 (portal): cada ítem acepta `variant_id`; producto con sabores sin sabor, sabor ajeno, inexistente o apagado → 422 `{code, variant_id}`. El snapshot guarda la receta efectiva (base + extras). Ítems de salida con `variant_id`, `variant_name`, `display_name` ("Producto · Sabor"). |
| GET | `/api/v1/orders/{id}` | Detalle con desglose. | — → `{order, items, breakdown}` | 200 / 404 | `breakdown`: materiales (por insumo), labor, gas, margin_pct, gain, final, rounded. Inmutable (snapshot). |
| PATCH | `/api/v1/orders/{id}` | Edita ítems / margen override. | `{items?, margin_pct?}` → `{order, breakdown}` | 200 | Solo si `status=nuevo`. Recalcula. US-SAB-05: `items[].variant_id` opcional (también en `POST /orders` de la dueña y `POST /orders/preview`); producto con sabores sin sabor, sabor ajeno, inexistente o apagado → 422 con texto en español. Ítems de salida con `variant_id`, `variant_name`, `display_name`. |
| PATCH | `/api/v1/orders/{id}/status` | Transición de estado. | `{status}` → `{order}` | 200 / 409 | `nuevo→confirmado` = **descuento atómico** de stock (`SELECT…FOR UPDATE`); si falta → 409 + insumo faltante, sin cambios. `→entregado`. `→cancelado` (desde confirmado) = re-pozo de stock. Header `Idempotency-Key` en confirmar. US-CAN-01: con una solicitud de cancelación pendiente, cualquier destino que no sea `cancelled` → 409 `{code: "cancel_request_pending", detail}`; cancelar desde el admin deja `cancelled_by=admin` (aceptar la solicitud conserva `cancel_requested_at`, motivo y nota), devuelve el uso del cupón y escribe un evento en `order_events`. |
| POST | `/api/v1/orders/{order_id}/cancel-request/dismiss` | Descarta la solicitud de cancelación del cliente (admin, US-CAN-01). | — → `{order}` | 200 / 401 / 403 / 404 / 409 | Borra `cancel_requested_at`, motivo y nota de un pedido `new` y escribe el evento `cancel_request_dismissed`. Sin solicitud → 409 `{code: "no_cancel_request", detail}`. La devolución del dinero es manual. |
| DELETE | `/api/v1/orders/{id}` | Elimina. | — → `204` | 204 / 409 | Solo `nuevo` (o `cancelado`). |
| POST | `/api/v1/orders/{id}/whatsapp-link` | Genera + registra `wa.me`. | — → `{url, sent_at}` | 200 | Template: saludo + ítems con precios + total. (CTA "Le paso $X"). |
| PATCH | `/api/v1/orders/{id}/paid` | Marca pago (independiente del estado). | `{paid: bool}` → `{order}` | 200 / 404 | Campo server-managed; no toca estado ni stock. (RF-P6-10) |
| GET | `/api/v1/orders/weekly` | Resumen de la semana. | `?week?` → `{week:{from,to}, items, products, totals:{amount,paid,unpaid}}` | 200 | Semana natural Lun–Dom; pedidos `confirmed`/`preparing`/`pending_delivery`/`delivered`. (RF-P6-11) US-SAB-05: `products` = unidades por producto + sabor (`product_id, product_name, variant_id, variant_name, display_name, qty, orders`), agrupadas en la base; sin sabor primero. `items` (lista por pedido) sigue hasta confirmar PS2. |
| GET | `/api/v1/orders/export` | Export CSV. | `?from,to,status,paid` → `text/csv` | 200 | US-SAB-05 (PS3): una fila por ítem. Columnas: id, cliente, fecha, estado, pago, metodo, producto, sabor, cantidad, precio_unitario, subtotal, total_pedido. Celdas de texto con `csv_safe`. (RF-P6-11) |
| GET | `/api/v1/orders/{id}/quote` | (opcional) preview/recalcula cotización. | — → `{breakdown}` | 200 | |

### Comprobantes de transferencia (O5, 2026-11-25 — `odd/tasks/transfer_receipt_verification.md`)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/orders/{id}/receipt` | Sube comprobante (multipart, campo `file`). | `file` (PDF/JPEG/PNG por **magic bytes** — el `Content-Type` no cuenta; ≤5 MiB) → `{order}` (detalle con `receipt_*`) | 201 / 404 / 409 / 422 | Solo `payment_method=transfer`. 404 anti-sondeo (pedido ajeno). 409 (orden de checks en `UploadReceipt`): `receipt_method_not_transfer` → `receipt_already_uploaded` (el rechazo **conserva** el comprobante, así que un reenvío tras rechazo cae acá, no en terminal — e2e R16) → `receipt_payment_not_pending` → `receipt_order_terminal` (pedido terminal **sin** comprobante, ej. `delivered` tras borrado). 422: `receipt_invalid_type` / `receipt_too_large`. `receipt_file` guarda la extensión derivada (nunca el nombre enviado). 1 comprobante por pedido, inmutable (re-carga → 409). Auditoría en `payment_event` (`status=uploaded`). |
| GET | `/api/v1/orders/{id}/receipt` | Descarga el comprobante. | — → binario (`Content-Type` real + `Content-Disposition: inline`) | 200 / 404 | Owner **o** admin. 404 anti-sondeo (pedido ajeno o sin comprobante — mismo código, sin revelar existencia). El primer GET **de admin** setea `receipt_viewed_at` (owner no lo setea). |
| POST | `/api/v1/orders/{id}/receipt/confirm` | Confirma el comprobante (paga). | — → `{order}` (detalle actualizado) | 200 / 404 / 409 | **Admin only**. Pago `pending → approved` (`payment_reference=manual`, `paid_at`) + pedido `new → confirmed → preparing` (descuento de stock una sola vez) o `confirmed → preparing`. 404 sin comprobante. 409: `receipt_payment_not_pending` (check de pago **precede** al de estado) / `receipt_order_not_receivable` (pedido no new/confirmed). |
| POST | `/api/v1/orders/{id}/receipt/reject` | Rechaza el comprobante. | — → `{order}` (detalle actualizado) | 200 / 404 / 409 | **Admin only**. Pago `pending → rejected` + pedido → `cancelled` (re-pozo de stock si venía de `preparing`; desde `new` no hubo descuento). El comprobante se **conserva** (no se borra). 409: `receipt_payment_not_pending` / `receipt_order_not_cancellable`. |
| DELETE | `/api/v1/orders/{id}/receipt` | Borra el comprobante (físico + lógico). | — → `204` | 204 / 404 / 409 | **Admin only**, solo `status=delivered` (409 `receipt_not_deletable` antes). `payment_method=transfer` queda intacto; `deleted_at` set; auditoría `payment_event` (`status=deleted`). |

### QR de entrega (O6, 2026-11-26 — `odd/tasks/order-delivery-qr.md`)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/orders/{id}/delivery-link` | Link público de entrega (URL del QR). | — → `{token, url, state, created_at}` | 200 / 403 / 404 / 409 | **Admin only**. Idempotente: un solo link activo por pedido (índice único parcial); pedirlo dos veces devuelve el mismo token, así el QR ya impreso sigue válido. 409 `order_not_deliverable` con pedido terminal (`delivered`/`cancelled`). |
| GET | `/api/v1/orders/{id}/delivery-qr.svg` | SVG del QR de entrega. | — → `image/svg+xml` (`segno`, `error=q`, borde 4, escala 8) | 200 / 403 / 404 / 409 / 503 | **Admin only**. Generado al vuelo desde `PUBLIC_APP_URL` + token, sin storage. `Cache-Control: no-store`, `nosniff`, CSP `default-src 'none'`. 503 `qr_unavailable` si falta `segno`. **Deploy:** el env `PUBLIC_APP_URL` (default `http://localhost:3000`) debe setearse en producción; el QR codifica esa base URL y sin ella apunta a localhost. |
| GET | `/api/v1/public/orders/{token}` | Estado público del pedido por token de entrega. | — → `{state, order_code, status, status_label, message, items}` | 200 / 404 / 429 | **Público, sin auth**. Rate limit 60/min por IP. Sin PII ni importes: `items` expone solo `name` y `quantity` por ítem (descripción del contenido del pedido, para verificar la entrega). El estado se deriva del pedido: `delivered` responde `Su pedido ha sido entregado` aunque la revocación no esté materializada. Token no-UUID o inexistente → 404 con el mismo mensaje (anti-enumeración). `no-store`, `no-referrer`, `noindex`. |
| GET | `/api/v1/public/order-emails/unsubscribe?token=…` | Página para dejar de recibir los avisos de pedidos (US-MAIL-01). | — → HTML con un botón | 200 / 400 / 429 | **Público, sin auth**: el token firmado del link del mail es la credencial (HMAC con clave derivada de `SECRET_KEY` y el propósito, usuario y vencimiento a 365 días; la firma incluye `users.order_emails_enabled_at`, así que al volver a activar los avisos los links anteriores dejan de valer). No cambia nada: los antivirus abren los links. Token inválido, vencido o de un usuario que no existe → 400 "El link no es válido o venció." sin nombrar al usuario. 20/min por link (no por IP: detrás de un proxy o del one-click de Gmail la IP es compartida) y 300/min por IP como tope general. `no-store`, `no-referrer`, `noindex`, CSP `default-src 'none'`. |
| POST | `/api/v1/public/order-emails/unsubscribe?token=…` | Aplica la baja: `users.order_status_emails = false`. | body ignorado (formulario o `List-Unsubscribe=One-Click`, RFC 8058) → HTML "Listo, ya no te vamos a mandar avisos de tus pedidos." | 200 / 400 / 429 | Mismo token, límite y headers que el GET. Idempotente. No abre sesión ni sirve como Bearer. |

**Gate de marcar pagado (S5, modificación de contrato O4):** `PATCH /orders/{id}/paid` sobre `transfer` sin comprobante → 409 `receipt_required`; con comprobante, el marcado manual **delega en confirm** (mismo efecto que `POST .../receipt/confirm`, `payment_reference=manual`). Cash: contrato O4 sin cambios.

**Criterio de salida F2**: pedido → stock descuenta, precio cuadra con la fórmula, no se permite stock negativo (concurrency: 2 confirmaciones simultáneas → 1 gana, 1 → 409).

---

## FASE 3 — Presupuestos + PDF + WhatsApp
> Objetivo: ciclo completo presupuesto→cliente. ~14 endpoints.

### Presupuestos (P7 wizard + P8 resumen)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/budgets` | Crea presupuesto (wizard completo). | `{customer:{...}o customer_id (con delivery_address?), delivery_date?, notes?, items:[{product_id,variant_id?,qty,unit_price?(override manual)}], margin_pct?(override), calc_mode(cost_plus/manual)}` → `{budget, seq, summary}` | 201 / 422 | Asigna `seq` `#000NN` por tenant (row lock, gap permitido). Snapshot de cálculo. Cada ítem puede llevar sabor (`variant_id`); el costo usa la receta del sabor y el ítem devuelve `variant_id`, `variant_name` y `display_name` ("Budín · Chocolate"). Se permite el mismo producto con dos sabores. Sabor faltante, de otro producto, inexistente o apagado → 422 con mensaje en español. |
| GET | `/api/v1/budgets` | Lista de presupuestos. | `?q,from,to,status,page,page_size` → `{items,total,...}` | 200 | Item: `seq,customer,final, status(borrador/enviado), date`. |
| GET | `/api/v1/budgets/{id}` | Detalle con ítems + cálculo. | — → `{budget, items, summary}` | 200 / 404 | `summary`: subtotal, total_costos, gain_pct, gain_amount, total_venta. Consistente (invariantes). |
| PUT | `/api/v1/budgets/{id}` | Actualiza presupuesto. | `{...campos, items?}` → `{budget, summary}` | 200 | Solo `borrador`. Reenviar tras editar genera **nueva versión**. |
| PATCH | `/api/v1/budgets/{id}/items` | Ajusta cantidades/ítems. | `{items:[{product_id,variant_id?,qty,unit_price?}]}` → `{summary}` | 200 / 422 | Recalcula < 50 ms. (RF-P8-02) Mismas reglas de sabor que `POST /budgets`. |
| DELETE | `/api/v1/budgets/{id}` | Elimina. | — → `204` | 204 | **No toca stock ni pedidos**. |
| POST | `/api/v1/budgets/{id}/recalculate` | Recalcula resumen. | — → `{summary}` | 200 | Modo cost-plus o manual (explícito en UI). |
| POST | `/api/v1/budgets/{id}/convert-to-order` | Convierte en pedido. | — → `{order_id, seq}` | 201 | Crea pedido con mismos ítems y respeta los precios manuales. Solo presupuestos `enviado` (si no: 409 `budget_not_sent`). Guarda `order_id` en el presupuesto; una segunda conversión responde 409 `already_converted`. (RF-P8-08) El sabor pasa al ítem del pedido con su receta efectiva; si el sabor ya no existe o está apagado → 422 en español y no se crea nada. |
| POST | `/api/v1/budgets/{id}/send` | Marca enviado (congela versión). | — → `{budget, sent_at}` | 200 / 409 | `borrador→enviado`; snapshot inmutable por versión (auditoría). Header `Idempotency-Key`. |

### PDF (P9)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/budgets/{id}/pdf` | Devuelve/genera PDF. | — → `application/pdf` (stream) | 200 / 404 | Server-side (ReportLab/WeasyPrint). Branding del tenant, **sin costos internos**. Cache por hash de contenido; invalidado al editar. |
| POST | `/api/v1/budgets/{id}/pdf` | (opcional) genera + devuelve link temporal firmado. | — → `{url, expires_at}` | 200 | Link temporal con expiración (no expone el file estático). |
| GET | `/api/v1/budgets/export` | Export CSV de presupuestos. | `?from,to,status` → `text/csv` | 200 | Columnas: seq, cliente, fecha, entrega, total venta, estado. (RF-P6-11) |

### WhatsApp (P10)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/budgets/{id}/whatsapp-link` | Genera + registra `wa.me` (outbound). | — → `{url, sent_at}` | 200 | `wa.me/?text=` (ítems + total). Gratis, sin Cloud API. (CTA "Enviar por WhatsApp"). |
| POST | `/api/v1/webhooks/whatsapp` | Webhook inbound (Chat SDK, opcional). | payload Cloud API → `200 {"ok":true}` | 200 | **Verifica firma** (X-Hub-Signature / Cloud API). Handler `onNewMention`/`onSubscribedMessage`. State en Redis (`createRedisState`). |
| GET | `/api/v1/webhooks/whatsapp/verify` | Handshake de verificación Cloud API. | `?hub.mode, hub.verify_token, hub.challenge` → `challenge` (text) | 200 | Solo si se habilita inbound. Confirma ownership del webhook. |

**Criterio de salida F3**: presupuesto desde cero → PDF descargado → enviado por WhatsApp con un toque; (opcional) bot responde al cliente.

---

## FASE 4 — Endurecimiento y producción
> No agrega endpoints de negocio. Endurece los existentes + cross-cutting.

| Área | Qué toca en la API |
|---|---|
| Seguridad | Cero secrets en bundle frontend (env solo backend, whitelist `NEXT_PUBLIC_*`). Rate limiting reforzado en `auth/*` y formularios. HSTS. |
| Anti-spam | hCaptcha verificado en `auth/magic-link` (+ contacto si existe). Honeypot. |
| Idempotencia | Claves obligatorias validadas en `purchase/redeem`, `orders/{id}/status`, `budgets/{id}/send`, `orders/{id}/payment`. |
| Webhook | Verificación de firma estricta + replay (dedupe por `entry.id` / timestamp). |
| Observabilidad | Request logging estructurado + tracing (Sentry) en todos los endpoints. |
| Legal | Páginas `privacy`/`terms` = estáticas de Next.js (sin API). |
| (opcional) Contacto | `POST /api/v1/contact` `{name,email,message,captcha}` → 202, con hCaptcha + rate limit. Solo si hay página de contacto. |

**Criterio de salida F4**: Lighthouse ≥ 90 (4 categorías), checklist de seguridad 100%, legal publicado, sin warnings de build.

---

## FASE 5 — Portal self-service + checkout e2e (P11)
> Objetivo: el cliente/negocio pide y paga solo. ~25 endpoints. Precondición: roles de 3 vías + precios duales (`odd/tasks/roles-dual-pricing.md`). Especificación completa: `p11_portal_checkout.md` (pagos: `p06_orders.md` RF-P6-12…14).

### Portal: pedidos y carrito (rol `negocio`/`cliente`)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/orders/mine` | Mis pedidos (portal). | `?page,page_size` → `{items,total,...}` | 200 | Solo pedidos del `customer_id` del usuario; ajeno → 404 anti-sondeo. Item: `code,status,paid,payment_method,final_price,date`. |
| GET | `/api/v1/orders/mine/{code}` | Detalle de mi pedido. | — → `{order, items}` | 200 / 404 | Ítems con total y tags de restricción; **sin costos internos** (security #17). Ítems con `variant_id`, `variant_name`, `display_name` (US-SAB-04). US-TRA-01: `transfer_instructions` (también en `/orders/mine` y en la respuesta de `POST /orders/`) con `{account: {alias, cbu, holder_name, bank_name, holder_cuit}, amount, concept}` solo si el pedido es por transferencia, está en `new` y no tiene comprobante vigente; si no, `null`. `amount` es string con dos decimales (total − descuento, calculado en el servidor) y `concept` es el código del pedido. Siempre la cuenta vigente, sin copia por pedido. |
| POST | `/api/v1/orders/mine/{code}/cancel` | Cancelar mi pedido, o pedir la cancelación (US-CAN-01). | `{reason?, note?}` → `{order}` | 200 / 401 / 404 / 409 / 422 / 429 | Dueño por sesión; pedido ajeno o inexistente → 404. `reason` ∈ "Me equivoqué al pedir", "Cambié la fecha", "Otro motivo"; `note` hasta 200 y solo con "Otro motivo"; `extra="forbid"`. Sin pago → `cancelled` con `cancelled_by=customer` (el stock no cambia: se descuenta al confirmar) y el cupón recupera un uso. Con pago (pago aprobado, Mercado Pago `pending` o comprobante de transferencia vigente y no rechazado; efectivo nunca) → sigue `new` con `cancel_requested=true`. Repetir el pedido devuelve el mismo resultado sin duplicar eventos. Un Mercado Pago `pending` de 24 h o más vence primero (como en las rutas de pago), así que no queda como solicitud. Fuera de `new` → 409 `{code: "order_not_cancellable", detail}`, con `detail` según el estado real: confirmado o en preparación ("Toscana ya confirmó…"), entregado, cancelado por Toscana, vencido por falta de pago o ya cancelado por el cliente. 10 por minuto por usuario. El detalle del portal suma `cancel_requested` y `cancelled_by`; el del admin (`/orders`, `/orders/{id}`) suma `cancel_requested_at`, `cancelled_by`, `cancel_reason`, `cancel_note` y `paid_after_cancel` (solo si `paid_at` es posterior a `cancelled_at`: un pago anterior a una solicitud aceptada no cuenta). |
| GET | `/api/v1/cart` | Carrito del usuario. | — → `{items, total, discount_amount?, coupon?}` | 200 | Máx. 50 líneas; precios derivados del motor según audiencia (RNF-P11-03). US-SAB-04: una línea por producto + sabor con `line_id`, `variant_id`, `variant_name`; stock chequeado sumando todas las líneas en orden (la que no alcanza → `out_of_stock`); sabor borrado o apagado → línea marcada `variant_not_available`, no se borra (PS10). |
| POST | `/api/v1/cart/items` | Agrega/altera línea. | `{product_id, qty}` → `{cart}` | 200 / 422 | `qty` 1–999; fuera de límites del carrito → 422. `product_id` = **producto publicado y completo** (P12): no publicado o incompleto → 422. US-SAB-03: acepta `variant_id` opcional y reemplaza la cantidad de esa línea (producto + sabor); campos extra → 422. Errores de sabor: 422 `{code, variant_id}` con `variant_required`, `variant_not_allowed`, `variant_not_found`, `variant_not_available`. |
| POST | `/api/v1/cart/items/batch` | Agrega varios sabores de un producto (US-SAB-03). | `{product_id, lines: [{variant_id?, qty}]}` → `{cart}` | 200 / 404 / 422 | 1 a 10 líneas, sin sabor repetido, sin campos extra. Mismo producto y sabor suma; otro sabor es otra línea. Todo o nada: un error en una línea no guarda ninguna. Suma > 999 → 422 `{code: "qty_limit_exceeded", variant_id}`. Las 50 líneas cuentan líneas, no productos (PS7). |
| DELETE | `/api/v1/cart/items/{line_id}` | Quita una línea (producto + sabor). | — → `{cart}` | 200 / 404 | US-SAB-04: antes era por `product_id`. Línea de otro usuario o inexistente → 404. |
| POST | `/api/v1/cart/coupon` | Aplica cupón. | `{code}` → `{cart, coupon}` | 200 / 422 | 1 cupón por carrito; 422 con razón (inactivo / vencido / `max_uses` / inexistente). |
| DELETE | `/api/v1/cart/coupon` | Quita cupón. | — → `{cart}` | 200 | |

### Datos para transferir (US-TRA-01, `odd/tasks/us-tra-01-datos-para-transferir.md`)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/payment-methods` | Medios de pago del checkout. | — → `{methods, transfer_account}` | 200 / 401 | Con sesión (cualquier rol; no es ruta pública). `methods` en orden `mercadopago`, `cash` y `transfer` solo si el admin cargó la cuenta; `transfer_account` `{alias, cbu, holder_name, bank_name, holder_cuit}` o `null` (decisión 2 de la arquitectura). |
| GET | `/api/v1/admin/transfer-account` | Cuenta para transferencias (admin). | — → `{alias, cbu, holder_name, bank_name, holder_cuit, updated_at, updated_by, version}` o `null` | 200 / 401 / 403 / 429 | `updated_by` es el email de quien la cambió por última vez; `version` sube con cada cambio guardado. 30 pedidos por minuto por usuario. |
| PUT | `/api/v1/admin/transfer-account` | Guarda la cuenta (admin). | `{alias, cbu, holder_name, bank_name, holder_cuit, version?}` → la cuenta guardada | 200 / 401 / 403 / 409 / 422 / 429 | `extra="forbid"`. CBU/CVU de 22 dígitos con los dos verificadores (se aceptan espacios), alias de 6 a 20 (`a-z`, `0-9`, `.`, `-`; se pasa a minúsculas), titular y banco hasta 100, CUIT de 11 dígitos con su dígito verificador. Solo dígitos `0-9` (no se aceptan otros dígitos Unicode). 422 con `loc` en el campo y mensaje en castellano. Cada campo que cambia queda en `transfer_account_changes` (solo alta) en el mismo commit, con el email de quien lo cambió; guardar sin cambios no escribe nada. `version` (entero ≥ 1, opcional) es la que devolvió el GET: si otra persona guardó antes, o dos admins cargan la primera versión a la vez, 409 `{code: "transfer_account_changed", detail}`. Los datos viven solo en la base: nunca en env, `VITE_*` ni código. |

`POST /api/v1/orders/{order_id}/receipt/confirm` y `PATCH /api/v1/orders/{id}/paid` (transferencia) con una solicitud de cancelación pendiente → 409 `cancel_request_pending` (US-CAN-01).

`POST /api/v1/orders/` con `payment_method=transfer` sin cuenta cargada → 422 `{code: "transfer_not_available", detail: "La transferencia no está disponible. Elegí otro medio de pago."}`.

### Datos del local (US-ENT-01, `odd/tasks/us-ent-01-envio-o-retiro.md`)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/storefront` | Dirección y horario de retiro para el checkout. | — → `{pickup_address, pickup_hours}` | 200 / 401 | Con sesión (cualquier rol; no es ruta pública). Campos en `null` hasta que el admin los carga: el checkout muestra "Te pasamos la dirección por WhatsApp." |
| GET | `/api/v1/admin/storefront-settings` | Datos del local (admin). | — → `{pickup_address, pickup_hours, updated_at, updated_by}` o `null` | 200 / 401 / 403 / 429 | `updated_by` es el email. 30 pedidos por minuto por usuario. |
| PUT | `/api/v1/admin/storefront-settings` | Guarda los datos del local (admin). | `{pickup_address, pickup_hours}` → lo guardado | 200 / 401 / 403 / 422 / 429 | `extra="forbid"`. Los dos obligatorios, sin espacios alrededor, hasta 200 caracteres cada uno. 422 con `loc` en el campo y mensaje en castellano. |

`POST /api/v1/orders/`: `delivery_mode` es obligatorio (sin él → 422); con `pickup` el pedido se guarda sin dirección aunque se mande una.

### Pagos (Mercado Pago, contratos safe mode)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/orders/{id}/payment` | Inicia pago MP. | Header `Idempotency-Key` (obligatorio) → `{reference, checkout_url}` | 200 / 404 / 409 / 422 | Solo `status=nuevo` + `payment_method=mercadopago`. Misma key → misma respuesta guardada (200); otra key con `payment_status=pending` → 409 `payment_in_progress`; estado terminal → 422 `payment_finalized`; `cash` → 422 `payment_method_not_mercadopago`; `status ≠ nuevo` → 409 `order_not_payable`. `CheckoutProvider` (mock: `reference = mock_<order_id>`). (RF-P6-13) |
| GET | `/api/v1/orders/{id}/payment` | Estado del pago (polling). | — → `{status, paid, payment_reference?, updated_at?}` | 200 / 404 | `status` = `payment_status ∈ {pending, approved, rejected, failed}` (`null` si no se inició pago). 404 anti-sondeo a pedidos ajenos. |
| POST | `/api/v1/webhooks/mercadopago` | Webhook de pago. | payload MP → `200 {"ok":true}` | 200 / 401 / 422 | Público (solo firma, **sin auth por cookie**). Firma validada **antes de cualquier efecto** (401 si falla; 422 si payload inválido tras verificación); dedupe por id de pago en tabla persistente `payment_event` (replay → 200 sin efecto); estados desordenados por prioridad `approved > rejected = failed > pending`; `approved` → `paid=true` + `paid_at` + `payment_reference` en una transacción con guard `WHERE paid=false`. Con firma válida siempre 200 (RNF-P6-08/10). |

### Direcciones de cliente (libro de direcciones)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/customers/me/addresses` | Mis direcciones. | — → `{items}` | 200 | Máx. 5; incluye `is_default`. |
| POST | `/api/v1/customers/me/addresses` | Crea dirección. | `{street_line_1*, street_line_2?, city?, postal_code?, province?, phone?}` → `{address}` | 201 / 422 | La primera creada pasa a default. Exceder el máximo de 5 → 422. |
| PATCH | `/api/v1/customers/me/addresses/{id}` | Edita / marca default. | `{...campos, is_default?}` → `{address}` | 200 / 404 / 422 | `is_default=true` remueve la anterior (transacción). `is_default=false` sobre la default vigente → 422; cuerpo sin campos o campos inválidos → 422. |
| DELETE | `/api/v1/customers/me/addresses/{id}` | Elimina. | — → `204` | 204 / 404 / 409 | 409 si es la única; borrar la default pasa la primera a default. |

### Cupones (ABM admin + uso portal)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/coupons` | Lista (admin). | `?q,status,page,page_size` → `{items,total,...}` | 200 | Item: `code,type,value,valid_from?,valid_until?,max_uses?,uses,status`. |
| POST | `/api/v1/coupons` | Crea (admin). | `{code*, type, value, valid_from?, valid_until?, max_uses?}` → `{coupon}` | 201 / 409 / 422 | `code` único case-insensitive → 409; `type=percent` → `value` 0–100; `type=fixed` → Money ≥ 0. |
| PATCH | `/api/v1/coupons/{id}` | Edita / pausa. | `{...campos}` → `{coupon}` | 200 / 404 / 422 | |
| DELETE | `/api/v1/coupons/{id}` | Elimina (admin). | — → `204` | 204 / 404 / 409 | Usado en pedidos → 409 (se pausa). |

### Leads (contacto público + admin)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/leads` | Crea lead (público, honeypot + rate limit). | `{name*, email*, phone?, customer_type ∈ {consumer,business}*, business_name?, location?, message*, website?}` → `{id}` | 202 / 422 / 429 | Rate: 5/h por IP (sin headers de cuota). `website` es el honeypot: con valor responde 202 y no guarda. Campos de más o email inválido → 422. hCaptcha diferido (US-SEC-04, P4). (RF-P11-13) |
| GET | `/api/v1/leads` | Lista (admin). | `?q,read,customer_type,page,page_size` → `{items,total,...}` | 200 | Item: `id,name,customer_type,business_name?,location?,message,read,created_at`. |
| PATCH | `/api/v1/leads/{id}/read` | Marca leído/no leído (admin). | `{read}` → `{lead}` | 200 / 404 | |
| POST | `/api/v1/leads/read-all` | Marca todos leídos (admin). | — → `{updated:N}` | 200 | |

### WhatsApp Business (upgrade opcional, P10 RF-P10-07/08)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/whatsapp/sends` | Envíos con estados (owner). | `?status,from,to,page,page_size` → `{items,total,...}` | 200 | Item: `id,status ∈ {sent,delivered,read,failed},failed_reason?,delivered_at?,read_at?`. |
| GET | `/api/v1/whatsapp/sends/stats` | Métricas 30 días (owner). | — → `{total,sent,delivered,read,failed,read_rate}` | 200 | |
| POST | `/api/v1/whatsapp/sends/{id}/resend` | Reintenta fallido. | — → `{send}` | 200 / 409 | Solo `status=failed` + `provider=business_api`; cuenta contra el budget RNF-P10-06. |

**Criterio de salida F5**: cliente `negocio` o `cliente` entra → ve su lista de precios → carrito → checkout de 5 pasos → paga con mock de MP (webhook marca `paid`) o en efectivo (`paid=false` + badge) → ve su pedido en "Mis pedidos"; la dueña ve el pedido en P6 con el método de pago.

---

## FASE 6 — Facturación electrónica ARCA (P13)
> Objetivo: el admin emite la Factura C con CAE (WSAA + WSFEv1) de los pedidos que elija, y descarga el PDF oficial con QR. ~6 endpoints, todos **admin-only**. Especificación completa: `p13_invoicing.md`. El frontend decide qué ventas se facturan (botón solo en pedidos entregados/pagados sin comprobante); el backend nunca emite por su cuenta.

### Emisión y registro de comprobantes
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| POST | `/api/v1/invoices` | Emite Factura C (admin). | `{order_id*, concepto ∈ {1,2,3}*, fch_serv_desde?, fch_serv_hasta?, doc_tipo ∈ {99,80,86}*, doc_nro, receptor_nombre, items?[]}` → 201 `{id, order_id, punto_venta, tipo_cbte, numero, cae, cae_vto, fecha, imp_total, estado, pdf_url}` | 201 / 404 / 409 / 422 / 503 | `concepto` 2/3 exige `fch_serv_desde`/`fch_serv_hasta` (422). `imp_total` = **neto del pedido** (autoridad del backend; **int cents**, igual que `items[].precio_unit`). 409 `{existing_invoice}` si el pedido ya tiene comprobante (`unique order_id`). 404 pedido inexistente. 422 rechazo ARCA con observaciones saneadas. 503 `invoicing_not_configured` / `afip_credential_missing` / `afip_unavailable`. Acción irreversible (alert obligatorio en frontend). |
| GET | `/api/v1/invoices` | Lista de comprobantes (admin). | `?order_id,page,page_size(20)` → `{items,total,...}` | 200 | Item: `id, order_id, punto_venta, tipo_cbte, numero, cae, cae_vto, fecha, imp_total, estado, created_at`. |
| GET | `/api/v1/invoices/{id}` | Detalle (admin). | — → `{invoice, items[], observaciones}` | 200 / 404 | |
| GET | `/api/v1/invoices/{id}/pdf` | PDF oficial con QR (admin). | — → `application/pdf` | 200 / 404 / 409 / 503 | Solo `estado=A` (rechazado → 409). Render vía `pdfgenerator` `POST /render/invoice-arca`; service caído → 503. |

### Settings del emisor
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET | `/api/v1/invoicing/settings` | Datos del emisor (admin). | — → `{cuit, punto_venta, razon_social, domicilio, condicion_iva, categoria_monotributo, ingresos_brutos, inicio_actividades}` (o `{configured:false}`) | 200 | Fila única; sin CUIT+PV no hay emisión (503 en POST /invoices). |
| PUT | `/api/v1/invoicing/settings` | Configura/actualiza el emisor (admin). | `{cuit* (11 dígitos), punto_venta* (int), razon_social, domicilio, condicion_iva, categoria_monotributo ∈ A–K, ingresos_brutos, inicio_actividades}` → `{settings}` | 200 / 422 | `extra="forbid"`. CUIT y punto de venta no son secretos (van en todo comprobante): viven en la DB, no en env. |

### Documentos ARCA (proxy a arca-processor)
| Método | Ruta | Descripción | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|---|
| GET/POST/PUT/PATCH/DELETE | `/api/v1/admin/arca/{path}` | Proxy del panel `/admin/arca` a arca-processor (admin). | Lo que espere el processor en `/api/{path}` → su respuesta tal cual (JSON, PDF, Excel). | 401 / 403 / 404 / 413 / 502 / 503 + los del processor | El backend agrega `ARCA_API_TOKEN` (solo servidor); no reenvía cookies ni el `Authorization` del usuario. Respuestas con `Cache-Control: no-store`. 404 `arca_invalid_path` si el path, decodificado hasta que no cambie (cubre doble encoding), trae `..`, `.`, segmentos vacíos (`//`, `%2F` al inicio de un segmento: ruta absoluta), `\`, NUL o `~`. arca-processor además solo sirve archivos dentro de su `data/`. 502 `arca_unauthorized` si el processor rechaza el token del servidor (no 401, para no cerrar la sesión del admin). 503 `arca_unavailable` si no responde o supera `ARCA_PROCESSOR_TIMEOUT_SECONDS`. Tope de cuerpo 50 MB solo en `POST invoices/upload` y `POST expected-invoices/import`; el resto, 6 MB global. |

**Criterio de salida F6**: el admin configura el emisor → elige un pedido entregado → "Facturar" → confirma el alert de irreversibilidad → ve número `PV-NNNNNNNN` + CAE + vencimiento y descarga el PDF con QR. Cliente/negocio en cualquiera de los 6 endpoints → 403 (matriz en `security.md`).

---

## OLA 1 — Compras y conteo físico (S1–S4, `odd/tasks/ola1_nucleo_stock_costo.md`)

> Fijado en T0 (STK-01). Todas las rutas son **admin-only** (`require_admin`): sin sesión → `401`, rol `negocio`/`cliente` → `403`, sin filtrar costos. Esquemas Pydantic con `extra="forbid"`, errores `HTTPException` con `detail` en español (gana `AGENTS.md` sobre el envelope `problem+json` de §0). Paginación: `page` (1-based, `ge=1`) y `page_size` (default **50**, máx. **100**; `>100` o `<1` → `422` por `Query`); respuesta `{items, total, page, page_size}`. Dinero: `Money` = entero de centavos en el borde (`backend/src/api/v1/money.py`); cantidades `Qty` = string decimal. En la DB, cantidades y precios de estas tablas se guardan como `TEXT` (en texto, igual que `ingredients.price_per_unit`/`stock_qty`, que hoy son `VARCHAR`) y se comparan como `numeric`. Decisiones D1–D10 aprobadas 2026-12-28; BE-PO-18, BE-PO-19, BE-CS-12 y BE-CS-13 aprobadas 2026-12-29. Migraciones: `0036_purchase_orders.sql` (T2) y `0037_count_sessions.sql` (T6); `0033` queda libre sin uso. Verificar el número en `main` al despachar cada tarea.

### S1 — Órdenes de compra (`purchase_orders`, D1)

Proveedor único: `CalcSupplier` (`GET/POST/PATCH/DELETE /api/v1/calc/suppliers`); `supplier_id` referencia `calc_suppliers.id`, sin registro nuevo. La orden guarda `supplier_name` (copiado por el servidor en el alta y en cada `PATCH` de `supplier_id`): si el proveedor se borra (solo posible con órdenes `closed`, D10), `supplier_id` pasa a `null` y `supplier_name` se conserva. En el alta y el `PATCH`, `supplier_id` es obligatorio si se envía (no admite `null`). Estados (snake_case en API/dominio): `draft` → `sent` → `partially_received` → `closed`. `partially_received` es transitorio: solo mientras quede remanente en alguna línea; al completarse todas las líneas, `closed`. Sin pagos, remitos ni cuentas corrientes.

**Formas de respuesta.** Línea de detalle: `{id, ingredient_id, ingredient_name, qty_ordered, qty_received, qty_remaining, unit_price}` — `id` lo genera el servidor (uuid, inmutable), `ingredient_name` y `qty_remaining` (`qty_ordered - qty_received`) son solo-escritura del servidor. Detalle de orden (POST, PATCH, `send`, `close` y `GET /{purchase_order_id}`): `{id, supplier_id, supplier_name, status, lines: [...], created_at, updated_at}`. Ítem de lista (`GET` colección): `{id, supplier_id, supplier_name, status, created_at, updated_at}` — sin `lines`.

| Método | Ruta | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|
| POST | `/api/v1/purchase-orders` | `{supplier_id, lines: [{ingredient_id, qty, unit_price}]}` → detalle (`201`) | 201 / 404 / 422 | `lines` 1–100, sin insumo repetido; `qty` (`Qty`) `> 0`; `unit_price` (`Money`) `>= 0`. Proveedor o insumo inexistente o borrado (`deleted_at`) → `404`; línea vacía, `qty <= 0`, `unit_price < 0`, insumo repetido o campo extra → `422`. Nace `draft`, `qty_received = "0"`. |
| GET | `/api/v1/purchase-orders` | `?status?,page,page_size` → `{items, total, page, page_size}` (ítems de lista) | 200 / 401 / 403 / 422 | `status ∈ {draft, sent, partially_received, closed}`; otro valor → `422`. Orden por `created_at` desc. |
| GET | `/api/v1/purchase-orders/{purchase_order_id}` | — → detalle | 200 / 404 | |
| PATCH | `/api/v1/purchase-orders/{purchase_order_id}` | `{supplier_id?, lines?: [{ingredient_id, qty, unit_price}]}` → detalle | 200 / 404 / 409 / 422 | **Solo en `draft`** (otro estado → `409`). Semántica parcial: campo omitido = sin cambios; `lines` presente = **reemplazo completo** del conjunto (sin `id` de línea: las líneas se recrean; `qty_received` vuelve a `"0"`); cuerpo sin campos → `422`. Mismas validaciones que el alta (`qty > 0`, `unit_price >= 0`, sin repetidos, 1–100 líneas); referencia inexistente/borrada → `404`. |
| POST | `/api/v1/purchase-orders/{purchase_order_id}/send` | Sin cuerpo → detalle | 200 / 404 / 409 | `draft → sent`; requiere ≥ 1 línea con `qty > 0` (invariante del alta; si quedara sin líneas → `422`). En otro estado → `409`. |

**Transacciones y concurrencia (S1–S3, `.claude/rules/database.md`; en línea con el ADR 0003, todavía "Propuesta").** Cada operación que escribe en más de una tabla (alta, `PATCH`, `receive`, cierre de conteo) usa un método de repositorio detrás de un puerto de `domain` con **un único commit**; `add_movement` confirma por línea y no se reutiliza tal cual. `send`, `close`, `PATCH`, `receive` y el cierre de conteo no hacen leer-y-después-escribir: bloquean la fila de la orden o sesión (`FOR UPDATE`) o usan `UPDATE ... WHERE <estado esperado> RETURNING`; quien pierde la carrera recibe `409`. `receive` y el cierre de conteo bloquean además las filas de `ingredients` en orden de `id` (sin deadlocks).

**Topes de entrada** (constantes con nombre, `.claude/rules/fastapi.md`): ids `max_length=64`; `qty`, `qty_received` y `counted_qty` finitas (ni `NaN` ni `Infinity`) y `<= 1000000` (`MAX_STOCK_QTY`); `unit_price <= 1000000000` centavos (`MAX_UNIT_PRICE_CENTS`). Fuera de tope → `422`.

### S2 — Recepción parcial y costo vigente (`receive`, D2, D9)

`POST /api/v1/purchase-orders/{purchase_order_id}/receive` — Header **`Idempotency-Key` obligatorio** (ausente → `422`), 1–200 chars, alcance por usuario admin (`id = "{user_id}:{key}"`), TTL 24 h (patrón `OrderIdempotencyKeyORM`). `body_hash` cubre `purchase_order_id` **y** el cuerpo. Misma key + mismo hash → `200` con la respuesta guardada, sin acreditar de nuevo (se evalúa antes del estado de la orden); misma key + otro cuerpo u otra orden → `422` con `detail` en español. La key se guarda en la misma transacción que la recepción. Payload: `{lines: [{ingredient_id, qty_received, unit_price?}]}` (1–100, sin insumo repetido). Respuesta `200`: `{order: <detalle>, movements: [<movimiento>]}` — un movimiento por línea recibida: `{id, ingredient_id, qty_delta, reason: "compra", ref: <purchase_order_id>, created_at}`, `qty_delta` = lo recibido en esa llamada.

Reglas (dominio; repos solo primitivas; todo o nada en una transacción): solo desde `sent`/`partially_received` (otro estado → `409`); `qty_received` (`Qty`) `> 0`; insumo no presente en la orden o repetido → `422`; recepción acumulada por línea `<= qty_ordered - qty_received_previa` (sobre-recepción, incluida la acumulada entre tandas, → `422` sin cambios). `unit_price` ausente → vale el precio ordenado de la línea *(BE-PO-18)*. Si el precio recibido difiere, **no** se pisa `purchase_order_lines.unit_price` (queda lo ordenado) y el insumo toma como nuevo costo el precio efectivo de esa recepción (recibido si vino, ordenado si no): **último costo recibido** (D2), vía `apply_movement` con `reason="compra"`, `ref` = id de la orden. Estado resultante: todas las líneas completas → `closed`, si no → `partially_received`. Campos computados del cliente (`stock_qty`, `price_per_unit`, `qty_received` en el alta, `status`, totales) → `422` por `extra="forbid"`. Concurrencia: fila de la orden con lock; dos recepciones totales simultáneas → un `200` y el otro `409`/`422`, un solo movimiento.

| Método | Ruta | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|
| POST | `/api/v1/purchase-orders/{purchase_order_id}/receive` | Header `Idempotency-Key` + `{lines: [...]}` → `{order, movements}` | 200 / 404 / 409 / 422 | Como arriba. |
| POST | `/api/v1/purchase-orders/{purchase_order_id}/close` | `{void_remaining?: bool}` (default `false`) → detalle | 200 / 404 / 409 | Solo `sent`/`partially_received` (otro estado → `409`). Con remanente y `void_remaining` ausente o `false` → `409` sin cambios. Con `void_remaining: true` → `closed` con el remanente anulado (sin movimientos nuevos, `qty_received` intacta). Cerrar `sent` sin recibir nada: `409` sin flag, `200` con `true` *(BE-PO-19)*. |

**Borrado bloqueado (D10).** `DELETE /api/v1/calc/suppliers/{id}` y `DELETE /api/v1/ingredients/{id}`: si el proveedor o el insumo aparece en alguna orden `draft`/`sent`/`partially_received` → `409` con `detail` en español y sin cambios (solo órdenes `closed` permiten el borrado). El chequeo y el borrado van en la misma transacción, con la fila del proveedor/insumo en `FOR UPDATE`; el alta y el `PATCH` de una orden la toman `FOR SHARE`, para que una orden concurrente no escape al `409`. El borrado de ingrediente por recetas activas sigue siendo `409` con `impacted_recipes` (F1).

### S3 — Sesiones de conteo físico (`count_sessions`, D3, D7)

Estados: `open` → `closed`. Al abrir, `expected_qty` se congela con el `stock_qty` vigente de cada insumo; cargar el físico no toca stock. Catálogo cerrado de causas (dominio, D3): `merma`, `rotura`, `error_carga`, `devolucion`, `otro`; texto libre solo en el campo complementario opcional `cause_note` (≤ 200 chars). Línea de detalle: `{id, ingredient_id, ingredient_name, expected_qty, counted_qty, cause, cause_note, difference}` — `counted_qty` es `null` hasta cargar el conteo (distinto de contar `0`); `difference` es solo-escritura del servidor: `null` si `counted_qty` es `null`, si no `counted_qty - expected_qty` (string `Qty`). Detalle de sesión: `{id, status, lines: [...], created_at, closed_at, updated_at}` (`closed_at` `null` mientras `open`). Ítem de lista: `{id, status, created_at, closed_at}`.

| Método | Ruta | Payload → Respuesta | Códigos | Notas |
|---|---|---|---|---|
| POST | `/api/v1/count-sessions` | `{ingredient_ids: [...]}` → detalle (`201`) | 201 / 404 / 422 | 1–100, sin repetidos; insumo inexistente o borrado → `404`. Nace `open` con líneas `counted_qty: null`, `cause: null`, `difference: null`. |
| GET | `/api/v1/count-sessions` | `?status?,page,page_size` → `{items, total, page, page_size}` | 200 / 401 / 403 / 422 | `status ∈ {open, closed}`. |
| GET | `/api/v1/count-sessions/{count_session_id}` | — → detalle | 200 / 404 | |
| PATCH | `/api/v1/count-sessions/{count_session_id}/lines` | `{lines: [{ingredient_id, counted_qty?, cause?, cause_note?}]}` → detalle | 200 / 404 / 409 / 422 | **Solo `open`** (cerrada → `409`). Carga **parcial**: solo se actualizan las líneas enviadas; las demás quedan como estaban *(BE-CS-12)*. `lines` 1–100; insumo no presente en la sesión → `422`; `counted_qty` negativa → `422`; causa fuera de catálogo → `422`; `cause`/`cause_note` sin `counted_qty` → `422`; `counted_qty: null` explícito borra el conteo cargado (y su causa). Causa en línea **sin diferencia** → `422` *(BE-CS-13)*. Diferencia sin causa se acepta acá; se bloquea en el cierre. No genera movimientos ni toca stock. |
| POST | `/api/v1/count-sessions/{count_session_id}/close` | Sin cuerpo → `{session: <detalle>, adjustments: [<movimiento>], moved_ingredients: [<ingredient_id>]}` | 200 / 404 / 409 / 422 | Solo `open` (cerrada o cierre duplicado → `409`). Cualquier línea con `counted_qty: null` → `422`; diferencia `!= 0` sin causa → `422`. Ajuste = `counted_qty - expected_qty` (D7) solo donde difieren; un ajuste que dejaría stock negativo (stock movido tras abrir la sesión) → `422` y **ninguna** línea se ajusta. Movimientos: `{id, ingredient_id, qty_delta, reason: "ajuste", ref: <count_session_id>, created_at}`. Sin diferencias → `closed` con `adjustments: []`. `moved_ingredients`: insumos con movimientos de stock posteriores a la apertura de la sesión (aviso D7; el ajuste igual es contado − esperado). |

### S4 — Sugerencia de reposición (`GET /api/v1/ingredients/{ingredient_id}/replenishment-suggestion`, D4, D6)

Admin-only. No usa stock actual ni umbral `LOW`; no persiste nada. Consumo neto en la ventana: `consumed_qty = -(SUM(qty_delta) de reason='pedido') - (SUM(qty_delta) de reason='anulacion')` sobre `stock_movements` con `created_at >= now - window_days` (`now` UTC entra como parámetro; la ruta lo inyecta con `get_now`, el dominio no lee el reloj) (D6: las anulaciones restan el consumo de su pedido). Fórmula (dominio): `avg_daily_consumption = consumed_qty / window_days` (`Decimal`, `ROUND_HALF_UP`, 4 decimales); cobertura de **7 días**: `suggested_qty = avg_daily_consumption * 7` (`ROUND_HALF_UP`, 2 decimales); `suggested_until` = fecha UTC actual + 7 días (`YYYY-MM-DD`, siempre presente, también con sugerencia `0`). Sin consumo en la ventana → `consumed_qty = "0"`, `avg_daily_consumption = "0"`, `suggested_qty = "0"` (no es error). Respuesta: `{ingredient_id, window_days, consumed_qty, avg_daily_consumption, suggested_qty, suggested_until}` (`Qty` como string; `window_days` entero). `window_days`: default **30** (D4) si se omite; rango válido **1–365** (fuera de rango o no entero → `422`); si se envía, manda sobre el setting del admin (D4 prevé un setting de ventana; T7 lo cablea sin endpoint nuevo en T0). Insumo inexistente o borrado → `404`. Casos e2e BE-RS-01…05.

**Tablas para las migraciones siguientes** (columnas fijadas; tipos según patrón ORM existente: ids y FKs `VARCHAR` (como las tablas referenciadas, ADR 0002), `TEXT` para cantidades/precios, `TIMESTAMPTZ` para fechas):

`0036_purchase_orders.sql` — `purchase_orders(id VARCHAR PK, supplier_id VARCHAR NULL REFERENCES calc_suppliers(id) ON DELETE SET NULL, supplier_name TEXT NOT NULL, status TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL, updated_at TIMESTAMPTZ NOT NULL)`; `purchase_order_lines(id VARCHAR PK, purchase_order_id VARCHAR NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE, ingredient_id VARCHAR NOT NULL REFERENCES ingredients(id), qty_ordered TEXT NOT NULL, qty_received TEXT NOT NULL DEFAULT '0', unit_price TEXT NOT NULL, UNIQUE(purchase_order_id, ingredient_id))`; `purchase_order_idempotency_keys(id VARCHAR PK, user_id VARCHAR NOT NULL, key TEXT NOT NULL, body_hash TEXT NOT NULL, purchase_order_id VARCHAR NOT NULL REFERENCES purchase_orders(id), response_json TEXT NOT NULL, expires_at TIMESTAMPTZ NOT NULL)`.

`0037_count_sessions.sql` — `count_sessions(id VARCHAR PK, status TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL, closed_at TIMESTAMPTZ NULL, updated_at TIMESTAMPTZ NOT NULL)`; `count_session_lines(id VARCHAR PK, count_session_id VARCHAR NOT NULL REFERENCES count_sessions(id) ON DELETE CASCADE, ingredient_id VARCHAR NOT NULL REFERENCES ingredients(id), expected_qty TEXT NOT NULL, counted_qty TEXT NULL, cause TEXT NULL, cause_note TEXT NULL, UNIQUE(count_session_id, ingredient_id))`.

---

## Resumen (conteo por fase)

| Fase | Endpoints core | Routers |
|---|---|---|
| F0 Fundaciones | 12 | system, auth, auth-google, tenant |
| F1 Motor + catálogo | 20 | tenant(settings+order-window), ingredients, products(+imagen P12) |
| F2 Pedidos y stock | 21 | customers, orders |
| F3 Presupuestos + PDF + WhatsApp | 15 | budgets, pdf, webhooks |
| F4 Endurecimiento | 0 nuevos (+1 opcional contacto) | cross-cutting |
| F5 Portal + checkout e2e (P11) | 25 | orders(mine), cart, payments+webhook, customers(addresses), coupons, leads, whatsapp(sends) |
| F6 Facturación ARCA (P13) | 6 | invoicing (comprobantes + settings) |
| **Total** | **~99** | 15 routers |

### Endpoints aún por confirmar con Gaspar
1. `/tenant/settings/recalculate` (F1): ¿recálculo global síncrono o task asíncrona? (impacta UX si catálogo grande).
2. `budgets` (F3): ¿el wizard hace 1 `POST /budgets` con todo, o endpoints por paso (crear borrador → añadir ítems → enviar)? Aquí puse 1 POST + `PATCH items`.
3. `orders/{id}/quote` (F2): ¿se necesita como endpoint separado o basta con `PATCH` + `GET`?
4. Contacto: RESUELTO por F5 — `POST /leads` público (hCaptcha + rate limit) captura leads `consumer`/`business` (`p11_portal_checkout.md` RF-P11-13); entra en la allow-list pública de `security.md` #6 si se publica en la landing.
5. Inbound WhatsApp (F3/F4): ¿se habilita en la v1 o se deja out-of-scope? (define si `webhooks/whatsapp` es obligatorio o opcional de fase).
6. `tenant/order-window` (F1): GET autenticado (decisión actual: v1 no tiene catálogo público, el banner solo aparece dentro de la app). El portal de F5 es autenticado por rol (no público), así que el GET sigue autenticado; si aparece un catálogo público, el GET pasa a la allow-list de `security.md` #6.

---

## Seguridad — conformidad con los 20 ítems obligatorios
Cada endpoint de este documento cumple `security.md` (20 ítems, **sin excepción**):
- **Auth por defecto** con allow-list de 9 endpoints públicos (#6) · **RLS** por tenant + 404 anti-sondeo (#4, #7) · login Google GIS con nonce un solo uso + login-CSRF (#9, #11, #12).
- **`extra="forbid"`** + campos computados solo-escritura del servidor (#8) · validación Pydantic estricta (#14) · queries parametrizadas (#13).
- **Rate limiting** por endpoint (tabla §0) (#11) · hCaptcha en entradas públicas + firma de webhook (#12).
- Sesión en cookie estricta con TTL corto (#9) · tokens ≥256 bits como hash, sin contraseñas en v1 (#10) · Fernet en phone/email (#5).
- Schemas Response mínimos; costos/margen nunca en PDF ni WhatsApp (#17) · PDF solo URL firmada (#16).
- Headers de hardening + HTTPS forzado en el edge (#18, #19) · cero secrets en repo/build, DB no expuesta (#1–3) · scan de dependencias en CI (#20).
Verificación ítem por ítem: `security.md` → **matriz de trazabilidad** + **checklist de conformidad (20/20)**.
