"""Templates de email transaccional (es-AR, HTML simple, email-client safe).

Brand Toscana (DESIGN.md):
- Logo oficial embebido vía adjunto con content-id (cid:): Gmail y otros
  clientes eliminan los data-URI base64 del HTML y muestran el placeholder;
  el PNG (los clientes no soportan de forma uniforme WebP) viaja como
  attachment con content_id en la API de Resend.
- Variante INK (líneas oscuras) sobre el panel blanco, sin banda de
  fondo: la banda coral-ink del header fue retirada por pedido de
  Gaspar (rojizo) y las líneas cream sin fondo oscuro son inviables.
- Botón primary con la paleta del sistema: coral #ff7078 + coral-ink #2a1215
  (blanco sobre coral queda en 2.6:1 y falla WCAG AA) y radius 4px.
- Canvas #fbf8f6, panel #ffffff, ink #1c1718, ink-muted #5e5553, rule #e7dfda.
- Layout tabular 600px con estilos inline (Gmail/Outlook stripping-proof).

US-MAIL-01: both mails share `_layout`; every mail carries a plain-text
version, and the brand reads "Toscana" (D-D4).
"""

import base64
import datetime
from html import escape
from pathlib import Path

from domain.email import EmailAttachment, EmailMessage
from domain.order import DeliveryMode
from domain.order_notifications import NotificationEvent, OrderStatusMail

BRAND = "Toscana"
_RESET_SUBJECT = f"Recuperá tu contraseña en {BRAND}"

_ASSETS_DIR = Path(__file__).parent / "assets"
_LOGO_B64 = base64.b64encode(
    (_ASSETS_DIR / "logo_horizontal_ink.png").read_bytes()
).decode("ascii")
_LOGO_CID = "toscana-logo@toscana.pa"

_INK = "#1c1718"
_MUTED = "#5e5553"
_FAINT = "#7d7371"
_LINK = "#9c1d2a"
_FONT = "font-family:Arial,Helvetica,sans-serif;"


def _logo_attachment() -> EmailAttachment:
    return EmailAttachment(
        filename="logo_horizontal_ink.png",
        content_b64=_LOGO_B64,
        content_id=_LOGO_CID,
    )


def _button(href: str, label: str) -> str:
    return f"""\
              <table role="presentation" cellpadding="0" cellspacing="0"
                     style="margin:0 0 20px 0;">
                <tr>
                  <td align="center">
                    <a href="{href}"
                       style="display:inline-block;background-color:#ff7078;color:#2a1215;{_FONT}font-size:15px;font-weight:bold;line-height:1;text-decoration:none;padding:14px 32px;border-radius:4px;">
                      {label}
                    </a>
                  </td>
                </tr>
              </table>"""


