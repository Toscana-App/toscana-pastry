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
    assert msg.subject == "Recuperá tu contraseña en Toscana"
    assert msg.to == "u@example.com"


def test_logo_por_cid_no_base64():
    # Gmail elimina los data-URI de base64 y muestra el placeholder:
    # el logo viaja como adjunto con content-id y se referencia con cid:.
    html = _html()
    assert 'src="cid:toscana-logo@toscana.pa"' in html
    assert 'alt="Toscana"' in html
    assert "data:image/png;base64" not in html


def test_logo_adjunto_ink_con_content_id():
    # El logo ink (líneas oscuras) sobre el panel blanco: sin bandas de
    # fondo (el header coral-ink fue retirado por pedido: quedaba rojizo).
    msg = _msg()
    assert len(msg.attachments) == 1
    att = msg.attachments[0]
    assert att.content_id == "toscana-logo@toscana.pa"
    assert att.filename == "logo_horizontal_ink.png"
    import base64

    raw = base64.b64decode(att.content_b64)
    assert raw.startswith(b"\x89PNG")
    import io

    from PIL import Image

    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    px = im.load()
    solid = [
        c for x in range(im.width) for y in range(im.height) if (c := px[x, y])[3] > 200
    ]
    avg = tuple(sum(c[i] for c in solid) // len(solid) for i in range(3))
    # Ink: líneas oscuras (promedio < 120 por canal), nunca el cream.
    assert all(v < 120 for v in avg), f"logo no ink: {avg}"


def test_sin_banda_header():
    # Pedido de Gaspar: sin fondo rojizo. La celda del logo no declara
    # ningun background oscuro; el logo se apoya sobre el panel blanco.
    html = _html()
    assert 'bgcolor="#2a1215"' not in html
    idx = html.find("cid:toscana-logo@toscana.pa")
    assert idx != -1
    block = html[max(0, idx - 400) : idx]
    assert "background-color:#2a1215" not in block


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
    # US-MAIL-01 S10: voseo, like the rest of the copy.
    assert "Si no lo pediste, podés ignorar este mail." in html
    assert "Si no solicitó" not in html
    # La frase vieja duplicada fue reemplazada por el footer nuevo.
    assert "Si no solicitaste la recuperación" not in html


def test_footer_font_chica_style_normal():
    html = _html()
    idx = html.find("Si no lo pediste, podés ignorar este mail.")
    assert idx != -1
    # El <p> del footer declara su propio estilo: 12px + font-style normal.
    block = html[max(0, idx - 300) : idx]
    assert "font-size:12px" in block
    assert "font-style:normal" in block


def test_vigencia_y_enlace_fallback():
    html = _html()
    assert "1 hora" in html
    assert "una vez" in html
    # El link aparece en el botón y como texto de fallback.
    assert html.count(LINK) >= 2


def test_brand_is_toscana_everywhere():
    # US-MAIL-01 S10 (D-D4): "Toscana" in subject, logo alt and footer.
    assert "Pastelería Toscana" not in _html()


def test_password_mail_has_a_plain_text_version():
    text = _msg().text
    assert "Recuperá tu contraseña" in text
    assert LINK in text
