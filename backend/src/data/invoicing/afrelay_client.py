"""T3 — AFRelayClient: cliente httpx del contrato WSFEv1 de AFRelay.

Sustituye al cliente SOAP propio: el Token de Acceso lo maneja AFRelay
(interno), así que el backend solo manda ``{"Auth": {"Cuit": …}, …}`` con
``Authorization: Bearer <secret>`` y navega el FullResponse con claves alias.

Ninguna excepción expone el secret, paths ni el ``details`` del error model
de AFRelay (RNF-P13-05). Retry solo en errores de red
(``ConnectError``/``ReadTimeout``); 401 y errores de servicio son finales.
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

AFRELAY_TIMEOUT_SECONDS = 30.0


class _RelayErrorModel(Exception):
    """Error model de AFRelay ({\"status\": \"error\", …}); carrier interno."""

    def __init__(self, details: str) -> None:
        self.details = details
        super().__init__("afrelay error model")


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _messages(container: Any, item_name: str) -> list[str]:
    """``"<Code>: <Msg>"`` de ``Errors.Err`` / ``Observaciones.Obs``."""
    messages: list[str] = []
    for item in _as_list(_get(container, item_name)):
        code = _get(item, "Code")
        msg = _get(item, "Msg")
        if code is None and msg is None:
            continue
        messages.append(f"{code}: {msg}")
    return messages


def _arca_messages(detalle: Any) -> list[str]:
    """Observaciones de un detalle: ``Obs``/``Observaciones`` con lista o dict."""
    container = _get(detalle, "Obs")
    if container is None:
        container = _get(detalle, "Observaciones")
    if container is None:
        return []
    items = _get(container, "Observaciones")
    if items is None:
        items = _get(container, "obs")
    if items is None:
        items = _get(container, "Obs")
    if items is None and isinstance(container, (list, tuple)):
        items = container
    messages: list[str] = []
    for item in _as_list(items):
        code = _get(item, "Code")
        msg = _get(item, "Msg")
        if code is None and msg is None:
            continue
        messages.append(f"{code}: {msg}")
    return messages


class _UnavailableAfipClient:
    """Degradación sin crash (RNF-P13-05): AFRelay sin configurar."""

    async def last_authorized(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int
    ) -> int:
        raise AfipUnavailableError("afrelay unavailable")

    async def request_cae(self, *, cuit: str, request: dict) -> AfipCaeResult:
        raise AfipUnavailableError("afrelay unavailable")

    async def consult(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int, numero: int
    ) -> AfipConsultResult:
        raise AfipUnavailableError("afrelay unavailable")


def build_afip_client(settings) -> AfipClient:
    """Cliente de facturación según la configuración de AFRelay."""
    url = getattr(settings, "AFRELAY_URL", None)
    secret = getattr(settings, "AFRELAY_JWT_SECRET", None)
    if url and secret:
        return AfRelayClient(url, secret)
    return _UnavailableAfipClient()


class AfRelayClient:
    """Cliente async del contrato AFRelay (httpx.AsyncClient por instancia)."""

    def __init__(
        self,
        base_url: str,
        secret: str,
        timeout: float = AFRELAY_TIMEOUT_SECONDS,
        max_retries: int = 2,
        retry_backoff: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._secret = secret
        self._max_retries = max_retries
        self._retry_backoff = retry_backoff
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            transport=transport,
            headers={"Authorization": f"Bearer {secret}"},
        )

    async def _post(self, path: str, body: dict) -> dict:
        url = f"{self._base_url}{path}"
        attempts = self._max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                response = await self._client.post(url, json=body)
            except (httpx.ConnectError, httpx.ReadTimeout):
                if attempt >= attempts:
                    raise AfipUnavailableError("afrelay unavailable") from None
                if self._retry_backoff > 0:
                    await asyncio.sleep(self._retry_backoff)
                continue
            except httpx.HTTPError:
                raise AfipUnavailableError("afrelay unavailable") from None

            if response.status_code == 401:
                raise AfipCredentialMissingError("afrelay credential missing")
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if isinstance(payload, dict) and payload.get("status") == "error":
                error = payload.get("error")
                details = _get(error, "details", "") if error is not None else ""
                raise _RelayErrorModel(str(details))
            if response.status_code >= 400 or not isinstance(payload, dict):
                raise AfipUnavailableError("afrelay unavailable")
            return payload
        raise AfipUnavailableError("afrelay unavailable")

    @staticmethod
    def _success_response(payload: dict, wrapper: str, result_key: str) -> dict:
        response = payload.get("response")
        inner = _get(response, wrapper)
        result = _get(inner, result_key)
        if not isinstance(result, dict):
            raise AfipUnavailableError("afrelay unavailable")
        return result

    async def last_authorized(
        self, *, cuit: str, punto_venta: int, tipo_cbte: int
    ) -> int:
        """Último comprobante autorizado para ``(punto_venta, tipo_cbte)``."""
        body = {
            "Auth": {"Cuit": int(cuit)},
            "PtoVta": punto_venta,
            "CbteTipo": tipo_cbte,
        }
        try:
            payload = await self._post("/wsfev1/FECompUltimoAutorizado", body)
        except _RelayErrorModel:
            raise AfipUnavailableError("afrelay unavailable") from None
        result = self._success_response(
            payload, "FECompUltimoAutorizadoResponse", "FECompUltimoAutorizadoResult"
        )
        errors = _messages(_get(result, "Errors"), "Err")
        if errors:
            raise AfipWsfeError("afip_wsfe_error", errors)
        try:
            return int(_get(result, "CbteNro") or 0)
        except (TypeError, ValueError):
            raise AfipWsfeError(
                "afip_wsfe_error", ["respuesta de numeración ilegible"]
            ) from None

    async def request_cae(self, *, cuit: str, request: dict) -> AfipCaeResult:
        """``FeCAESolicitar`` de un comprobante (el dict es passthrough)."""
        body = {"Auth": {"Cuit": int(cuit)}, "FeCAEReq": request}
        try:
            payload = await self._post("/wsfev1/FECAESolicitar", body)
        except _RelayErrorModel:
            raise AfipUnavailableError("afrelay unavailable") from None
        result = self._success_response(
            payload, "FECAESolicitarResponse", "FECAESolicitarResult"
        )
        errors = _messages(_get(result, "Errors"), "Err")
        if errors:
            raise AfipWsfeError("afip_wsfe_error", errors)

        detalle = (_as_list(_get(_get(result, "FeDetResp"), "FECAEDetResponse")) or [None])[0]
        if detalle is None:
            raise AfipWsfeError("afip_wsfe_error", ["respuesta sin detalle de comprobante"])

        resultado = str(_get(detalle, "Resultado") or "").strip().upper()
        observaciones = tuple(_arca_messages(detalle))
        cae_raw = _get(detalle, "CAE")
        vto_raw = _get(detalle, "CAEFchVto")

        cae = ""
        if cae_raw not in (None, ""):
            try:
                cae = normalize_cae(cae_raw)
            except InvoiceValidationError:
                raise AfipWsfeError("afip_wsfe_error", ["CAE ilegible"]) from None

        cae_vto = None
        if vto_raw not in (None, ""):
            try:
                cae_vto = parse_arca_fecha(vto_raw)
            except InvoiceValidationError:
                raise AfipWsfeError(
                    "afip_wsfe_error", ["vencimiento de CAE ilegible"]
                ) from None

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

        El error model con code 10167 (comprobante inexistente) mapea a
        estado ``"N"`` en vez de ``AfipUnavailableError``.
        """
        body = {
            "Auth": {"Cuit": int(cuit)},
            "FeCompConsReq": {
                "PtoVta": punto_venta,
                "CbteTipo": tipo_cbte,
                "CbteNro": numero,
            },
        }
        try:
            payload = await self._post("/wsfev1/FECompConsultar", body)
        except _RelayErrorModel as exc:
            if "10167" in exc.details:
                return AfipConsultResult(estado="N")
            raise AfipUnavailableError("afrelay unavailable") from None
        result = self._success_response(
            payload, "FECompConsultarResponse", "FECompConsultarResult"
        )
        errors = _messages(_get(result, "Errors"), "Err")
        if errors:
            return AfipConsultResult(estado="E", observaciones=errors)

        result_get = _get(result, "ResultGet")
        if not isinstance(result_get, dict):
            raise AfipWsfeError("afip_wsfe_error", ["respuesta de consulta ilegible"])

        estado = str(_get(result_get, "Resultado") or "").strip().upper()
        observaciones = _arca_messages(result_get)
        cae: str | None = None
        cae_raw = _get(result_get, "CodAutorizacion")
        if cae_raw not in (None, ""):
            try:
                cae = normalize_cae(cae_raw)
            except InvoiceValidationError:
                cae = None
        if estado == "A" and cae is None:
            raise AfipWsfeError("afip_wsfe_error", ["consulta aprobada sin CAE"])
        cae_vto: datetime.date | None = None
        vto_raw = _get(result_get, "FchVto")
        if vto_raw not in (None, ""):
            try:
                cae_vto = parse_arca_fecha(vto_raw)
            except InvoiceValidationError:
                cae_vto = None
        return AfipConsultResult(
            estado=estado or "E",
            cae=cae,
            cae_vto=cae_vto,
            observaciones=observaciones,
        )