def _layout(*, preheader: str, body_html: str, footer_html: str) -> str:
    """Shared frame: hidden preheader, logo, body and footer (already escaped)."""
    return f"""\
<!DOCTYPE html>
<html lang="es-AR">
<body style="margin:0;padding:0;background-color:#fbf8f6;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;">{preheader}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
         style="background-color:#fbf8f6;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="600" cellpadding="0" cellspacing="0"
               style="width:600px;max-width:100%;background-color:#ffffff;">

          <!-- Marca -->
          <tr>
            <td align="center" style="padding:36px 40px 8px 40px;">
              <img src="cid:{_LOGO_CID}"
                   width="175" height="54" alt="{BRAND}"
                   border="0" style="display:block;margin:0 auto;font-size:1px;">
            </td>
          </tr>

          <!-- Cuerpo -->
          <tr>
            <td style="padding:16px 40px 32px 40px;{_FONT}">
{body_html}
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding:24px 40px 32px 40px;border-top:1px solid #e7dfda;{_FONT}text-align:center;">
{footer_html}
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


# ─── Password reset ─────────────────────────────────────────────────────────


def build_password_reset_email(to: str, reset_link: str) -> EmailMessage:
    body = f"""\
              <p style="margin:0 0 8px 0;font-size:16px;line-height:1.5;color:{_INK};">
                Hola,
              </p>
              <p style="margin:0 0 16px 0;font-size:20px;line-height:1.3;color:{_INK};font-weight:bold;">
                Recuperá tu contraseña
              </p>
              <p style="margin:0 0 24px 0;font-size:15px;line-height:1.5;color:{_MUTED};">
                Alguien pidió restablecer la contraseña de tu cuenta en
                {BRAND}. Usá el botón para elegir una nueva.
              </p>
{_button(reset_link, "Restablecer mi contraseña")}
              <p style="margin:0;font-size:13px;line-height:1.5;color:{_MUTED};">
                Este enlace vence en <strong style="color:{_INK};">1 hora</strong>
                y solo se puede usar una vez.
              </p>"""
    footer = f"""\
              <p style="margin:0 0 8px 0;font-size:12px;font-style:normal;line-height:1.5;color:{_MUTED};">
                Si no lo pediste, podés ignorar este mail.
              </p>
              <p style="margin:0 0 4px 0;font-size:12px;line-height:1.5;color:{_FAINT};">
                Si el botón no funciona, copiá este enlace en tu navegador:
              </p>
              <p style="margin:0 0 8px 0;font-size:12px;line-height:1.4;word-break:break-all;">
                <a href="{reset_link}" style="color:{_LINK};text-decoration:underline;">{reset_link}</a>
              </p>
              <p style="margin:0;font-size:12px;line-height:1.5;color:{_FAINT};">
                {BRAND}
              </p>"""
    text = "\n".join(
        [
            "Hola,",
            "",
            "Recuperá tu contraseña",
            "",
            f"Alguien pidió restablecer la contraseña de tu cuenta en {BRAND}.",
            "Abrí este enlace para elegir una nueva:",
            reset_link,
            "",
            "Este enlace vence en 1 hora y solo se puede usar una vez.",
            "",
            "Si no lo pediste, podés ignorar este mail.",
            "",
            BRAND,
        ]
    )
    return EmailMessage(
        to=to,
        subject=_RESET_SUBJECT,
        html=_layout(
            preheader="Usá el enlace para elegir una nueva contraseña.",
            body_html=body,
            footer_html=footer,
        ),
        attachments=(_logo_attachment(),),
        text=text,
    )


# ─── Order status (US-MAIL-01) ──────────────────────────────────────────────

_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_STEPS = ("Recibido", "Confirmado", "Listo", "Entregado")
_STEP_OF_EVENT = {
    NotificationEvent.CONFIRMED: 1,
    NotificationEvent.READY_FOR_PICKUP: 2,
    NotificationEvent.OUT_FOR_DELIVERY: 2,
    NotificationEvent.DELIVERED: 3,
}
_NO_PICKUP_DATA = "Te pasamos la dirección por WhatsApp."


def format_order_date(value: datetime.date) -> str:
    """ "sábado 9 de enero": the date as the customer reads it."""
    return f"{_WEEKDAYS[value.weekday()]} {value.day} de {_MONTHS[value.month - 1]}"


def _pickup_sentence(mail: OrderStatusMail) -> str:
    if mail.pickup_address and mail.pickup_hours:
        return f"Te esperamos en {mail.pickup_address}, {mail.pickup_hours}."
    return _NO_PICKUP_DATA


def _copy(mail: OrderStatusMail) -> tuple[str, str, str]:
    """(subject, title, line) of the design table, with the values filled in."""
    code, date = mail.order_code, format_order_date(mail.order_date)
    event = mail.event
    if event is NotificationEvent.CONFIRMED:
        return (
            f"{BRAND}: confirmamos tu pedido {code}",
            "Confirmamos tu pedido",
            f"Ya lo tenemos en agenda para el {date}.",
        )
    if event is NotificationEvent.READY_FOR_PICKUP:
        return (
            f"{BRAND}: tu pedido {code} ya está listo",
            "Ya podés retirarlo",
            _pickup_sentence(mail),
        )
    if event is NotificationEvent.OUT_FOR_DELIVERY:
        return (
            f"{BRAND}: tu pedido {code} ya está listo",
            "Sale para tu domicilio",
            f"Lo llevamos el {date}.",
        )
    if event is NotificationEvent.CANCELLED_BY_SHOP:
        return (
            f"{BRAND}: cancelamos tu pedido {code}",
            "Cancelamos tu pedido",
            "Si tenés dudas, escribinos por WhatsApp.",
        )
    if event is NotificationEvent.CANCELLED_UNPAID:
        # Decision 7: the shop's cancel mail, saying the payment did not go in.
        return (
            f"{BRAND}: cancelamos tu pedido {code}",
            "Cancelamos tu pedido",
            "No se completó el pago en 24 horas. Si tenés dudas, escribinos "
            "por WhatsApp.",
        )
    if event is NotificationEvent.CANCELLED_BY_CUSTOMER:
        return (
            f"{BRAND}: cancelaste tu pedido {code}",
            "Cancelaste tu pedido",
            "Si cambiás de idea, podés hacer uno nuevo.",
        )
    return (
        f"Gracias por elegir {BRAND}",
        "¡Gracias por tu compra!",
        "Esperamos que lo disfrutes.",
    )


def _detail_rows(mail: OrderStatusMail) -> list[tuple[str, str]]:
    pickup = mail.delivery_mode == DeliveryMode.PICKUP
    rows = [
        ("Pedido", mail.order_code),
        ("Modalidad", DeliveryMode(mail.delivery_mode).label),
        (
            "Fecha de retiro" if pickup else "Fecha de entrega",
            format_order_date(mail.order_date),
        ),
    ]
    # Delivery never shows the customer's address (US security criterion).
    if pickup:
        if mail.pickup_address and mail.pickup_hours:
            rows.append(("Dirección", mail.pickup_address))
            rows.append(("Horario", mail.pickup_hours))
        else:
            rows.append(("Dirección", _NO_PICKUP_DATA))
    return rows


def _progress(event: NotificationEvent) -> tuple[str, str] | None:
    """Progress in words (html, text); none for cancellations."""
    current = _STEP_OF_EVENT.get(event)
    if current is None:
        return None
    html_parts, text_parts = [], []
    for index, step in enumerate(_STEPS):
        if index == current:
            html_parts.append(f'<strong style="color:{_INK};">{step} (ahora)</strong>')
            text_parts.append(f"{step} (ahora)")
        else:
            html_parts.append(step)
            text_parts.append(step)
    return " · ".join(html_parts), " · ".join(text_parts)


def build_order_status_email(mail: OrderStatusMail) -> EmailMessage:
    subject, title, line = _copy(mail)
    progress = _progress(mail.event)
    rows = _detail_rows(mail)
    orders_url = escape(mail.orders_url, quote=True)
    unsubscribe_url = escape(mail.unsubscribe_url, quote=True)

    rows_html = "\n".join(
        f"""                <tr>
                  <td style="padding:6px 16px 6px 0;font-size:14px;color:{_MUTED};white-space:nowrap;">{escape(label)}</td>
                  <td style="padding:6px 0;font-size:14px;color:{_INK};">{escape(value)}</td>
                </tr>"""
        for label, value in rows
    )
    progress_html = (
        f"""              <p style="margin:0 0 20px 0;font-size:14px;line-height:1.5;color:{_MUTED};">
                {progress[0]}
              </p>
