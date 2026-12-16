"""Templates de email transaccional (es-AR, HTML simple, email-client safe).

Brand Toscana (DESIGN.md):
- Logo oficial embebido vía adjunto con content-id (cid:): Gmail y otros
  clientes eliminan los data-URI base64 del HTML y muestran el placeholder;
  el PNG (los clientes no soportan de forma uniforme WebP) viaja como
  attachment con content_id en la API de Resend.
- Variante CREAM (líneas claras) sobre banda header coral-ink #2a1215:
  la variante ink queda gris y con poco contraste (reportado en Gmail).
- Botón primary con la paleta del sistema: coral #ff7078 + coral-ink #2a1215
  (blanco sobre coral queda en 2.6:1 y falla WCAG AA) y radius 4px.
- Canvas #fbf8f6, panel #ffffff, ink #1c1718, ink-muted #5e5553, rule #e7dfda.
- Layout tabular 600px con estilos inline (Gmail/Outlook stripping-proof).
"""

import base64
from pathlib import Path

from domain.email import EmailAttachment, EmailMessage

_RESET_SUBJECT = "Recuperá tu contraseña en Pastelería Toscana"

_ASSETS_DIR = Path(__file__).parent / "assets"
_LOGO_B64 = base64.b64encode(
    (_ASSETS_DIR / "logo_horizontal_cream.png").read_bytes()
).decode("ascii")
_LOGO_CID = "toscana-logo@toscana.pa"


def build_password_reset_email(to: str, reset_link: str) -> EmailMessage:
    html = f"""\
<body style="margin:0;padding:0;background-color:#fbf8f6;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
         style="background-color:#fbf8f6;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="600" cellpadding="0" cellspacing="0"
               style="width:600px;max-width:100%;background-color:#ffffff;">

          <!-- Marca: banda coral-ink + logo cream (líneas claras) -->
          <tr>
            <td align="center" bgcolor="#2a1215"
                style="background-color:#2a1215;background:#2a1215;padding:28px 40px;">
              <img src="cid:{_LOGO_CID}"
                   width="175" height="54" alt="Pastelería Toscana"
                   border="0" style="display:block;margin:0 auto;font-size:1px;">
            </td>
          </tr>

          <!-- Cuerpo -->
          <tr>
            <td style="padding:16px 40px 32px 40px;font-family:Arial,Helvetica,sans-serif;">
              <p style="margin:0 0 8px 0;font-size:16px;line-height:1.5;color:#1c1718;">
                Hola,
              </p>
              <p style="margin:0 0 16px 0;font-size:20px;line-height:1.3;color:#1c1718;font-weight:bold;">
                Recuperá tu contraseña
              </p>
              <p style="margin:0 0 24px 0;font-size:15px;line-height:1.5;color:#5e5553;">
                Alguien solicitó restablecer la contraseña de tu cuenta en
                Pastelería Toscana. Usá el botón para elegir una nueva.
              </p>
              <table role="presentation" cellpadding="0" cellspacing="0"
                     style="margin:0 0 20px 0;">
                <tr>
                  <td align="center">
                    <a href="{reset_link}"
                       style="display:inline-block;background-color:#ff7078;color:#2a1215;font-family:Arial,Helvetica,sans-serif;font-size:15px;font-weight:bold;line-height:1;text-decoration:none;padding:14px 32px;border-radius:4px;">
                      Restablecer mi contraseña
                    </a>
                  </td>
                </tr>
              </table>
              <p style="margin:0;font-size:13px;line-height:1.5;color:#5e5553;">
                Este enlace vence en <strong style="color:#1c1718;">1 hora</strong>
                y solo se puede usar una vez.
              </p>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="padding:24px 40px 32px 40px;border-top:1px solid #e7dfda;font-family:Arial,Helvetica,sans-serif;text-align:center;">
              <p style="margin:0 0 8px 0;font-size:12px;font-style:normal;line-height:1.5;color:#5e5553;">
                Si no solicitó este correo electrónico, puede ignorarlo de manera segura.
              </p>
              <p style="margin:0 0 4px 0;font-size:12px;line-height:1.5;color:#7d7371;">
                Si el botón no funciona, copiá este enlace en tu navegador:
              </p>
              <p style="margin:0 0 8px 0;font-size:12px;line-height:1.4;word-break:break-all;">
                <a href="{reset_link}" style="color:#9c1d2a;text-decoration:underline;">{reset_link}</a>
              </p>
              <p style="margin:0;font-size:12px;line-height:1.5;color:#7d7371;">
                Pastelería Toscana
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
"""
    return EmailMessage(
        to=to,
        subject=_RESET_SUBJECT,
        html=html,
        attachments=(
            EmailAttachment(
                filename="logo_horizontal_cream.png",
                content_b64=_LOGO_B64,
                content_id=_LOGO_CID,
            ),
        ),
    )
