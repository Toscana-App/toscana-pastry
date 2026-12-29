# Ola 1 — Casos de prueba e2e (Given / When / Then)

Plan: `odd/tasks/ola1_nucleo_stock_costo.md`. Baseline: `origin/main@5697a826` (28/12/2026).

Estado: **definidos, no ejecutados**. Compras, conteo y sugerencia no existen todavia. Rutas, tablas, columnas, codigos HTTP y pantallas nuevas son propuestas que T0 debe fijar; si T0 las cambia, se actualizan aca.

## Reglas de verificacion

1. Backend: uvicorn real + Postgres real, sobre el harness `backend/e2e/` (base `toscana_e2e_db`). Frontend: navegador contra el build de produccion y la misma base.
2. Cada caso termina con una verificacion SQL (**DB**) en una conexion propia, distinta de la de la API. Un 2xx o un texto en pantalla no alcanza.
3. Casos de error: se toma un snapshot antes del When y la DB debe quedar identica. Se abrevia **DB: sin cambios** = `SNAP` antes == `SNAP` despues.
4. `SNAP` = filas completas, ordenadas por id, de `ingredients`, `stock_movements`, `purchase_orders`, `purchase_order_lines`, `count_sessions`, `count_session_lines`.
5. Cantidades y precios se comparan como `numeric` (`stock_qty` y `price_per_unit` son texto). En la API el dinero va en centavos enteros y las cantidades como string (`api/v1/money.py`); la DB guarda pesos: `1500` en API = `15.00` en DB. Los `unit_price` de los casos son centavos; la UI trabaja en pesos.
6. Cada caso siembra sus propios datos y no depende de otro.

Datos base: `A` = admin, `N` = negocio, `C` = cliente. Proveedor `P1`. Insumos `H` (harina, kg, stock 10, costo 10.00, umbral 2) y `Z` (azucar, kg, stock 5, costo 8.00, umbral 1). Producto `T` cuya receta usa 0.5 kg de `H`.

Consultas reutilizadas:

```sql
-- Q_ING(x)
SELECT stock_qty::numeric, price_per_unit::numeric FROM ingredients WHERE id = :x;
-- Q_MOV(ref)
SELECT ingredient_id, qty_delta::numeric, reason FROM stock_movements WHERE ref = :ref ORDER BY ingredient_id, created_at;
-- Q_PO(po)
SELECT status, supplier_id FROM purchase_orders WHERE id = :po;
SELECT ingredient_id, qty_ordered::numeric, qty_received::numeric, unit_price::numeric FROM purchase_order_lines WHERE purchase_order_id = :po ORDER BY ingredient_id;
-- Q_CS(cs)
SELECT status FROM count_sessions WHERE id = :cs;
SELECT ingredient_id, expected_qty::numeric, counted_qty::numeric, cause FROM count_session_lines WHERE count_session_id = :cs ORDER BY ingredient_id;
-- Q_INV (invariante de stock, al final de todo caso de exito; `baseline` = id, stock y hora que captura el test al sembrar, no es una tabla de la app)
SELECT i.id FROM ingredients i JOIN baseline b ON b.id = i.id
LEFT JOIN stock_movements m ON m.ingredient_id = i.id AND m.created_at > b.seeded_at
GROUP BY i.id, i.stock_qty, b.stock_qty
HAVING i.stock_qty::numeric <> b.stock_qty + COALESCE(SUM(m.qty_delta::numeric), 0);  -- esperado: 0 filas
```

## Compras — backend

### BE-PO-01 Crear y enviar una orden (happy)
- Given `P1`, `H`, `Z`.
- When `A` hace `POST /api/v1/purchase-orders` con `H` 20 a 1200 y `Z` 10 a 900, y despues `POST /{po}/send`.
- Then 201 y 200.
- DB: `Q_PO` = `sent`, `P1`; lineas `H (20, 0, 12.00)`, `Z (10, 0, 9.00)`. `Q_ING(H)` = `(10, 10.00)`, `Q_ING(Z)` = `(5, 8.00)`. `Q_MOV(po)` = 0 filas.

