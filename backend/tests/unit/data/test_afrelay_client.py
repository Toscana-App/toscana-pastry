"""T3a — AfRelayClient (httpx): contrato WSFEv1 vía AFRelay, cero red.

Los transport se simulan con ``httpx.MockTransport`` y ``retry_backoff=0``
para que los reintentos no duerman.
"""

import datetime
import json

import httpx
import pytest

from data.invoicing.afrelay_client import AFRELAY_TIMEOUT_SECONDS, AfRelayClient
from domain.invoicing import (
    AfipConsultResult,
    AfipCredentialMissingError,
    AfipUnavailableError,
    AfipWsfeError,
)

SECRET = "test-jwt-secret-1234567890"
BASE_URL = "http://afrelay.test"
CUIT = "20405048516"
CUIT_INT = 20405048516
CAE = "75123456789012"


def _client(handler, **kwargs) -> AfRelayClient:
    return AfRelayClient(
        BASE_URL,
        SECRET,
        retry_backoff=0,
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


def _body(request: httpx.Request) -> dict:
    return json.loads(request.content)


def _ultimo_ok() -> dict:
    return {
        "status": "success",
        "response": {
            "FECompUltimoAutorizadoResponse": {
                "FECompUltimoAutorizadoResult": {"CbteNro": 42}
            }
        },
    }


def _cae_resp(resultado="A", cae=CAE, vto="20261231", obs=None) -> dict:
    detalle: dict = {"Resultado": resultado, "CAE": cae, "CAEFchVto": vto}
    if obs is not None:
        detalle["Obs"] = {"Observaciones": obs}
    return {
        "status": "success",
        "response": {
            "FECAESolicitarResponse": {
                "FECAESolicitarResult": {
                    "FeCabResp": {"Resultado": resultado},
                    "FeDetResp": {"FECAEDetResponse": [detalle]},
                }
            }
        },
    }


def _consult_ok() -> dict:
    return {
        "status": "success",
        "response": {
            "FECompConsultarResponse": {
                "FECompConsultarResult": {
                    "ResultGet": {
                        "Resultado": "A",
                        "CodAutorizacion": CAE,
                        "FchVto": "20261231",
                    }
                }
            }
        },
    }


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
    assert request.url.path == "/wsfev1/FECompUltimoAutorizado"
    assert request.headers["Authorization"] == f"Bearer {SECRET}"
    assert _body(request) == {"Auth": {"Cuit": CUIT_INT}, "PtoVta": 1, "CbteTipo": 11}


async def test_02_last_authorized_errores_de_arca_se_propagan_saneados():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "status": "success",
                "response": {
                    "FECompUltimoAutorizadoResponse": {
                        "FECompUltimoAutorizadoResult": {
                            "CbteNro": 0,
                            "Errors": {
                                "Err": [
                                    {"Code": 600, "Msg": "Punto de venta inactivo"}
                                ]
                            },
                        }
                    }
                },
            },
        )

    client = _client(handler)
    with pytest.raises(AfipWsfeError) as exc_info:
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    text = str(exc_info.value)
    assert "600" in text
    assert "Punto de venta inactivo" in text
    assert SECRET not in text
    assert "Bearer" not in text


async def test_03_request_cae_aprobada_normaliza_cae_y_fecha():
    def handler(request):
        return httpx.Response(200, json=_cae_resp())

    client = _client(handler)
    request_dict = _cae_request()
    result = await client.request_cae(cuit=CUIT, request=request_dict)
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
                obs=[{"Code": 10015, "Msg": "Fecha fuera de rango"}],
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
    assert request.url.path == "/wsfev1/FECompConsultar"
    assert request.headers["Authorization"] == f"Bearer {SECRET}"
    assert _body(request) == {
        "Auth": {"Cuit": CUIT_INT},
        "FeCompConsReq": {"PtoVta": 1, "CbteTipo": 11, "CbteNro": 7},
    }


async def test_07_consult_comprobante_inexistente_estado_n():
    details = "FECompConsultar: ARCA 10167: comprobante no encontrado"

    def handler(request):
        return httpx.Response(
            200,
            json={
                "status": "error",
                "error": {
                    "method": "FECompConsultar",
                    "error_type": "HTTP Error",
                    "details": details,
                },
            },
        )

    client = _client(handler)
    result = await client.consult(cuit=CUIT, punto_venta=1, tipo_cbte=11, numero=7)
    assert result == AfipConsultResult(estado="N", cae=None, observaciones=[])


async def test_08_401_credencial_faltante_sin_retry():
    calls: list[httpx.Request] = []

    def handler(request):
        calls.append(request)
        return httpx.Response(401, json={"detail": "Invalid JWT"})

    client = _client(handler)
    with pytest.raises(AfipCredentialMissingError):
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    assert len(calls) == 1


async def test_09_error_model_unavailable_sin_details():
    details = f"traceback en /run/secrets/key.pem {SECRET}"

    def handler_502(request):
        return httpx.Response(
            502,
            json={
                "status": "error",
                "error": {
                    "method": "FECAESolicitar",
                    "error_type": "HTTP Error",
                    "details": details,
                },
            },
        )

    client = _client(handler_502)
    with pytest.raises(AfipUnavailableError) as exc_info:
        await client.request_cae(cuit=CUIT, request=_cae_request())
    assert details not in str(exc_info.value)
    assert SECRET not in str(exc_info.value)

    def handler_200(request):
        return httpx.Response(
            200,
            json={
                "status": "error",
                "error": {
                    "method": "FECompUltimoAutorizado",
                    "error_type": "unknown",
                    "details": details,
                },
            },
        )

    client = _client(handler_200)
    with pytest.raises(AfipUnavailableError) as exc_info:
        await client.last_authorized(cuit=CUIT, punto_venta=1, tipo_cbte=11)
    assert details not in str(exc_info.value)
    assert SECRET not in str(exc_info.value)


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