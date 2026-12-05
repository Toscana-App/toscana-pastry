# Brief A6 — smoke en homologación ARCA (T5)

Tarea: T5 de `odd/tasks/afrelay-migration.md`. Validación real del flujo
contra AFRelay (homo) + ARCA homologación. **Pendiente de credenciales
externas** (certificado ARCA en manos del user) — el subagente prepara todo
lo ejecutable y documenta qué falta.

## Source de verdad
- `odd/tasks/afrelay-migration.md` → Investigación §3 (TA, volúmenes,
  `AFRELAY_ENV`), §7 riesgo 2 (las Factura C mandan `Iva=[]`/`Tributos=[]` —
  **es el caso que se prueba**).
- `infra/afrelay/README.md` (lo escribió A3: carga de certs, envs, healthchecks).
- `PREGUNTAS.md`: T8 de P13 quedó reabierto como esta tarea (mismo criterio:
  resultado declarado en el PR).
- RG 5616/2024: el smoke es también la verificación final de que
  `CondicionIVAReceptorId=5` pasa en homo (si ARCA ya aplica la regla en
  homologación; si no, queda documentado el estado).

## Árbol de trabajo
- Worktree `/root/projects/toscana-pastry-afrelay`, rama
  `feature/afrelay-migration`.
- Precondición: T2 (compose/AFRelay buildeado y healthy), T4 (wiring vivo),
  y **certificado ARCA de homologación cargado en `infra/afrelay/certs/`**
  (`returned_certificate.pem` + `PrivateKey.key`).
- **No commitear ni pushar** — el orquestador lo hace. **Cero credenciales en
  el repo** (los certs viven solo en el volumen, gitignored).

## TDD: RED primero
El "rojo" es el check de precondiciones: `infra/afrelay/certs/` sin certs
válidos → el smoke se declara **pendiente** (no se fuerza nada, no se
fabrica resultado). Con certs: ejecutar el flujo y capturar la evidencia.

## Alcance (archivos)
| Archivo | Cambio |
|---|---|
| `odd/tasks/afrelay-migration.md` | APPEND: entry en `## Log` con el resultado del smoke (CAE obtenido + fecha + datos mínimos: CUIT de prueba, ptoVta, número, estado de la regla RG 5616 en homo) o "pendiente de credenciales" |
| `PREGUNTAS.md` | Solo si surge una duda nueva que no esté cargada (formato existente) |

## Escenarios (en orden)
1. **Precondición**: `docker compose ps` → afrelay healthy; `curl
   http://127.0.0.1:8110/health/liveness` → 200; con secret:
   `curl -H "Authorization: Bearer $AFRELAY_JWT_SECRET"
   http://127.0.0.1:8110/wsfev1/health/readiness` → 200 (NTP + FEDummy).
2. **TA inicial**: verificar que el scheduler generó el TA en el arranque
   (logs del container + `loginTicketResponse.xml` presente en
   `infra/afrelay/xml/`).
3. **`FECompUltimoAutorizado`** (ptoVta=1, cbteTipo=11, CUIT de prueba) →
   `CbteNro` válido.
4. **`FeCAESolicitar`** Factura C real: `doc_tipo=99`, `doc_nro=0`,
   `receptor_condicion_iva=5`, 1 línea (importe de prueba mínimo, `MonId=PES`,
   `FchServDesde/Hasta` = hoy) → expectativa: `Resultado="A"` + CAE de 14
   dígitos (o `R`/`C` + obs de homo — documentar). Si ARCA ya aplica la RG en
   homo: el `5` debe ser aceptado (si se rechaza → error 10242/10243:
   documentar y reportar como bloqueante).
5. **Vía backend (opcional, si 1–4 pasan)**: `POST /invoices` real contra el
   backend local (sqlite) apuntando al AFRelay del container → 201 + CAE
   persistido + PDF generable. (Solo si el backend puede arrancar en el
   entorno; si no, declarar.)
6. **Reconciliación (si es inducible sin riesgo)**: no es obligatorio
   forzar un timeout; documentar el estado (el caso quedó cubierto por tests
   en A5).

## Reglas (testeables)
1. **Cero credenciales en el repo**: grep `infra/` + todo el diff → sin
   certificados/keys (los `.gitkeep` sí).
2. El resultado va **solo** al `## Log` del task file (evidencia breve:
   endpoint + respuesta + CAE si lo hay; sin dumps de XML con datos personales
   — el CUIT de prueba puede citarse).
3. Sin cambios de código en este task. Si algo de código se rompe en el smoke
   → no parchear acá: reportar como bloqueante (se abre task de bugfix).
4. No tocar `infra/` (los certs se cargan manualmente por el user/o
   orquestador; el subagente solo verifica su presencia).

## Prohibiciones (safe mode)
1. No emitir comprobantes en **prod** (`AFRELAY_ENV` debe ser `homo` —
   verificar antes de cada curl).
2. No commitear ni pushar.
3. No guardar secrets en archivos del repo.
4. No forzar timeouts ni caídas del servicio.

## Gate final (exacto)
```
cd /root/projects/toscana-pastry-afrelay
git status --short
```
→ solo `odd/tasks/afrelay-migration.md` (entry de Log) y, si aplica,
`PREGUNTAS.md`.

## Output esperado
1. Estado: **CAE obtenido** (con evidencia) / **pendiente de credenciales** /
   **bloqueante** (con el detalle).
2. Resultado de cada escenario (1–5) con la respuesta literal clave.
3. Estado de la RG 5616/2024 en homo (¿rechaza sin `CondicionIVAReceptorId`?
   ¿acepta el 5?).
4. Dudas/bloqueantes.
