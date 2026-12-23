"""T2 — ArcaServiceClient (httpx): contrato HTTP de arca-service, cero red.

Los transport se simulan con ``httpx.MockTransport`` y ``retry_backoff=0``
para que los reintentos no duerman. El contrato (``arca-service/README.md``):
``POST /arca/{last-authorized,request-cae,consult}`` con Bearer token; errores
``{error, …}`` 400/401/404/409/413/500/502/503.
"""

import datetime
import json

import httpx
import pytest

from data.invoicing.arca_service_client import (
    ARCA_SDK_CALL_TIMEOUT_SECONDS,
    ArcaServiceClient,
)
from domain.invoicing import (
    AfipConsultResult,
    AfipCredentialMissingError,
    AfipUnavailableError,
    AfipWsfeError,
)

TOKEN = "***"
BASE_URL = "http://arca-service.test"
CUIT = "20405048516"
CAE = "75123456789012"


def _client(handler, **kwargs) -> ArcaServiceClient:
    return ArcaServiceClient(
        BASE_URL,
        TOKEN,
        retry_backoff=0,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def _body(request: httpx.Request) -> dict:
    return json.loads(request.content)


def _ultimo_ok() -> dict:
    return {"last_authorized": 42}


def _cae_resp(resultado="A", cae=CAE, vto="20261231", obs=None) -> dict:
    return {
        "resultado": resultado,
        "cae": cae,
        "cae_vto": vto,
        "observaciones": obs if obs is not None else [],
    }


def _consult_ok() -> dict:
    return {
        "resultado": "A",
        "cae": CAE,
        "cae_vto": "20261231",
        "observaciones": [],
    }


def _consult_not_found() -> dict:
    return {"resultado": "N", "cae": None, "cae_vto": None, "observaciones": []}


def _cae_request() -> dict:
    return {
        "FeCabReq": {"CantReg": 1, "PtoVta": 1, "CbteTipo": 11},
        "FeDetReq": {"FECAEDetRequest": [{"CbteDesde": 7, "CbteHasta": 7}]},
    }


async def test_01_last_authorized_devuelve_cbte_nro_y_envia_body_exacto():
    requests: list[httpx.Request] = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=_ultimo_ok())

    client = _client(handler)
    assert await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11) == 42
    assert len(requests) == 1
    request = requests[0]
    assert request.url.path == "/arca/last-authorized"
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert _body(request) == {"cuit": CUIT, "punto_venta": 1, "tipo_cbte": 11}


async def test_02_503_credencial_faltante_se_propaga_saneado():
    def handler(request):
        return httpx.Response(
            503,
            json={
                "error": "afip_credential_missing",
                "message": "ARCA_CERTIFICATE_PEM is missing",
            },
        )

    client = _client(handler)
    with pytest.raises(AfipCredentialMissingError) as exc_info:
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    text = str(exc_info.value)
    assert "ARCA_CERTIFICATE_PEM" not in text
    assert TOKEN not in text
    assert "Bearer" not in text


async def test_03_request_cae_aprobada_normaliza_cae_y_fecha():
    def handler(request):
        return httpx.Response(200, json=_cae_resp())

    client = _client(handler)
    result = await client.request_cae(cuit=CUIT, request=_cae_request())
    assert result.resultado == "A"
    assert result.cae == CAE
    assert result.cae_vto == datetime.date(2026, 12, 31)
    assert result.observaciones == ()


async def test_04_request_cae_rechazada_devuelve_observaciones_sin_excepcion():
    def handler(request):
        return httpx.Response(
            200,
            json=_cae_resp(
                resultado="R",
                cae=None,
                vto=None,
                obs=["10015: Fecha fuera de rango"],
            ),
        )

    client = _client(handler)
    result = await client.request_cae(cuit=CUIT, request=_cae_request())
    assert result.resultado == "R"
    assert result.cae == ""
    assert result.cae_vto is None
    assert result.observaciones == ("10015: Fecha fuera de rango",)


async def test_05_request_cae_aprobada_sin_cae_es_error():
    def handler(request):
        return httpx.Response(200, json=_cae_resp(cae=None, vto=None))

    client = _client(handler)
    with pytest.raises(AfipWsfeError):
        await client.request_cae(cuit=CUIT, request=_cae_request())


async def test_06_consult_aprobada_y_envia_body_exacto():
    requests: list[httpx.Request] = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=_consult_ok())

    client = _client(handler)
    result = await client.consult(cuit=CUIT, punto_venta=1, tipo_cbte=11, numero=7)
    assert result == AfipConsultResult(
        estado="A",
        cae=CAE,
        cae_vto=datetime.date(2026, 12, 31),
        observaciones=[],
    )
    assert len(requests) == 1
    request = requests[0]
    assert request.url.path == "/arca/consult"
    assert request.headers["Authorization"] == f"Bearer {TOKEN}"
    assert _body(request) == {
        "cuit": CUIT,
        "punto_venta": 1,
        "tipo_cbte": 11,
        "numero": 7,
    }