### BE-PO-02 Recepcion total en una sola vez (happy)
- Given orden `sent`: `H` 20 a 1200.
- When `A` recibe `H` 20.
- Then 200.
- DB: `status = closed`; `qty_received = 20`; `Q_ING(H)` = `(30, 12.00)`; `Q_MOV(po)` = una fila `(H, +20, compra)`.

### BE-PO-03 Recepcion en dos tandas (happy)
- Given orden `sent`: `H` 20 a 1200, `Z` 10 a 900.
- When `A` recibe `H` 8; verificar; despues recibe `H` 12 y `Z` 10.
- Then 200 en ambas.
- DB tanda 1: `partially_received`; `qty_received` `H=8`, `Z=0`; stock `H=18`, `Z=5`; 1 movimiento.
- DB tanda 2: `closed`; `H=20`, `Z=10`; stock `H=30`, `Z=15`; 3 movimientos `compra` que suman `H +20`, `Z +10`.

### BE-PO-04 Precio recibido distinto del ordenado (happy, depende de D2)
- Given orden `sent`: `H` 20 a 1200.
- When `A` recibe `H` 20 con `unit_price` 1500.
- Then 200.
- DB (D2 = ultimo costo): `price_per_unit = 15.00`; `purchase_order_lines.unit_price = 12.00` (lo ordenado no se pisa). Si D2 = promedio ponderado: `(10*10.00 + 20*15.00)/30 = 13.33`.

### BE-PO-05 El costo nuevo llega al precio de producto sin persistirlo (happy)
- Given `T` con su precio leido antes; orden `sent` de `H` a 2000.
- When `A` recibe todo y vuelve a leer el precio de `T`.
- Then el precio derivado es igual al de un producto gemelo cuyo insumo se sembro directamente con costo `20.00`.
- DB: `price_per_unit` de `H` = `20.00`; las filas de `products` y `recipe_items` de `T` identicas a antes.

### BE-PO-06 Cerrar anulando el remanente (happy)
- Given orden `partially_received` (`H` 8 de 20).
- When `A` hace `POST /{po}/close` con `void_remaining: true`.
- Then 200.
- DB: `closed`; `qty_received = 8`; stock `H = 18`; sigue habiendo 1 solo movimiento.

### BE-PO-07 Cerrar con remanente sin anular (error)
- Given orden `partially_received`.
- When `POST /{po}/close` sin `void_remaining` y, aparte, con `false`.
- Then 409 en ambos.
- DB: sin cambios; `status = partially_received`.

### BE-PO-08 Recibir de mas (error)
- Given orden `sent`: `H` 20, `Z` 10.
- When `A` recibe en un mismo request `H` 5 y `Z` 11.
- Then 422.
- DB: sin cambios. Tampoco se acredito `H` (todo o nada).

### BE-PO-09 Recibir de mas sumando tandas (error)
- Given `H` 8 ya recibido de 20.
- When `A` recibe `H` 12.001.
- Then 422.
- DB: sin cambios; `qty_received = 8`.

### BE-PO-10 Recibir en estado invalido (error)
- Given una orden `draft` y otra `closed`.
- When `A` intenta recibir en cada una.
- Then 409.
- DB: sin cambios.

### BE-PO-11 Editar o reenviar una orden ya enviada (error)
- Given orden `sent`.
- When `PATCH /{po}` y `POST /{po}/send`.
- Then 409 en ambos.
- DB: sin cambios.

### BE-PO-12 Entradas invalidas al crear (error, tabla)
- Given `P1`, `H`.
- When `POST` con: sin lineas; `qty` 0; `qty` negativa; `unit_price` negativo; proveedor inexistente; insumo inexistente; insumo borrado; insumo repetido en dos lineas.
- Then 422 en validacion, 404 en referencia inexistente (T0 fija el codigo exacto).
- DB: sin cambios; `SELECT count(*) FROM purchase_orders` = 0.

