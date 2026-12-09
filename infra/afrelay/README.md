# AFRelay — servicio ARCA/AFIP de Toscana

AFRelay (https://github.com/NehuenLian/AFRelay, MIT) es una API FastAPI que
centraliza el acceso a WSFEv1 y WSAA (ARCA). Toscana lo corre como servicio
aparte vía `docker-compose.yml` (raíz del repo), fijado en el commit
`f9869d8f7c5f61534f29ae8c63ddfc8a635eefd3` y con un patch local
(`0001-env-flag.patch`) que reemplaza los flags homo/prod hardcodeados por la
env `AFRELAY_ENV`. El backend lo consume por HTTP (`127.0.0.1:8110`) con
`Authorization: Bearer <AFRELAY_JWT_SECRET>`.

## Variables de entorno (compose)

| Env | Default | Efecto |
|---|---|---|
| `AFRELAY_ENV` | `homo` | `homo` → `wswhomo.afip.gov.ar` / `wsaahomo.afip.gov.ar`; `prod` → `servicios1.afip.gov.ar` / `wsaa.afip.gov.ar`. Definir `prod` explícitamente para pasar a producción. |
| `AFRELAY_JWT_SECRET` | — (obligatorio) | Secreto compartido backend↔AFRelay. Compose lo fuerza con `${AFRELAY_JWT_SECRET:?…}`: el `docker compose up` falla si falta. Dentro del container se setea como `JWT_SECRET_KEY` (la que lee AFRelay); el backend lo manda como Bearer token. El default upstream `default-secret-change-me` no puede llegar a producción. |
| `DOCS_USERNAME` / `DOCS_PASSWORD` | `admin` / — (obligatoria) | Basic auth de `GET /docs` y `/openapi.json`. `DOCS_PASSWORD` es obligatoria (`:?`). |

## Certificados ARCA

Colocar en `infra/afrelay/certs/` (volumen montado en `/app/src/shared/app_certs`,
read-only; el contenido está gitignorado):

- `returned_certificate.pem` — certificado emitido por ARCA para el CUIT.
- `PrivateKey.key` — clave privada correspondiente.

El container corre como `appuser` (uid 1000): `certs/` se monta read-only, pero
`xml/` debe ser writable por ese uid — si el propietario en el host no es 1000,
ajustar con `chown -R 1000:1000 infra/afrelay/xml`.

El certificado debe corresponder al CUIT que factura (AFRelay maneja un solo
CUIT; el CUIT viaja por request en cada llamada WSFE, pero el TRA se firma con
este certificado). Sin certificados el servicio arranca y `/health/liveness`
responde 200, pero la generación del Ticket de Acceso y las llamadas WSFE
fallan (el backend degrada a 503 `afip_unavailable`).

## Ticket de Acceso (TA)

`infra/afrelay/xml/` (volumen en `/app/src/shared/app_xml_files`, writable)
persiste `loginTicketRequest.xml` y `loginTicketResponse.xml`: el TA sobrevive
reinicios del container. Internamente, un scheduler (APScheduler, cada 11 h)
verifica la expiración contra NTP (`time.afip.gov.ar`) y regenera el TA antes
de que venza (~12 h de validez). No commitear el contenido de `xml/`.

## Healthchecks

- `GET /health/liveness` — el proceso vive. Es el HEALTHCHECK del container;
  `docker compose ps` muestra `healthy` cuando responde 200. No depende de
  certificados.
- `GET /wsfev1/health/readiness` — chequeo real: NTP + `FEDummy` contra WSFE.
  Depende de certificados cargados y de un TA vigente; sin ellos puede fallar
  aun con el container healthy.

## Build

`docker compose build afrelay` clona AFRelay en el build (build-arg
`AFRELAY_REF`, default el commit fijado), verifica y aplica
`0001-env-flag.patch` con `git apply --check` (el build falla si el patch no
aplica limpio), e instala los pins de `requirements.txt` upstream. La imagen
se taguea `toscana/afrelay:f9869d8`.