async def test_07_consult_not_found_estado_n():
    def handler(request):
        return httpx.Response(200, json=_consult_not_found())

    client = _client(handler)
    result = await client.consult(cuit=CUIT, punto_venta=1, tipo_cbte=11, numero=7)
    assert result == AfipConsultResult(estado="N", cae=None, observaciones=[])


async def test_08_401_no_reintenta():
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401, json={"error": "unauthorized"})

    client = _client(handler)
    with pytest.raises(AfipCredentialMissingError):
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    assert len(calls) == 1


async def test_09_500_internal_error_unavailable_sin_details():
    def handler(request):
        return httpx.Response(500, json={"error": "internal_error"})

    client = _client(handler)
    with pytest.raises(AfipUnavailableError) as exc_info:
        await client.request_cae(cuit=CUIT, request=_cae_request())
    assert TOKEN not in str(exc_info.value)


async def test_10_retry_en_errores_de_red_hasta_exito():
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        if len(calls) < 3:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=_ultimo_ok())

    client = _client(handler)
    assert await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11) == 42
    assert len(calls) == 3


async def test_11_connect_error_persistente_unavailable_tras_3_intentos():
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        raise httpx.ConnectError("connection refused", request=request)

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    assert len(calls) == 3


async def test_12_read_timeout_persistente_unavailable_tras_3_intentos():
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("timed out", request=request)

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    assert len(calls) == 3


async def test_13_503_service_disabled_es_unavailable():
    def handler(request):
        return httpx.Response(503, json={"error": "service_disabled"})

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)


async def test_14_503_afip_indeterminate_es_unavailable():
    """503 afip_indeterminate (SDK outcome indeterminate) must surface as
    AfipUnavailableError so issue_invoice reconciles via consult instead of
    reporting a rejection for a voucher ARCA may have authorized."""
    def handler(request):
        return httpx.Response(
            503,
            json={"error": "afip_indeterminate", "reason": "wsfe response timeout"},
        )

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.request_cae(
            cuit=CUIT, request={"FeCabReq": {}, "FeDetReq": []}
        )


@pytest.mark.parametrize(
    ("status", "payload"),
    [
        (400, {"error": "bad_request", "message": "punto_venta must be an integer"}),
        (404, {"error": "not_found"}),
        (409, {"error": "cuit_mismatch"}),
    ],
)
async def test_15_errores_de_contrato_son_unavailable_no_rechazo_fiscal(status, payload):
    """400/404/409 son fallas de configuración o de contrato entre backend y
    arca-service (p. ej. ARCA_TAX_ID vacío o distinto del CUIT de settings),
    no un rechazo de ARCA: deben degradar a 503 (RNF-P13-05), no a 422."""
    def handler(request):
        return httpx.Response(status, json=payload)

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.consult(cuit=CUIT, punto_venta=1, tipo_cbte=11, numero=7)
    with pytest.raises(AfipUnavailableError):
        await client.request_cae(cuit=CUIT, request=_cae_request())


async def test_16_502_afip_unavailable_se_propaga():
    def handler(request):
        return httpx.Response(
            502, json={"error": "afip_unavailable", "detail": "ArcaTransportError"}
        )

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)

async def test_17_request_cae_read_timeout_no_reintenta_y_es_unavailable():
    """request-cae no es idempotente: si ARCA autorizó N y la respuesta llegó
    tarde, reenviar N vuelve rechazado. Ante ReadTimeout se corta enseguida
    con AfipUnavailableError para que el caso de uso concilie con consult."""
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("timed out", request=request)

    client = _client(handler)
    with pytest.raises(AfipUnavailableError):
        await client.request_cae(cuit=CUIT, request=_cae_request())
    assert len(calls) == 1


async def test_18_request_cae_reintenta_ante_connect_error():
    """ConnectError: el pedido no llegó al servicio, reintentar es seguro."""
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        if len(calls) < 2:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=_cae_resp())

    client = _client(handler)
    result = await client.request_cae(cuit=CUIT, request=_cae_request())
    assert result.resultado == "A"
    assert len(calls) == 2


async def test_19_timeout_por_defecto_supera_el_peor_caso_del_servicio():
    """Una emisión puede hacer login WSAA y FECAESolicitar, cada uno con el
    límite del SDK: el backend tiene que esperar más que los dos juntos."""
    timeouts: list[dict] = []

    def handler(request):
        timeouts.append(request.extensions["timeout"])
        return httpx.Response(200, json=_cae_resp())

    client = ArcaServiceClient(
        BASE_URL, TOKEN, retry_backoff=0, transport=httpx.MockTransport(handler)
    )
    await client.request_cae(cuit=CUIT, request=_cae_request())
    assert timeouts[0]["read"] > 2 * ARCA_SDK_CALL_TIMEOUT_SECONDS
