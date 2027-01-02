"""US-MAIL-01 T6: order status mail contents (design, section 5)."""

import datetime

import pytest

from data.mail.templates import build_order_status_email
from domain.order import DeliveryMode
from domain.order_notifications import NotificationEvent, OrderStatusMail

DATE = datetime.date(2027, 1, 9)  # sábado
ORDERS_URL = "https://app.toscana.test/my-orders"
UNSUB = "https://api.toscana.test/api/v1/public/order-emails/unsubscribe?token=t"


def _mail(event, mode=DeliveryMode.DELIVERY, **overrides):
    values = {
        "to": "cliente@example.com",
        "event": event,
        "order_code": "TP1A2B3C",
        "order_date": DATE,
        "delivery_mode": mode,
        "pickup_address": "San Martín 123",
        "pickup_hours": "lunes a viernes de 9 a 18",
        "orders_url": ORDERS_URL,
        "unsubscribe_url": UNSUB,
        "idempotency_key": "order-status:o1:x",
    }
    values.update(overrides)
    return build_order_status_email(OrderStatusMail(**values))


@pytest.mark.parametrize(
    ("event", "mode", "subject", "title", "line"),
    [
        (
            NotificationEvent.CONFIRMED,
            DeliveryMode.DELIVERY,
            "Toscana: confirmamos tu pedido TP1A2B3C",
            "Confirmamos tu pedido",
            "Ya lo tenemos en agenda para el sábado 9 de enero.",
        ),
        (
            NotificationEvent.READY_FOR_PICKUP,
            DeliveryMode.PICKUP,
            "Toscana: tu pedido TP1A2B3C ya está listo",
            "Ya podés retirarlo",
            "Te esperamos en San Martín 123, lunes a viernes de 9 a 18.",
        ),
        (
            NotificationEvent.OUT_FOR_DELIVERY,
            DeliveryMode.DELIVERY,
            "Toscana: tu pedido TP1A2B3C ya está listo",
            "Sale para tu domicilio",
            "Lo llevamos el sábado 9 de enero.",
        ),
        (
            NotificationEvent.CANCELLED_BY_SHOP,
            DeliveryMode.DELIVERY,
            "Toscana: cancelamos tu pedido TP1A2B3C",
            "Cancelamos tu pedido",
            "Si tenés dudas, escribinos por WhatsApp.",
        ),
        (
            NotificationEvent.CANCELLED_BY_CUSTOMER,
            DeliveryMode.DELIVERY,
            "Toscana: cancelaste tu pedido TP1A2B3C",
            "Cancelaste tu pedido",
            "Si cambiás de idea, podés hacer uno nuevo.",
        ),
        (
            NotificationEvent.CANCELLED_UNPAID,
            DeliveryMode.DELIVERY,
            "Toscana: cancelamos tu pedido TP1A2B3C",
            "Cancelamos tu pedido",
            "No se completó el pago en 24 horas.",
        ),
        (
            NotificationEvent.DELIVERED,
            DeliveryMode.PICKUP,
            "Gracias por elegir Toscana",
            "¡Gracias por tu compra!",
            "Esperamos que lo disfrutes.",
        ),
    ],
)
def test_each_event_has_the_design_copy(event, mode, subject, title, line):
    msg = _mail(event, mode)
    assert msg.subject == subject
    assert title in msg.html and title in msg.text
    assert line in msg.html and line in msg.text


def test_common_parts():
    msg = _mail(NotificationEvent.CONFIRMED)
    assert msg.to == "cliente@example.com"
    assert 'alt="Toscana"' in msg.html
    assert f'href="{ORDERS_URL}"' in msg.html and "Ver mi pedido" in msg.html
    assert "Toscana · Horneando momentos" in msg.html
    assert "Recibís este aviso porque hiciste un pedido en Toscana." in msg.html
    assert "Dejar de recibir estos avisos" in msg.html
    assert UNSUB.replace("&", "&amp;") in msg.html
    assert UNSUB in msg.text and ORDERS_URL in msg.text
    assert msg.idempotency_key == "order-status:o1:x"
    assert dict(msg.headers) == {
        "List-Unsubscribe": f"<{UNSUB}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    assert '<html lang="es-AR">' in msg.html


def test_progress_marks_the_current_step():
    msg = _mail(NotificationEvent.CONFIRMED)
    assert "Confirmado (ahora)" in msg.text
    assert "Recibido · Confirmado (ahora) · Listo · Entregado" in msg.text


def test_cancelled_mails_have_no_progress():
    assert "(ahora)" not in _mail(NotificationEvent.CANCELLED_BY_SHOP).text


def test_delivery_mail_never_shows_the_customer_address():
    msg = _mail(NotificationEvent.OUT_FOR_DELIVERY, pickup_address="Local 1")
    assert "Envío a domicilio" in msg.html
    assert "Local 1" not in msg.html and "Local 1" not in msg.text


def test_pickup_mail_shows_the_shop_address_and_hours():
    msg = _mail(NotificationEvent.CONFIRMED, DeliveryMode.PICKUP)
    assert "Retiro en el local" in msg.html
    assert "San Martín 123" in msg.html
    assert "lunes a viernes de 9 a 18" in msg.text


def test_pickup_without_shop_data_points_to_whatsapp():
    msg = _mail(
        NotificationEvent.READY_FOR_PICKUP,
        DeliveryMode.PICKUP,
        pickup_address=None,
        pickup_hours=None,
    )
    assert "Te pasamos la dirección por WhatsApp." in msg.html


def test_dynamic_values_are_escaped():
    msg = _mail(
        NotificationEvent.READY_FOR_PICKUP,
        DeliveryMode.PICKUP,
        pickup_address="<script>alert(1)</script>",
    )
    assert "<script>" not in msg.html
    assert "&lt;script&gt;" in msg.html


def test_no_payment_data():
    html = _mail(NotificationEvent.CONFIRMED).html.lower()
    for word in ("cbu", "alias", "tarjeta", "mercado pago"):
        assert word not in html