"""
        if progress
        else ""
    )
    body = f"""\
              <p style="margin:0 0 12px 0;font-size:22px;line-height:1.3;color:{_INK};font-weight:bold;">
                {escape(title)}
              </p>
              <p style="margin:0 0 20px 0;font-size:16px;line-height:1.5;color:{_MUTED};">
                {escape(line)}
              </p>
{progress_html}              <table role="presentation" cellpadding="0" cellspacing="0"
                     style="margin:0 0 24px 0;">
{rows_html}
              </table>
{_button(orders_url, "Ver mi pedido")}"""
    footer = f"""\
              <p style="margin:0 0 8px 0;font-size:12px;line-height:1.5;color:{_FAINT};">
                {BRAND} · Horneando momentos
              </p>
              <p style="margin:0 0 8px 0;font-size:12px;line-height:1.5;color:{_FAINT};">
                Recibís este aviso porque hiciste un pedido en {BRAND}.
              </p>
              <p style="margin:0;font-size:12px;line-height:1.5;">
                <a href="{unsubscribe_url}" style="color:{_LINK};text-decoration:underline;">Dejar de recibir estos avisos</a>
              </p>"""
    text_lines = [title, "", line, ""]
    if progress:
        text_lines += [progress[1], ""]
    text_lines += [f"{label}: {value}" for label, value in rows]
    text_lines += [
        "",
        f"Ver mi pedido: {mail.orders_url}",
        "",
        f"{BRAND} · Horneando momentos",
        f"Recibís este aviso porque hiciste un pedido en {BRAND}.",
        f"Dejar de recibir estos avisos: {mail.unsubscribe_url}",
    ]
    return EmailMessage(
        to=mail.to,
        subject=subject,
        html=_layout(
            preheader=escape(f"{line} Podés seguirlo en Mis pedidos."),
            body_html=body,
            footer_html=footer,
        ),
        attachments=(_logo_attachment(),),
        text="\n".join(text_lines),
        headers=(
            ("List-Unsubscribe", f"<{mail.unsubscribe_url}>"),
            ("List-Unsubscribe-Post", "List-Unsubscribe=One-Click"),
        ),
        idempotency_key=mail.idempotency_key,
    )