### BE-PO-13 Campos calculados o desconocidos (error)
- Given orden `sent`.
- When se manda `status`, `qty_received` al crear, `stock_qty` o `price_per_unit` al recibir.
- Then 422.
- DB: sin cambios.

### BE-PO-14 Sin permiso (error, tabla)
- Given orden `sent`.
- When anonimo, `N` y `C` llaman crear, listar, ver, editar, enviar, recibir y cerrar.
- Then 401 anonimo, 403 `N` y `C`; la respuesta no incluye costos.
- DB: sin cambios.

### BE-PO-15 Recepciones concurrentes (error)
- Given orden `sent`: `H` 20.
- When dos requests simultaneos reciben `H` 20.
- Then exactamente un 200 y el otro 409 o 422.
- DB: stock `H = 30` (no 50); 1 movimiento `compra`; `qty_received = 20`.

### BE-PO-16 Falla a mitad de la recepcion (error, integracion)
- Given orden `sent` de 2 lineas y una falla inyectada en el repositorio despues del primer movimiento. Vive en `backend/tests/integration/`, no en el harness.
- When `A` recibe todo.
- Then 500.
- DB: sin cambios (ni stock, ni movimientos, ni costo, ni estado).

### BE-PO-17 Cantidades invalidas al recibir (error, tabla)
- Given orden `sent`: `H` 20.
- When `A` recibe con `qty_received` 0 o negativa, sin lineas, con `H` repetido en dos lineas, o un insumo que no esta en la orden.
- Then 422.
- DB: sin cambios.

### BE-PO-18 Recibir sin precio (happy, a confirmar en T0)
- Given orden `sent`: `H` 20 a 1200.
- When `A` recibe `H` 20 sin `unit_price`.
- Then 200. Recomendado: vale el precio ordenado.
- DB: `price_per_unit = 12.00`; `Q_MOV(po)` = `(H, +20, compra)`.

### BE-PO-19 Cerrar una orden enviada sin recibir nada (happy y error, a confirmar en T0)
- Given orden `sent`.
- When `POST /{po}/close` sin `void_remaining` y despues con `true`.
- Then recomendado: 409 y despues 200.
- DB: tras el 409, sin cambios; al final `closed`, `qty_received = 0`, 0 movimientos, stock y costo intactos.

### BE-PO-20 Borrar proveedor o insumo con orden abierta (error, depende de D10)
- Given orden `sent` de `P1` con `H`.
- When `A` borra `P1` y, aparte, `H`.
- Then recomendado: 409.
- DB: sin cambios; proveedor, insumo y orden siguen.

## Compras — frontend

### FE-PO-01 Alta, envio y recepcion en dos tandas (happy)
- Given `A` logueado.
- When crea la orden desde `/admin/compras/new`, la envia, recibe parcial y despues el resto desde el detalle.
- Then la UI muestra borrador, enviada, recepcion parcial y cerrada, con el remanente correcto.
- DB: despues de cada paso, `Q_PO`, `Q_ING` y `Q_MOV` como en BE-PO-01 y BE-PO-03.

### FE-PO-02 Recibir de mas (error)
- Given orden enviada `H` 20.
- When `A` carga 25 y confirma.
- Then mensaje de error en espanol; el formulario conserva lo cargado.
- DB: sin cambios.

### FE-PO-03 Cerrar con remanente (happy y error)
- Given orden parcial.
- When `A` toca cerrar y cancela la confirmacion; despues toca cerrar y confirma anular.
- Then al cancelar sigue parcial; al confirmar queda cerrada.
- DB: tras cancelar, sin cambios; tras confirmar, `closed` y stock sin movimiento nuevo.

### FE-PO-04 Doble click en recibir (error)
- Given orden enviada con recepcion de `H` 8 cargada.
- When `A` hace doble click en confirmar.
- Then un solo request efectivo; el boton queda deshabilitado mientras envia.
- DB: 1 movimiento `+8`; `qty_received = 8`; stock `18`.

