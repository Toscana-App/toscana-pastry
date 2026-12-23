# Elyx — relevamiento UI (capturas previas)

Proyecto Elyx con raíz en `odd/` (`odd/elyx.json`). Cada captura final de
`odd/evidence/ui-audit/` (2026-12-21) está registrada como un frame por
archivo en `screens/`, con la imagen como fill, `doc:` con ruta/título/
encabezados/digest DOM y `meta` {role, route, source, viewport, theme}.

## Cobertura

| Rol | Pantallas registradas | Origen |
|---|---|---|
| admin | 30 (desktop light) | `evidence/ui-audit/admin/` + digest |
| anon | 15 (desktop light/dark + mobile light: home, login, contact, unauthorized, 404) | `evidence/ui-audit/anon/` + digest |
| cliente | 7 (mobile light: home, products, carrito, checkout, my-orders, profile, tienda 404) | `evidence/ui-audit/cliente/` — sin digest |
| negocio | 0 | `evidence/ui-audit/negocio/` está vacío: gap, no se inventó |

Total: 52 archivos `.elyx`.

## No registrado

- Las 53 capturas `*.loading.*` (skeleton/loading): quedan como evidencia
  cruda en `evidence/`; no se duplicaron como pantallas.
- Las pantallas Elyx son fotos de referencia (image fill), no reconstrucciones
  de layout con componentes. Para prototipar una pantalla, partir de su
  captura y reconstruirla con layers/tokens.

## Verificación

`elyx diagnostics odd` → 0 errores, 0 warnings (tras `elyx normalize -w`).
Renders de muestra: admin desktop light, login desktop dark, carrito mobile.
