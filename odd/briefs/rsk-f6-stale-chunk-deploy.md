# Brief — F6: página rota tras deploy (chunk stale) y cache de assets

Goal: tras un deploy, el cliente ve "Recargar página" en vez del error crudo de chunk; los assets con hash se sirven `immutable` y el HTML/`sw.js` revalidan. Frontend únicamente, 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `GS-15` (`doing`). ODD: `odd/tasks/rsk-f6-stale-chunk-deploy.md`. Branch: `feature/rsk-f6-stale-chunk-deploy` desde `origin/main` @ `1580bf7a`.

## Sources

- ODD: `odd/tasks/rsk-f6-stale-chunk-deploy.md` (S1–S5, D1–D3).
- `frontend/src/router/routeFallbacks.tsx:4-18` (mensaje crudo + `reset()`), `frontend/openship.json:12-39` (`no-cache` para `/(.*)`), `frontend/public/sw.js:37` (condición muerta `/_next/static/`: el build es Vite y emite `/assets/*`).
- Documentación de OpenShip (`openship.io/docs/reference/openship-json.md`): `routes.headers` estilo `vercel.json`, sin especificar el comportamiento cuando varias reglas coinciden. Reglas disjuntas salvo que se verifique y se documente lo contrario.

## Scope

1. Tests primero (rojos): error de chunk (`vite:preloadError` y los mensajes de Chrome, Firefox y Safari, incluido el de MIME type) → se ofrece "Recargar página" y no se muestra el mensaje crudo; error genérico → comportamiento actual.
2. `routeFallbacks.tsx`: detección del error de import y recarga completa como recuperación principal (`reset()` queda como opción secundaria).
3. `openship.json`: seguir S2 del ODD. `/assets/*` → `immutable`; HTML, `sw.js` y archivos sin hash → `no-cache`; los headers de seguridad se conservan en todas las reglas. Resolver primero el riesgo de `spaFallback`; si no se puede, entregar sin el cambio de cache y dejarlo en el Log.
4. `sw.js`: quitar la condición muerta `/_next/static/`; no agregar `/assets/`.
5. Elyx solo si el cambio altera una pantalla en `odd/elyx/design/sync.json` (verificar al implementar).

## Do NOT

- No reescribir el modelo de cache del SW sin evidencia.
- No cachear el HTML ni `sw.js`.
- No tocar el backend.

## Gates

```bash
cd frontend && npx eslint src && npx tsc --noEmit && npm test && npm run build
git diff --stat   # solo frontend (+ .elyx si aplica) + Log del ODD
```

Expected: lint, typecheck, tests y build verdes. Verificación de deploy real: pendiente salvo que se haga (dejarlo explícito en el Log).
