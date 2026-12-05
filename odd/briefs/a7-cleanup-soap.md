# Brief A7 — cleanup del SOAP propio (T6)

Tarea: T6 de `odd/tasks/afrelay-migration.md`. Retiro final del cliente
SOAP: `wsaa.py`, `wsfe.py`, `ssl_session.py`, sus tests, las dependencias
`zeep`/`cryptography` y los campos `afip_*` de config (inertes desde T3).

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Spec S7 + Gates G4.
- `backend/src/data/invoicing/` actual: `wsaa.py` (273), `wsfe.py` (221),
  `ssl_session.py` (40), `afrelay_client.py` (vivo desde T3/T4).
- `backend/src/core/config.py`: los campos `afip_env`, `afip_private_key_path`,
  `afip_cert_path`, `afip_private_key`, `afip_cert`, `afip_wsaa_url`,
  `afip_wsfe_url` — inertos desde T3 (solo los leía la vieja fábrica de
  `wsfe.py`).

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`.
- Precondición: T4 hecha (wiring AFRelay vivo) y suite verde.
- Suite: `cd backend && python -m pytest -q`. Baseline (post-T4) verde antes
  de empezar.
- **No commitear ni pushar** — el orquestador lo hace.

## TDD: RED primero
El "rojo" es el gate de grep: antes del cleanup,
`grep -rnE "zeep|WsaaClient|WsfeClient|ssl_session|create_afip_ssl_context" backend/src backend/tests`
→ tiene coincidencias; después → vacío. Si el gate falla después del borrado,
algo sigue importando lo que se borró: es el bug a perseguir (no se parchea
siniestro: se encuentra el import residual).

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `backend/src/data/invoicing/wsaa.py` | BORRAR |
| `backend/src/data/invoicing/wsfe.py` | BORRAR (la fábrica `build_afip_client` ya vive en `afrelay_client.py` desde T4) |
| `backend/src/data/invoicing/ssl_session.py` | BORRAR |
| `backend/tests/unit/data/test_afip_wsaa.py` (318) | BORRAR |
| `backend/tests/unit/data/test_afip_wsfe.py` (272) | BORRAR |
| `backend/src/core/config.py` | REFACTOR LOCAL: retiro de los 7 campos `afip_*` (listados arriba) + referencias en docstrings |
| `backend/.env.example` | REFACTOR LOCAL: retiro de las líneas `AFIP_*` (`AFIP_ENV`, `AFIP_PRIVATE_KEY_PATH`, `AFIP_CERT_PATH`, `AFIP_PRIVATE_KEY`, `AFIP_CERT`, `AFIP_WSAA_URL`, `AFIP_WSFE_URL`) — quedan las `AFRELAY_*` |
| `backend/pyproject.toml` | REFACTOR LOCAL: retiro de `zeep>=4.3` y `cryptography>=43` |
| `backend/uv.lock` | REGENERAR: `uv lock` (no a mano) |

## Reglas (testeables)
1. Todo lo que se borra deja **cero** referencias: los 3 greps del gate G4 →
   vacíos.
2. `uv sync --frozen` OK tras regenerar el lock (o `uv lock && uv sync` según
   el flujo del repo — verificar cómo se mantiene el lock en main).
3. La suite completa verde: nada importaba lo borrado (si algo importaba →
   encontrarlo, no ocultarlo).
4. `data/invoicing/afrelay_client.py`, `dependencies.py`, el resto del módulo
   y `pdfgenerator/` quedan intactos (diff sin cambios en esos archivos).
5. `grep -rn "AFIP_" backend/.env.example` → vacío.

## Prohibiciones (safe mode)
1. No tocar nada fuera de la lista (ni `odd/`, ni `infra/`, ni `docker-compose.yml`).
2. No agregar dependencias ni "mientras tanto" sustitutos: lo que se borra se
   borra.
3. No modificar los tests restantes (si uno rompe por el borrado, el bug es un
   import residual: se arregla la importación, no el test).
4. No commitear ni pushar.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay
cd backend
python -m pytest -q
grep -rnE "zeep|WsaaClient|WsfeClient|ssl_session|create_afip_ssl_context" src tests
grep -n "zeep\|cryptography" pyproject.toml
grep -rn "afip_env\|afip_private_key\|afip_cert_path\|afip_wsaa_url\|afip_wsfe_url" src tests
grep -rn "AFIP_" .env.example
uv sync --frozen
```
→ suite verde; los 4 greps → vacío; `uv sync --frozen` OK.

## Output esperado
1. Archivos borrados/modificados.
2. Resultado literal de cada línea del gate (incluido el count final de
   tests vs el de post-T4, y cuántos tests dejaron de existir con los 2
   archivos borrados).
3. Si apareció algún import residual: dónde y cómo se resolvió.
4. Dudas/bloqueantes.
