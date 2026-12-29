"""T2 — ArcaServiceClient: cliente httpx del contrato HTTP de arca-service.

Sustituye a ``AfRelayClient``: arca-service (Node 22 sobre el SDK ``facturas``)
maneja el Token de Acceso y WSFEv1 (internos), así que el backend solo manda
``POST /arca/{last-authorized,request-cae,consult}`` con
``Authorization: Bearer <token>`` y lee respuestas planas
(``{last_authorized}`` / ``{resultado, cae, cae_vto, observaciones}``).

Ninguna excepción expone el token, paths ni detalles internos del servicio
(RNF-P13-05). Retry solo en errores de red (``ConnectError``/``ReadTimeout``);
``/arca/request-cae`` no es idempotente y solo reintenta ante ``ConnectError``
(el pedido no llegó). Errores HTTP son finales; los de contrato (400/404/409)
son fallas de configuración, no rechazos fiscales.
"""

from __future__ import annotations

import asyncio
import datetime
from typing import Any

import httpx

from domain.invoicing import (
    AfipCaeResult,
    AfipClient,
    AfipConsultResult,
    AfipCredentialMissingError,
    AfipUnavailableError,
    AfipWsfeError,
    InvoiceValidationError,
    normalize_cae,
    parse_arca_fecha,
)

# Límite por pedido HTTP del SDK ``facturas`` (default ``timeout: 30_000``).
ARCA_SDK_CALL_TIMEOUT_SECONDS = 30.0
# Peor caso de una llamada al servicio: login WSAA + operación WSFE, cada una
# con el límite del SDK. El backend espera más para no cortar una emisión que
# ARCA todavía puede autorizar.
ARCA_SDK_CALLS_PER_REQUEST = 2
ARCA_SERVICE_TIMEOUT_MARGIN_SECONDS = 15.0
ARCA_SERVICE_TIMEOUT_SECONDS = (
    ARCA_SDK_CALLS_PER_REQUEST * ARCA_SDK_CALL_TIMEOUT_SECONDS
    + ARCA_SERVICE_TIMEOUT_MARGIN_SECONDS
)

# Errores del contrato entre backend y arca-service (input mal formado, ruta
# inexistente, CUIT emisor distinto del configurado): degradan a 503.
_CONTRACT_ERROR_STATUSES = frozenset({400, 404, 409})


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return [str(value)]


def _error_code(payload: Any) -> str:
    """``error`` del contrato de arca-service (saneado: solo el código)."""
    if isinstance(payload, dict):
        code = payload.get("error")
        if isinstance(code, str) and code:
            return code
    return "service_error"


class _UnavailableAfipClient:
    """Degradación sin crash (RNF-P13-05): arca-service sin configurar."""

    async def last_authorized(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int
    ) -> int:
        raise AfipUnavailableError("arca-service unavailable")

    async def request_cae(self, *, cuit: str, request: dict) -> AfipCaeResult:
        raise AfipUnavailableError("arca-service unavailable")

    async def consult(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int, numero: int
    ) -> AfipConsultResult:
        raise AfipUnavailableError("arca-service unavailable")


def build_afip_client(settings) -> AfipClient:
    """Cliente de facturación según la configuración de arca-service."""
    url = getattr(settings, "ARCA_SERVICE_URL", None)
    token = getattr(settings, "ARCA_SERVICE_TOKEN", None)
    if url and token:
        return ArcaServiceClient(url, token)
    return _UnavailableAfipClient()


