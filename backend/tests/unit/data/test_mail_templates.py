"""Contrato del template de email de recuperación de contraseña.

Brand Toscana (DESIGN.md): logo oficial (rosetta + "Toscana"), botón
primary con la paleta coral (#ff7078 / coral-ink #2a1215), canvas
#fbf8f6, panel #ffffff. Footer de seguridad con el texto exacto,
fuente chica y style normal.
"""

from data.mail.templates import build_password_reset_email
from domain.email import EmailMessage

LINK = "https://app.toscana.test/recuperar?token=abc123"


def _msg() -> EmailMessage:
    return build_password_reset_email("u@example.com", LINK)


def _html() -> str:
    return _msg().html


def test_subject_y_destinatario():
    msg = _msg()
    assert msg.subject == "Recuperá tu contraseña en Pastelería Toscana"
    assert msg.to == "u@example.com"


def test_logo_toscana_embedido_base64():
    html = _html()
    # El logo viaja embebido (data URI): sin dependencias de hosting
    # de imágenes ni de Soporte WebP de los clientes de email.
    assert 'src="data:image/png;base64,' in html
    assert 'alt="Pastelería Toscana"' in html


def test_boton_primary_paleta_design_md():
    # button-primary de DESIGN.md: coral #ff7078, texto coral-ink
    # #2a1215 (blanco sobre coral queda en 2.6:1 y falla AA),
    # radius 4px (rounded.sm).
    html = _html()
    assert "background-color:#ff7078" in html
    assert "color:#2a1215" in html
    assert "border-radius:4px" in html
    assert f'href="{LINK}"' in html


def test_canvas_panel_ink():
    html = _html()
    assert "#fbf8f6" in html  # canvas (flour paper)
    assert "#ffffff" in html  # panel
    assert "#1c1718" in html  # ink (texto principal)


def test_footer_seguridad_texto_exacto():
    html = _html()
    assert (
        "Si no solicitó este correo electrónico, puede ignorarlo de manera segura."
        in html
    )
    # La frase vieja duplicada fue reemplazada por el footer nuevo.
    assert "Si no solicitaste la recuperación" not in html


def test_footer_font_chica_style_normal():
    html = _html()
    idx = html.find("Si no solicitó este correo electrónico")
    assert idx != -1
    # El <p> del footer declara su propio estilo: 12px + font-style normal.
    block = html[max(0, idx - 300):idx]
    assert "font-size:12px" in block
    assert "font-style:normal" in block


def test_vigencia_y_enlace_fallback():
    html = _html()
    assert "1 hora" in html
    assert "una vez" in html
    # El link aparece en el botón y como texto de fallback.
    assert html.count(LINK) >= 2