### FE-PO-05 Rol sin permiso (error)
- Given `N` o `C` logueado.
- When abre `/admin/compras` y el detalle por URL directa.
- Then redireccion o pantalla sin permiso; ningun costo en el DOM y el navegador no hace requests a `/purchase-orders`. El 403 de la API lo cubre BE-PO-14.
- DB: sin cambios.

### FE-PO-06 Sesion vencida o API caida al recibir (error)
- Given formulario de recepcion cargado.
- When se borran las cookies de acceso y de refresh, para que falle el reintento de `lib/api.ts` (caso 1), o se corta la API (caso 2) y se confirma.
- Then pide login o muestra error con reintento; no muestra exito.
- DB: sin cambios.

### FE-PO-07 Validacion del alta (error)
- Given `A` en `/admin/compras/new`.
- When guarda sin proveedor, sin lineas, o con cantidad 0.
- Then error junto al campo y no se envia el request.
- DB: sin cambios; 0 ordenes.

### FE-PO-08 Editar un borrador (happy)
- Given orden `draft`: `H` 20.
- When `A` cambia a 15, agrega `Z` 10 y guarda.
- Then el detalle muestra las dos lineas.
- DB: `draft`; lineas `H 15`, `Z 10`; sin movimientos.

### FE-PO-09 Recibir con precio distinto (happy, depende de D2)
- Given orden `sent`: `H` 20 a 12,00.
- When `A` recibe todo cargando 15,00.
- Then la UI muestra el costo que devuelve el servidor.
- DB: como BE-PO-04.

## Conteo fisico — backend

### BE-CS-01 Sesion con sobrante y faltante (happy)
- Given `H` 10, `Z` 5.
- When `A` crea sesion, carga `H` 8 causa `merma` y `Z` 6 causa `error_carga`, y cierra.
- Then 201, 200, 200.
- DB: `Q_CS` = `closed`; lineas `(H,10,8,merma)`, `(Z,5,6,error_carga)`; `Q_MOV(cs)` = `(H,-2,ajuste)`, `(Z,+1,ajuste)`; stock `H=8`, `Z=6`; costos sin cambios.

### BE-CS-02 Solo se ajustan las diferencias (happy)
- Given `H` 10, `Z` 5.
- When cuenta `H` 10 (sin causa) y `Z` 4, y cierra.
- DB: un solo movimiento `(Z,-1,ajuste)`; `H` sin movimiento.

### BE-CS-03 Sesion sin diferencias (happy)
- When cuenta todo igual y cierra.
- DB: `closed`; `Q_MOV(cs)` = 0 filas; stock intacto.

### BE-CS-04 Cargar el conteo no toca stock (happy)
- Given sesion `open`.
- When `PATCH /{cs}/lines`.
- DB: `counted_qty` guardado; `status = open`; `ingredients` y `stock_movements` sin cambios.

### BE-CS-05 Diferencia sin causa (error)
- When cierra con `H` 8 sin causa.
- Then 422.
- DB: sin cambios; `status = open`.

### BE-CS-06 Cierre con lineas sin contar (error, a confirmar en T0)
- When cierra con `Z` sin `counted_qty`.
- Then 422.
- DB: sin cambios. Sin contar no es lo mismo que contar 0.

### BE-CS-07 Entradas invalidas (error, tabla)
- When sesion sin insumos; con insumo inexistente, borrado o repetido; `counted_qty` negativa; causa fuera de catalogo (D3); insumo que no esta en la sesion; `expected_qty` mandado por el cliente.
- Then 422 o 404.
- DB: sin cambios.

### BE-CS-08 Cerrar dos veces o editar cerrada (error)
- Given sesion `closed`.
- When `POST /close` (tambien dos simultaneos sobre una sesion abierta) y `PATCH /lines`.
- Then 409; en el concurrente, un 200 y un 409.
- DB: un solo juego de ajustes.

