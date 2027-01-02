"""ResendEmailSender (httpx): contrato de payload vía MockTransport, cero red.

Mismo patrón que test_arca_service_client.py: el transport se inyecta.
"""

import base64
import json
import logging

import httpx
import pytest

from data.mail.resend import ResendEmailSender
from domain.email import EmailAttachment, EmailMessage, MailDeliveryError

BASE = "http://resend.test"
KEY = "***"
FROM = "Pastelería Toscana <no-reply@gs-smarthome.com.ar>"


class _Capture:
    def __init__(self, status: int = 200, body: str = "{}"):
        self.status = status
        self.body = body
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, text=self.body)


def _sender(capture: _Capture) -> ResendEmailSender:
    return ResendEmailSender(
        api_key=KEY,
        api_base=BASE,
        from_email=FROM,
        transport=httpx.MockTransport(capture.handler),
    )


def _run(capture: _Capture, message: EmailMessage) -> None:
    import asyncio

    asyncio.run(_sender(capture).send(message))


def test_payload_base():
    cap = _Capture()
    msg = EmailMessage(to="a@example.com", subject="hola", html="<p>hola</p>")
    _run(cap, msg)
    body = json.loads(cap.requests[0].content)
    assert body["to"] == ["a@example.com"]
    assert body["subject"] == "hola"
    assert body["html"] == "<p>hola</p>"
    assert body["from"] == FROM
    assert cap.requests[0].headers["Authorization"] == f"Bearer {KEY}"


def test_payload_incluye_adjuntos_con_content_id():
    cap = _Capture()
    b64 = base64.b64encode(b"\x89PNG-fake").decode()
    att = EmailAttachment(
        filename="logo.png", content_b64=b64, content_id="logo@toscana.pa"
    )
    msg = EmailMessage(
        to="a@example.com",
        subject="s",
        html="<img src='cid:logo@toscana.pa'>",
        attachments=(att,),
    )
    _run(cap, msg)
    body = json.loads(cap.requests[0].content)
    assert body["attachments"] == [
        {"filename": "logo.png", "content": b64, "content_id": "logo@toscana.pa"}
    ]


def test_payload_sin_adjuntos_no_envia_clave():
    cap = _Capture()
    msg = EmailMessage(to="a@example.com", subject="s", html="<p>x</p>")
    _run(cap, msg)
    body = json.loads(cap.requests[0].content)
    assert "attachments" not in body


def test_rechazo_lanza_mail_delivery_error():
    cap = _Capture(status=403, body='{"name":"validation_error"}')
    msg = EmailMessage(to="a@example.com", subject="s", html="<p>x</p>")
    with pytest.raises(MailDeliveryError):
        _run(cap, msg)


def test_rechazo_log_sin_destinatario_asunto_ni_cuerpo_respuesta(caplog):
    cap = _Capture(
        status=403,
        body='{"message": "destinatario@example.com rechazado: motivo-resend-secreto"}',
    )
    msg = EmailMessage(
        to="destinatario@example.com",
        subject="AsuntoSecreto123",
        html="<p>secreto</p>",
    )
    with caplog.at_level(logging.ERROR, logger="data.mail.resend"):
        with pytest.raises(MailDeliveryError):
            _run(cap, msg)
    records = [
        record
        for record in caplog.records
        if record.name == "data.mail.resend" and record.levelno == logging.ERROR
    ]
    assert records, "se esperaba un log ERROR de data.mail.resend"
    log_text = "\n".join(record.getMessage() for record in records)
    assert "403" in log_text
    assert "destinatario@example.com" not in log_text
    assert "AsuntoSecreto123" not in log_text
    assert "motivo-resend-secreto" not in log_text


@pytest.mark.parametrize(
    "exc",
    [
        httpx.ConnectTimeout("timeout conectando", request=httpx.Request("POST", BASE)),
        httpx.ReadTimeout("timeout leyendo", request=httpx.Request("POST", BASE)),
        httpx.ConnectError("red caída", request=httpx.Request("POST", BASE)),
        httpx.HTTPError("fallo de transporte"),
    ],
)
def test_error_de_red_se_traduce_a_mail_delivery_error(exc: httpx.HTTPError):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    sender = ResendEmailSender(
        api_key=KEY,
        api_base=BASE,
        from_email=FROM,
        transport=httpx.MockTransport(handler),
    )
    msg = EmailMessage(
        to="secreto@example.com", subject="AsuntoSecreto", html="<p>x</p>"
    )
    with pytest.raises(MailDeliveryError) as raised:
        _run_async(sender, msg)
    assert raised.value.__cause__ is exc
    assert "secreto@example.com" not in str(raised.value)
    assert "AsuntoSecreto" not in str(raised.value)


def _run_async(sender: ResendEmailSender, message: EmailMessage) -> None:
    import asyncio

    asyncio.run(sender.send(message))


def test_sin_configuracion_no_es_configurado():
    sender = ResendEmailSender(api_key="", from_email=FROM)
    assert sender.is_configured is False
    sender2 = ResendEmailSender(api_key=KEY, from_email="")
    assert sender2.is_configured is False


# ─── US-MAIL-01 T5: plain text, headers and Idempotency-Key ──────────────


def test_text_headers_and_idempotency_key_reach_resend():
    cap = _Capture()
    msg = EmailMessage(
        to="a@example.com",
        subject="hola",
        html="<p>hola</p>",
        text="hola",
        headers=(("List-Unsubscribe", "<https://x.test/u>"),),
        idempotency_key="order-status:o1:confirmed",
    )
    _run(cap, msg)
    [request] = cap.requests
    payload = json.loads(request.content)
    assert payload["text"] == "hola"
    assert payload["headers"] == {"List-Unsubscribe": "<https://x.test/u>"}
    assert request.headers["Idempotency-Key"] == "order-status:o1:confirmed"


def test_without_the_new_fields_the_payload_is_as_before():
    cap = _Capture()
    _run(cap, EmailMessage(to="a@example.com", subject="hola", html="<p>hola</p>"))
    [request] = cap.requests
    payload = json.loads(request.content)
    assert "text" not in payload and "headers" not in payload
    assert "Idempotency-Key" not in request.headers


# Review of #268: a key reused with another body means the mail already went.


def test_a_key_already_used_with_another_body_reads_as_already_sent():
    from domain.email import MailAlreadySentError

    cap = _Capture(status=409, body='{"name":"invalid_idempotent_request"}')
    msg = EmailMessage(
        to="a@example.com", subject="s", html="<p>x</p>", idempotency_key="k"
    )
    with pytest.raises(MailAlreadySentError):
        _run(cap, msg)


def test_a_concurrent_request_with_the_key_is_a_plain_failure_to_retry():
    from domain.email import MailAlreadySentError

    cap = _Capture(status=409, body='{"name":"concurrent_idempotent_requests"}')
    msg = EmailMessage(
        to="a@example.com", subject="s", html="<p>x</p>", idempotency_key="k"
    )
    with pytest.raises(MailDeliveryError) as exc:
        _run(cap, msg)
    assert not isinstance(exc.value, MailAlreadySentError)


def test_a_409_without_a_key_is_a_plain_failure():
    from domain.email import MailAlreadySentError

    cap = _Capture(status=409, body='{"name":"invalid_idempotent_request"}')
    msg = EmailMessage(to="a@example.com", subject="s", html="<p>x</p>")
    with pytest.raises(MailDeliveryError) as exc:
        _run(cap, msg)
    assert not isinstance(exc.value, MailAlreadySentError)
