# Brief — F2 frontend: mostrar refunded / charged_back

Goal: admin y detalle de pedido muestran `refunded` y `charged_back` con textos en español, sin revertir la marca "pagado". 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `CP-10` (`doing`). ODD: `odd/tasks/rsk-f2-refunds-chargebacks.md`. Branch: `feature/rsk-f2-refunds-frontend` desde `origin/main` @ `1580bf7a`. Requisito: el backend `CP-09` ya mergeado en `main` (contrato de estados).

## Sources

- ODD: `odd/tasks/rsk-f2-refunds-chargebacks.md` (S6, D4).
- `frontend/src/types/orders.ts:108` (`payment_status` string libre), `frontend/src/components/orders/MyOrdersPage.tsx:50` (agrupación de estados terminales) y los componentes de admin/detalle de pedido que muestran el estado de pago.

## Scope

1. Tests primero (rojos): pedido `refunded` → badge "Reembolsado" y la marca "Pagado" sigue visible; `charged_back` → etiqueta distinta ("Contracargo") de la del reembolso; `failed` → comportamiento actual.
2. `frontend/src/types/orders.ts`: valores nuevos en el tipo de estado de pago si aplica (sin `any`).
3. Componentes de admin y detalle: badges/etiquetas de `refunded` y `charged_back` en español.
4. Elyx: si el cambio altera una pantalla en `odd/elyx/design/sync.json`, actualizar la `.elyx` y `design_sync.py stamp` en el mismo PR.

## Do NOT

- No revertir ni ocultar la marca de pagado.
- No tocar el backend ni el webhook.
- No agregar traducciones ni cambiar textos no relacionados.

## Gates

```bash
cd frontend && npx eslint src && npx tsc --noEmit && npm test && npm run build
git diff --stat   # solo frontend + .elyx si aplica
```

Expected: lint, typecheck, tests y build verdes.
