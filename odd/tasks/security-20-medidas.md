# Seguridad: las 20 medidas de Gaspar cruzadas con el backlog

Objetivo: dejar trazado, medida por medida, qué ya está hecho, qué cubre un PR abierto del backlog US-SEC-01..11 y qué falta, con una US nueva (US-SEC-12..21) para cada hueco.
Fuente del pedido: mensaje de Gaspar del 2026-12-13 (lista de 20 medidas). Delivery: docs only, sin merge por el agente.
Base: rama `docs/security-backlog` (PR #112, sin mergear). `main` en `c6f2c36`.

## Cómo se verificó

- Código leído en `main` (`c6f2c36`), sin CodeGraph (no está en la nube) y sin `grep` (AGENTS.md): archivos conocidos abiertos por ruta.
- PRs abiertos revisados por su lista de archivos y su descripción en GitHub: #110, #111, #113-#123 (seguridad) y #126-#132 (sabores, por choques de archivos).
- `docs/specs/security.md` ya trae 20 ítems con otra numeración. Su checklist final marca 20/20 conformes, pero varios controles no existen en el código (ver columna Evidencia). Cada US nueva corrige su sección.

## Tabla de las 20 medidas

| # | Medida | Ítem de `security.md` | Estado | Dónde | Evidencia |
|---|--------|-----------------------|--------|-------|-----------|
| 1 | Frená bots con captcha | §12 | US nueva | US-SEC-19 | No hay captcha en el código. #117 suma honeypot y 5/h en `POST /leads` (P4). |
| 2 | Limitá intentos de login | §11 | En curso | US-SEC-04, PR #117 (+ #111) | Hoy `auth_limiter` 30/120 s comparte balde con `/auth/me`; #117 pone 10/h en `/auth/google/signin` y 60/h en el nonce. |
| 3 | Cerrá CORS sin asterisco | (no está en los 20) | US nueva | US-SEC-12 | `main.py`: `allow_methods=["*"]`, `allow_headers=["*"]` con `allow_credentials=True`; `CORS_ORIGINS` sale del entorno sin validar `*`. Ningún PR lo toca. |
| 4 | Backups automáticos | (no está en los 20) | US nueva, bloqueada por D1 | US-SEC-21 | El repo no tiene backup de Postgres ni de archivos; no hay compose de producción. |
| 5 | Validá lo que escriben | §14 | En curso + US nueva | US-SEC-06 (#119), US-SEC-04 (#117), US-SEC-14 | #119 cubre la orden de portal y los bodies grandes; #117 el contacto. Quedan schemas sin `extra="forbid"` ni largos máximos (`CartItemCreate`, `CouponApply`, `BusinessApplicationCreate`, `ProfileUpdate`, entre otros). |
| 6 | Sacá secretos de Git | §2 | En curso | US-SEC-11, PR #113 | Gitleaks sobre todo el historial en `security.yml`; 8 falsos positivos en `.gitleaksignore`. Pre-commit sigue en P14. |
| 7 | Tope de gasto en IA | (no está en los 20) | No aplica | P25 | Ni `backend/pyproject.toml`, ni `pdfgenerator/pyproject.toml`, ni `frontend/package.json` usan una API de IA. |
| 8 | Que nadie se ponga admin | §8 | En curso | US-SEC-01, PR #116 | El camino real a admin era `POST /auth/login` sin credencial; #116 lo borra y trae la revisión de admins al desplegar. El rol no viene del cliente: `User.role` default `customer`, `ProfileUpdate` con `extra="forbid"` sin `role`, solo el admin aprueba negocios. La parte de pantallas va en US-SEC-15. |
| 9 | Encriptá datos sensibles | §5 | US nueva | US-SEC-20 | §5 pide Fernet en email/teléfono; no hay módulo de cifrado. En claro: `users.phone`, `business_applications.dni`, leads, direcciones. |
| 10 | Activá Row-Level Security | §4 | En curso, bloqueada por D1 | US-SEC-02, PR #118 | Policies en `0018` y `0026`, dormidas mientras la app use un superuser. #118 corta el arranque en prod si el rol saltea RLS; el cambio de `DATABASE_URL` depende de D1. P24 sobre ampliar tablas. |
| 11 | Revisá las librerías | §20 | En curso | US-SEC-11, PR #113 | `pip-audit` (backend y pdfgenerator), `npm audit`, Dependabot y schedule semanal. |
| 12 | Login en cada ruta | §6 | En curso + US nueva | US-SEC-01 (#116), US-SEC-15 | API: #116 agrega `test_public_routes_allowlist.py` (toda ruta fuera de la allow-list da 401). Web: `proxy.ts` protege una lista; `/pedidos`, `/presupuestos`, `/productos` y `/tienda` quedan afuera. |
| 13 | Protegé las cookies | §9 | Hecha + US nueva | US-SEC-16 | `cookies.py`: `HttpOnly`, `Secure`, `SameSite=Strict`. Falta: la cookie de acceso vive 7 días (el JWT 15 min) y el logout no corta el access token. |
| 14 | Headers de seguridad | §18 | En curso + US nueva | US-SEC-11 (#113), US-SEC-18 | #113 trae los 5 headers básicos en `next.config.ts` sin CSP (P17). Falta CSP, headers en la API y el chequeo de CI. |
| 15 | Cada uno ve solo lo suyo | §7, §17 | Hecha | (RLS activa: US-SEC-02) | `require_admin` + matrices `test_admin_rbac_matrix.py`, `test_audience_rbac_matrix.py`, `test_invoicing_rbac_matrix.py`; 404 por pertenencia en portal; `test_rls_policies.py`. |
| 16 | Errores sin info interna | (§6 401 genérica) | US nueva | US-SEC-13 | `auth/google.py` devuelve `Invalid Google token: {exc}`; `get_current_user` da 401 con textos distintos; no hay handler para errores no controlados. |
| 17 | Ocultá tus API keys | §1 | Hecha + US nueva | US-SEC-17 | El front solo lee `NEXT_PUBLIC_API_URL`; los secretos viven en el entorno del backend. Falta el escaneo del build (`secret-scan-build`), que §1 da por hecho. |
| 18 | Key pública para la DB (texto cortado) | §3 | En curso, bloqueada por D1 | US-SEC-02 (#118), US-SEC-03 (#122) | Interpretación en P18. #118: rol `toscana_app` restringido; #122: Postgres solo en loopback y check de CI. El front nunca habla con la base. |
| 19 | Hasheá contraseñas | §10 | No aplica | P26 | No hay contraseñas (solo Google). Refresh tokens guardan solo el `jti`. Regla de futuro (argon2id) ya escrita en §10. |
| 20 | Sacá admin y debug | §12 | En curso + US nueva | US-SEC-02 (#118), US-SEC-13 | #118 apaga `/docs`, `/redoc`, `/openapi.json` y el `echo` SQL en prod. Queda `test_product_editor_fix.js` en la raíz y el handler genérico de errores. |

Resumen: 1 hecha, 6 en curso en PRs abiertos sin trabajo nuevo, 2 no aplican, 11 con trabajo nuevo repartido en 10 US.

## US nuevas

| US | Título | Capas | Riesgo | Esfuerzo | Estado |
|----|--------|-------|--------|----------|--------|
| US-SEC-12 | CORS cerrado | backend + docs | Alto | S | Lista (después de #118) |
| US-SEC-13 | Errores sin info interna y sin restos de debug | backend + pdfgenerator + docs | Medio | S | Lista (después de #118/#119/#120) |
| US-SEC-14 | Validación de entrada en todos los schemas | backend + docs | Medio | M | Lista (después de #117, #119 y sabores) |
| US-SEC-15 | Rutas del front protegidas por defecto | frontend | Medio | S | Lista, P22 |
| US-SEC-16 | Cookies de sesión de vida corta y logout que corta el acceso | backend + frontend | Medio | S | Lista, P23 |
| US-SEC-17 | Escaneo de secretos en el build del front | CI + docs | Medio | S | Lista (después de #113), P27 |
| US-SEC-18 | CSP en la web y headers en la API | frontend + backend + CI | Medio | M | Lista (después de #113 y US-SEC-15), P28 |
| US-SEC-19 | Captcha en formularios públicos | frontend + backend + docs | Medio | M | Bloqueada por P19 |
| US-SEC-20 | Cifrado de datos sensibles por campo | DB + backend + docs | Alto | L | Bloqueada por P21 |
| US-SEC-21 | Backups automáticos y prueba de restore | infra + docs | Alto | M | Bloqueada por D1 y P20 |

## Orden sugerido

1. Cerrar D1 (cómo corre producción): desbloquea US-SEC-21, US-SEC-03, la activación de RLS y parte de US-SEC-20.
2. Listas ahora, una por PR: US-SEC-12 → US-SEC-13 → US-SEC-15 → US-SEC-16 → US-SEC-17.
3. Después de mergear los PRs que tocan los mismos archivos: US-SEC-14 (schemas) y US-SEC-18 (CSP, comparte `proxy.ts` con US-SEC-15).
4. Con las decisiones de Gaspar: US-SEC-19 (P19), US-SEC-20 (P21), US-SEC-21 (D1, P20).

Por riesgo, US-SEC-21 (backups) y US-SEC-20 (cifrado) son las más importantes; van al final solo porque dependen de decisiones.

## Preguntas abiertas (siguen la numeración P1..P17 del backlog anterior)

- P18: la medida 18 llegó cortada ("Key pública pardue gu... la DB"). Interpretación: "Key pública para la DB", ítem §3 de `security.md` (credenciales de la base fuera del front, rol de mínimo privilegio, sin puerto expuesto). Si es eso, ya lo cubren US-SEC-02 y US-SEC-03. ¿Es eso?
- P19 (US-SEC-19): ¿qué proveedor de captcha (hCaptcha como dice §12, u otro), en qué formularios (contacto; ¿solicitud de negocio?), qué pasa si el proveedor no responde (rechazar o dejar pasar) y quién crea la cuenta y las claves? En P4 se eligió honeypot + límite y el captcha quedó fuera; esto lo suma encima.
- P20 (US-SEC-21): frecuencia, retención y destino externo de los backups. Propuesta: diario, 7 diarios + 4 semanales, copia cifrada fuera del servidor, restore de prueba mensual.
- P21 (US-SEC-20): ¿qué campos se cifran (propuesta: teléfono y email de usuarios, leads y direcciones; DNI de solicitudes de negocio) y aceptás que la búsqueda por email o teléfono pase a ser solo por coincidencia exacta?
- P22 (US-SEC-15): ¿`/pedidos`, `/presupuestos` y `/productos` son pantallas solo de admin? Hoy piden sesión pero no rol. ¿`/tienda/[id]` es pública o pide sesión?
- P23 (US-SEC-16): ¿el logout tiene que cortar el acceso al instante (lista de revocados, como dice §9) o alcanza con que el access token venza solo en 15 minutos?
- P24 (RLS): ¿extendemos RLS (policy solo admin) a tablas con datos personales que hoy no la tienen (clientes, leads, facturas, presupuestos)?
- P25 (medida 7): no hay API de IA en el repo. ¿Hay alguna planeada? Si no, queda como no aplica. El tope diario de WhatsApp ya está en US-SEC-09 (#123).
- P26 (medida 19): no hay contraseñas. El token del QR de entrega (`order_delivery_links.token`) se guarda en claro. ¿Lo pasamos a hash?
- P27 (US-SEC-17): §1 dice "cero `NEXT_PUBLIC_*`", pero el front usa `NEXT_PUBLIC_API_URL` (pública por diseño). ¿Actualizamos §1 con esa excepción?
- P28 (US-SEC-18): ¿la CSP entra primero en modo report-only y después se activa, o directo en modo bloqueo?

## Log

- L1 (2026-12-13): cruce de las 20 medidas con US-SEC-01..11 y el código, y US-SEC-12..21 creadas por el Scrum Master.
