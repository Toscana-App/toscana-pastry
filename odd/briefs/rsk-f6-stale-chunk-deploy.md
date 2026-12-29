# Brief — F6: página rota tras deploy (chunk stale) y cache de assets

Goal: tras un deploy, el cliente ve "Recargar página" en vez del error crudo de chunk; los assets con hash se sirven `immutable` y el HTML/`sw.js` revalidan. Frontend únicamente, 1 PR, draft desde el primer commit. No mergear sin OK de Gaspar.
Kanvas: `GS-15` (`doing`). ODD: `odd/tasks/rsk-f6-stale-chunk-deploy.md`. Branch: `feature/rsk-f6-stale-chunk-deploy` desde `origin/main` @ `1580bf7a`.

## Sources

- ODD: `odd/tasks/rsk-f6-stale-chunk-deploy.md` (S1–S5, D1–D3).
- `frontend/src/router/routeFallbacks.tsx:4-18` (mensaje crudo + `reset()`), `frontend/openship.json:12-39` (`no-cache` para `/(.*)`), `frontend/public/sw.js` (cache de `/_next/static/` y navegaciones).
- Documentación de OpenShip (`openship.io/docs/reference/openship-json.md`): `routes.headers` estilo `vercel.json`, sin especificar el comportamiento cuando varias reglas coinciden. Reglas disjuntas salvo que se verifique y se documente lo contrario.

## Scope

1. Tests primero (rojos): error de chunk (`Failed to fetch dynamically imported module`, `Loading chunk ... failed`, `ChunkLoadError`) → se ofrece "Recargar página" y no se muestra el mensaje crudo; error genérico → comportamiento actual.
2. `routeFallbacks.tsx`: detección del error de import y recarga completa como recuperación principal (`reset()` queda como opción secundaria).
3. `openship.json`: `/_next/static/*` → `public, max-age=31536000, immutable`; HTML y `sw.js` → revalidación (`no-cache`). Fuentes disjuntas; sin depender del orden de evaluación.
4. Revisar `frontend/public/sw.js` y solo cambiarlo si la revisión muestra que puede servir chunks de una versión anterior (documentar en el Log).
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
