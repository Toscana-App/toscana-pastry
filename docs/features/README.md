# Funcionalidades y módulos

Mirar acá antes de construir algo: puede que ya exista. Actualizar la fila en el mismo PR que la cambia.
El requerimiento detallado está en la spec; si algo está terminado o no lo dicen el código y sus tests.

## Qué hace cada rol

| Rol en la app | Valor en el código | Puede |
|---|---|---|
| Administrador | `admin` | Todo el panel: catálogo, costos, stock, pedidos, presupuestos, cupones, consultas, facturación, documentos ARCA |
| Negocio (revendedor) | `negocio` | Catálogo con precio de reventa, carrito, checkout, sus pedidos y perfil |
| Cliente | `customer` | Lo mismo con precio de consumidor final; puede pedir convertirse en negocio |
| Sin sesión | | Inicio, contacto, login, registro, recuperar contraseña, seguimiento por QR y PDF por enlace |

La documentación y la UI dicen "cliente"; el valor persistido es `customer`.

## Mapa de módulos

Rutas del backend: `backend/src/api/v1/<paquete>/`, `backend/src/domain/` y `backend/src/data/repositories/`.
En el frontend, `m/` es `frontend/src/modules/`, `c/` es `frontend/src/components/` y `s/` es `frontend/src/services/`.

| Funcionalidad | API | Dominio | Frontend | Pantalla | Spec |
|---|---|---|---|---|---|
| Sesión y cuentas | `auth`, `profile` | `auth/`, `profile.py` | `c/auth`, `c/profile`, `s/authService.ts`, `m/profile` (avisos del pedido por mail) | `/login`, `/registro`, `/recuperar`, `/profile` | [p01](../specs/p01_auth.md) |
| Alta de cliente y de negocio | `tenant`, `business_applications`, `admin` | `business_application.py` | `m/onboarding`, `c/admin` | `/onboarding/*`, `/admin` | [p01](../specs/p01_auth.md), [ADR 0001](../adr/0001-derive-business-pending-from-application-status.md) |
| Ingredientes y stock | `ingredients` | `stock.py`, `ingredients_import.py` | `m/ingredients` | `/admin/ingredients` | [p02](../specs/p02_ingredients.md) |
| Productos, recetas y variantes | `products` | `product_price.py`, `variants.py`, `image_*.py` | `m/products` | `/productos` | [p03](../specs/p03_products_list.md), [p04](../specs/p04_product_detail.md), [p12](../specs/p12_product_media.md) |
| Motor de precios | `pricing` | `pricing.py`, `pricing_service.py` | `m/products` | Formulario de producto | [p04](../specs/p04_product_detail.md) |
| Configuración del negocio | `settings`, `order_window`, `admin` (cuenta para transferir), `storefront` (datos del local) | `order_window.py`, `bank_account.py`, `storefront.py` | `m/settings` | `/admin/settings` | [p05](../specs/p05_settings.md) |
| Calculadora de costos | `calc` | `calc_*.py` | `c/calc`, `s/calc*Service.ts` | `/admin/calculator/*` | p02 a p05, secciones CC |
| Catálogo y lista de precios | `products` | `store_variants.py`, `pricing_service.py` | `c/catalog`, `c/portal`, `s/storeService.ts` | `/`, `/products`, `/tienda/$id` | [p11](../specs/p11_portal_checkout.md) |
| Carrito y cupones | `cart`, `coupons` | `cart.py`, `coupon.py` | `c/cart`, `c/admin`, `s/cartService.ts` | `/carrito`, `/admin` | [p11](../specs/p11_portal_checkout.md) |
| Checkout y cobro | `orders`, `webhooks`, `payment_methods`, `storefront` | `checkout_provider.py`, `payment_states.py`, `receipt.py`, `bank_account.py` | `c/checkout`, `c/orders`, `s/ordersService.ts`, `m/payments` (medios de pago y datos para transferir), `m/storefront` (dirección y horario de retiro) | `/checkout`, `/my-orders` | [p11](../specs/p11_portal_checkout.md) |
| Pedidos (admin) | `orders`, `customers` | `order.py`, `orders.py`, `order_states.py`, `order_pricing.py` | `m/orders` | `/pedidos` | [p06](../specs/p06_orders.md) |
| Entrega con QR | `delivery` | `delivery.py` | `m/delivery`, `s/deliveryService.ts` | `/entrega/$token` | [endpoints](../specs/api_endpoints.md) |
| Presupuestos | `budgets` | `budgets.py`, `budget_pricing.py` | `m/budgets` | `/presupuestos` | [p07](../specs/p07_budget_client.md), [p08](../specs/p08_budget_summary.md) |
| PDF | `pdf` | `pdf.py` | Botones en pedidos, presupuestos y facturas | | [p09](../specs/p09_pdf.md) |
| WhatsApp | `whatsapp` | `whatsapp*.py` | `m/orders`, `m/budgets` | | [p10](../specs/p10_whatsapp.md) |
| Facturación ARCA | `invoicing` | `invoicing.py` | `m/invoicing` | Detalle de pedido | [p13](../specs/p13_invoicing.md) |
| Documentos ARCA | `arca` (proxy) | | `m/arca`, `c/arca` | `/admin/arca/*` | `odd/tasks/arca-doc-processing.md` |
| Importar CSV | `imports` | `imports.py` | `m/imports` | Diálogo en los listados | [csv-import](../specs/csv-import.md) |
| Consultas de contacto | `leads` | `lead.py` | `c/contact`, `c/admin`, `s/leadsService.ts` | `/contact`, `/admin` | [endpoints](../specs/api_endpoints.md) |
| Métricas de ventas | `dashboard` | `dashboard.py` | Sin pantalla propia; `c/calc/Dashboard` es de la calculadora | | [endpoints](../specs/api_endpoints.md) |

## Dos calculadoras, no una

El motor de `pricing.py` pone precio a los productos que se venden. La calculadora (`calc_*`) es una herramienta aparte
del admin, con sus propias tablas, materiales y versiones. No comparten datos: cambiar una no cambia la otra.