### BE-CS-09 Consumo durante el conteo (depende de D7)
- Given sesion abierta con `H` esperado 10.
- When se confirma un pedido que consume 1 kg (stock 9), se cuenta `H` 8 y se cierra.
- Then segun D7. Recomendado: ajuste = contado - esperado = -2.
- DB (recomendado): movimientos `pedido -1` y `ajuste -2`; stock `7`. Ese resultado asume que el conteo (8) se hizo antes de consumir; si se conto despues, seria incorrecto. Por eso D7 lo tiene que decidir el dueno.

### BE-CS-10 Ajuste que dejaria stock negativo (error)
- Given esperado 10; antes del cierre el stock baja a 1; contado 0 (ajuste -10).
- When cierra una sesion con ademas una linea valida de `Z`.
- Then 422.
- DB: sin cambios respecto del momento previo al cierre; tampoco se ajusto `Z`; `status = open`.

### BE-CS-11 Sin permiso (error)
- When anonimo, `N`, `C` en crear, listar, ver, cargar y cerrar.
- Then 401 / 403.
- DB: sin cambios.

### BE-CS-12 Carga parcial de lineas (happy, a confirmar en T0)
- Given sesion con `H` y `Z`.
- When `PATCH /lines` solo con `H` y despues solo con `Z`.
- Then 200. Recomendado: parcial, no reemplaza lo anterior.
- DB: las dos lineas con su `counted_qty`; stock sin cambios.

### BE-CS-13 Causa en linea sin diferencia (error, a confirmar en T0)
- Given sesion con `H` 10.
- When carga `H` 10 con causa `merma`.
- Then recomendado: 422.
- DB: sin cambios.

## Conteo fisico — frontend

### FE-CS-01 Flujo completo (happy)
- Given `A` en `/admin/conteo`.
- When elige `H` y `Z`, carga fisico y causas, y cierra.
- Then muestra las diferencias y los ajustes devueltos por el servidor.
- DB: como BE-CS-01.

### FE-CS-02 Falta la causa (error)
- When cierra con diferencia sin causa.
- Then la linea queda marcada con el error.
- DB: sin cambios; `open`.

### FE-CS-03 Retomar una sesion abierta (happy)
- When carga cantidades, guarda, recarga la pagina y vuelve a entrar.
- Then ve lo cargado.
- DB: `counted_qty` igual a lo mostrado; stock sin cambios.

### FE-CS-04 Cierre ya hecho en otra pestana (error)
- Given la misma sesion abierta en dos pestanas.
- When cierra en una y despues en la otra.
- Then la segunda muestra que ya esta cerrada.
- DB: un solo juego de ajustes.

### FE-CS-05 Crear una sesion sin insumos (error)
- Given `A` en `/admin/conteo`.
- When intenta crear sin elegir insumos.
- Then error y no se envia el request.
- DB: 0 sesiones.

## Sugerencia de reposicion

Los consumos se generan confirmando pedidos reales (`PATCH /api/v1/orders/{id}/status`), no insertando movimientos. Excepcion: para fechas fuera de ventana el test corre `created_at` hacia atras.

### BE-RS-01 Sugerencia desde consumo real (happy)
- Given pedidos confirmados de `T` que consumen 6 kg de `H` dentro de la ventana de 30 dias.
- When `GET /api/v1/ingredients/{H}/replenishment-suggestion?window_days=30`.
- Then `consumed_qty` 6, promedio 0.2, `suggested_qty` segun la formula que fije T0.
- DB: `SELECT -SUM(qty_delta::numeric) FROM stock_movements WHERE ingredient_id=:H AND reason IN ('pedido') AND created_at >= now() - interval '30 days'` = 6. `SNAP` sin cambios (la lectura no escribe).

