# Arquitectura

Una sola pastelería, un solo sistema: no es SaaS ni multi-tenant ([`PRODUCT.md`](../../PRODUCT.md)).
Monolito FastAPI con DDD y puertos, una SPA y tres servicios auxiliares que aíslan dependencias pesadas.

## Servicios

```mermaid
graph LR
  B[Navegador] --> F[frontend: SPA estática]
  B --> A[backend: FastAPI]
  A --> P[(PostgreSQL 16)]
  A --> G[pdfgenerator]
  A --> S[arca-service] --> AR[ARCA WSFEv1]
  A --> D[arca-processor]
  A --> M[Mercado Pago]
  M -- webhook --> A
  A --> R[Resend]
  A --> I[Imágenes: disco o S3]
```

| Carpeta | Stack | Responsabilidad |
|---|---|---|
| `frontend/` | Vite, React 19, TanStack Router, Chakra UI v3 | Panel de administración y portal |
| `backend/` | FastAPI, SQLAlchemy async, Pydantic | Reglas de negocio, datos y permisos |
| `pdfgenerator/` | FastAPI | Render de PDF. No conoce la base |
| `arca-service/` | Node, SDK `facturas` | Transporte a ARCA para emitir comprobantes |
| `arca-processor/` | Bun, Hono, SQLite | OCR y conciliación de documentos ARCA; compose propio |

El navegador habla solo con el backend. Los servicios auxiliares escuchan en loopback y sus tokens viven en el backend.

## Capas del backend

```
api/v1/<feature>/   router, schemas, dependencies: HTTP, permisos, traducir errores
      ↓
domain/             reglas: dataclasses frozen, funciones puras, use_cases/, puertos
      ↑
data/               repositorios SQL y adaptadores externos: implementan los puertos
```

| Capa | Puede importar | Nunca |
|---|---|---|
| `domain/` | Solo `domain` | `api`, `data`, FastAPI, SQLAlchemy, Pydantic |
| `data/` | `domain`, `core` | Decidir reglas de negocio |
| `api/` | `domain`, `data`, `core` | Consultas SQL, cálculo de precios, transiciones de estado |

Ruff controla la regla de `domain` con `TID251` ([ADR 0004](../adr/0004-ruff-as-only-linter-and-formatter.md)).
Hay deuda conocida: tres archivos de `domain/auth/` leen `core.config`. No es un patrón para copiar.

### Dónde va cada decisión

- **Una regla o un cálculo**: función pura en `domain/<concepto>.py`.
- **Un estado y sus transiciones**: máquina de estados sobre `domain/state_machine.py`, como `order_states.py` y `payment_states.py`.
- **Varias escrituras coordinadas**: un use case en `domain/use_cases/`, que decide y pide al puerto que guarde.
- **Un servicio externo**: puerto en `domain/` (`checkout_provider.py`, `email.py`, `image_storage.py`) y adaptador en `data/`.
- **SQL**: solo primitivas de persistencia. Una guarda del tipo `UPDATE … WHERE estado = <esperado>` protege de una
  carrera; la decisión de cambiar de estado ya la tomó el dominio.

## Recorrido de un request

1. Middlewares: CORS, límite de tamaño y captura de errores no controlados (`backend/src/main.py`).
2. La dependencia de permisos valida la cookie, carga el usuario y fija el contexto de RLS en la sesión.
3. El schema Pydantic valida la entrada con `extra="forbid"`.
4. El router llama al dominio, que usa repositorios de la misma sesión.
5. Un error de dominio se traduce a `HTTPException` con `detail` en español.
6. `get_db` hace rollback ante cualquier excepción y limpia el contexto de RLS.

En el frontend: ruta → componente o hook → `service.ts` → `lib/api.ts`, que renueva la sesión una vez ante un 401.

## Invariantes

Romper uno de estos es un error crítico, aunque los tests pasen:

1. Un `negocio` nunca recibe precios de consumidor final, ni un `customer` los de revendedor.
2. Los precios se derivan en cada lectura; no se guardan en productos. Pedidos y presupuestos guardan su propio snapshot.
3. El dinero nunca es `float`: centavos enteros en la API, `Decimal` con `ROUND_HALF_UP` en el dominio.
4. El servidor calcula totales, costos y snapshots; el cliente nunca los manda.
5. El stock se descuenta al confirmar el pedido, con los insumos bloqueados, y nunca queda negativo.
6. Un pago aprobado no se revierte por un evento posterior del proveedor.
7. Ningún secreto llega al navegador.

## Procesos en segundo plano

No hay cola ni Redis. El único proceso periódico es el vencimiento de pagos pendientes
(`backend/src/data/payment_expiry_sweep.py`), apagado salvo que se active por configuración. Los límites de uso y el
bloqueo de login viven en la memoria del proceso: con más de una instancia de la API no se comparten.

El envío del email de recuperación de contraseña también corre en segundo plano: el endpoint responde 202 y
`backend/src/data/password_recovery_delivery.py` (FastAPI `BackgroundTasks`, sesión propia) ejecuta el use case
después de responder, para que el tiempo no distinga cuentas conocidas de desconocidas.