class ArcaServiceClient:
    """Cliente async del contrato de arca-service (httpx.AsyncClient por instancia)."""

    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = ARCA_SERVICE_TIMEOUT_SECONDS,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            transport=transport,
            headers={"Authorization": f"Bearer {token}"},
        )

    async def _post(self, path: str, body: dict, *, idempotent: bool = True) -> dict:
        url = f"{self._base_url}{path}"
        attempts = self._max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                response = await self._client.post(url, json=body)
            except (httpx.ConnectError, httpx.ReadTimeout) as exc:
                # A ReadTimeout means the request reached the service: a
                # non-idempotent call may already be authorized, so it is not
                # resent and the use case reconciles via consult instead.
                retryable = idempotent or isinstance(exc, httpx.ConnectError)
                if not retryable or attempt >= attempts:
                    raise AfipUnavailableError("arca-service unavailable") from None
                if self._retry_backoff > 0:
                    await asyncio.sleep(self._retry_backoff)
                continue
            except httpx.HTTPError:
                raise AfipUnavailableError("arca-service unavailable") from None

            if response.status_code == 401:
                raise AfipCredentialMissingError("arca-service credential missing")
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if not isinstance(payload, dict):
                raise AfipUnavailableError("arca-service unavailable")
            code = _error_code(payload)
            if response.status_code == 503 and code == "afip_credential_missing":
                raise AfipCredentialMissingError("arca-service credential missing")
            if response.status_code == 503 and code == "service_disabled":
                raise AfipUnavailableError("arca-service unavailable")
            if response.status_code == 503 and code == "afip_indeterminate":
                # Indeterminate ARCA outcome: the voucher may have been
                # authorized. Surface as unavailable so the use case
                # reconciles via consult instead of reporting a rejection.
                raise AfipUnavailableError("arca-service unavailable")
            if response.status_code in (502, *_CONTRACT_ERROR_STATUSES) or (
                response.status_code >= 400
                and code in {"afip_unavailable", "internal_error"}
            ):
                raise AfipUnavailableError("arca-service unavailable")
            if response.status_code >= 400:
                raise AfipWsfeError("afip_wsfe_error", [code])
            return payload
        raise AfipUnavailableError("arca-service unavailable")

    @staticmethod
    def _parse_cae(cae_raw: Any) -> str:
        if cae_raw in (None, ""):
            return ""
        try:
            return normalize_cae(cae_raw)
        except InvoiceValidationError:
            raise AfipWsfeError("afip_wsfe_error", ["CAE ilegible"]) from None

    @staticmethod
    def _parse_cae_vto(vto_raw: Any) -> datetime.date | None:
        if vto_raw in (None, ""):
            return None
        try:
            return parse_arca_fecha(vto_raw)
        except InvoiceValidationError:
            raise AfipWsfeError(
                "afip_wsfe_error", ["vencimiento de CAE ilegible"]
            ) from None

    async def last_authorized(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int
    ) -> int:
        """Último comprobante autorizado para ``(punto_venta, tipo_cbte)``."""
        body = {"cuit": cuit, "punto_venta": punto_venta, "tipo_cbte": tipo_cbte}
        payload = await self._post("/arca/last-authorized", body)
        value = payload.get("last_authorized")
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            raise AfipWsfeError(
                "afip_wsfe_error", ["respuesta de numeración ilegible"]
            ) from None

    async def request_cae(self, *, cuit: str, request: dict) -> AfipCaeResult:
        """``FeCAESolicitar`` de un comprobante (el dict es passthrough)."""
        body = {"cuit": cuit, "fe_cae_req": request}
        payload = await self._post("/arca/request-cae", body, idempotent=False)
        resultado = str(payload.get("resultado") or "").strip().upper()
        observaciones = tuple(_as_str_list(payload.get("observaciones")))
        cae = self._parse_cae(payload.get("cae"))
        cae_vto = self._parse_cae_vto(payload.get("cae_vto"))
        if resultado == "A" and not cae:
            raise AfipWsfeError("afip_wsfe_error", ["comprobante sin CAE"])
        return AfipCaeResult(
            resultado=resultado or "R",
            cae=cae,
            cae_vto=cae_vto,
            observaciones=observaciones,
        )

    async def consult(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int, numero: int
    ) -> AfipConsultResult:
        """``FECompConsultar``: reconciliación de un comprobante ya enviado.

        El servicio responde ``resultado: "N"`` cuando el comprobante no existe
        (no es un error de transporte).
        """
        body = {
            "cuit": cuit,
            "punto_venta": punto_venta,
            "tipo_cbte": tipo_cbte,
            "numero": numero,
        }
        payload = await self._post("/arca/consult", body)
        estado = str(payload.get("resultado") or "").strip().upper()
        observaciones = _as_str_list(payload.get("observaciones"))
        cae: str | None = None
        cae_raw = payload.get("cae")
        if cae_raw not in (None, ""):
            try:
                cae = normalize_cae(cae_raw)
            except InvoiceValidationError:
                cae = None
        if estado == "A" and cae is None:
            raise AfipWsfeError("afip_wsfe_error", ["consulta aprobada sin CAE"])
        cae_vto = self._parse_cae_vto(payload.get("cae_vto"))
        return AfipConsultResult(
            estado=estado or "E",
            cae=cae,
            cae_vto=cae_vto,
            observaciones=observaciones,
        )