### BE-RS-02 Respeta la ventana (happy)
- Given 6 kg dentro y 9 kg con fecha de hace 45 dias.
- Then con 30 dias: 6. Con 60 dias: 15. Los 45 dias se simulan con un `UPDATE` de `created_at` desde la conexion del test.
- DB: las dos sumas SQL coinciden; sin cambios.

### BE-RS-03 Sin consumo (happy, borde)
- Given solo movimientos `compra`, `merma` y `ajuste`.
- Then `consumed_qty` 0 y `suggested_qty` 0.
- DB: 0 filas `pedido`; sin cambios.

### BE-RS-04 Pedido anulado (depende de D6)
- Given pedido confirmado y despues cancelado (6 kg).
- Then recomendado: `consumed_qty` 0.
- DB: existen `pedido -6` y `anulacion +6` con el mismo `ref`; stock igual al inicial.

### BE-RS-05 Parametros y permisos (error)
- When `window_days` 0, negativo, texto o fuera del maximo; insumo inexistente; anonimo, `N`, `C`.
- Then 422, 404, 401, 403.
- DB: sin cambios.

### FE-RS-01 Tarjeta en el detalle (happy)
- Given los datos de BE-RS-01.
- When `A` abre `/admin/ingredients/{H}`.
- Then la tarjeta muestra consumo, promedio y sugerido.
- DB: el consumo mostrado = la suma SQL; sin cambios.

### FE-RS-02 Sin consumo o endpoint caido (error)
- Given (a) un insumo sin movimientos `pedido`; (b) el endpoint de sugerencia responde 500.
- When `A` abre el detalle del insumo.
- Then sin consumo lo dice; si el endpoint falla, la tarjeta muestra error y el resto del detalle funciona.
- DB: sin cambios.

## Flujo completo de la ola

### E2E-01 Comprar, consumir, contar, reponer (happy)
- Given `H` stock 10, costo 10.00.
- When (1) recibe 20 kg a 1500; (2) confirma pedidos que consumen 6 kg; (3) cuenta 23 kg, causa `merma`, y cierra; (4) pide la sugerencia.
- Then cada paso responde bien.
- DB: stock `30`, `24`, `23`; `price_per_unit = 15.00` (D2 = ultimo costo); movimientos `compra +20`, `pedido` (total -6), `ajuste -1`; consumo sugerido = 6 (no incluye el ajuste); `Q_INV` = 0 filas.

### E2E-02 Stock insuficiente, se compra y se reintenta (error y recuperacion)
- Given `H` stock 1; pedido que necesita 6 kg.
- When confirma (falla), recibe 20 kg y vuelve a confirmar.
- Then primero rechazo, despues 200.
- DB: tras el rechazo, pedido en `new` y sin movimientos; al final `confirmed`, stock `15`.

## Decisiones nuevas que salieron al escribir los casos (pendientes de OK del dueno)

- **D6 consumo neto de anulaciones.** S4 dice solo `pedido`, pero cancelar un pedido confirmado escribe `anulacion` (`domain/use_cases/order_stock_effects.py`). Recomendacion: restar las anulaciones; si no, se sugiere reponer de mas.
- **D7 movimientos durante un conteo abierto.** El esperado se congela al abrir. Recomendacion: ajuste = contado - esperado, y avisar en el cierre los insumos que se movieron desde la apertura.
- **D8 runner de navegador.** `frontend/e2e/` solo tiene un script `.mjs`; no hay runner declarado. Recomendacion: agregar `@playwright/test` como devDependency. Es una dependencia nueva y requiere OK.
- **D9 reenvio de una recepcion parcial.** Sin clave de idempotencia, repetir un request parcial acredita dos veces (BE-PO-15 solo cubre la recepcion total). Recomendacion: `Idempotency-Key` en `receive`, como en pedidos (`OrderIdempotencyKeyORM`).
- **D10 borrar proveedor o insumo con orden abierta.** Recomendacion: 409.

## Fuera de cobertura

Carga con volumen, migraciones SQL sobre una base existente, accesibilidad y vista movil. Filtros y paginacion de los listados.
