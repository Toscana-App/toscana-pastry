"""Templates de email transaccional (es-AR, HTML simple)."""

from domain.email import EmailMessage

_RESET_SUBJECT = "Recuperá tu contraseña en Pastelería Toscana"


def build_password_reset_email(to: str, reset_link: str) -> EmailMessage:
    html = f"""\
<div style="font-family:Arial,Helvetica,sans-serif;color:#222;line-height:1.5">
  <p>Hola, ¿necesitás recuperar tu contraseña?</p>
  <p>
    <a href="{reset_link}"
       style="display:inline-block;background:#9a3412;color:#fff;text-decoration:none;
              padding:10px 18px;border-radius:6px">
      Restablecer mi contraseña
    </a>
  </p>
  <p>
    Este enlace vence en <strong>1 hora</strong> y solo se puede usar una vez.
    Si no solicitaste la recuperación, ignorá este correo: tu contraseña no cambia.
  </p>
  <p style="color:#777;font-size:13px">
    Pastelería Toscana<br>
    Si el botón no funciona, copiá este enlace en tu navegador:<br>
    {reset_link}
  </p>
</div>
"""
    return EmailMessage(to=to, subject=_RESET_SUBJECT, html=html)
