"""Header dimensions of real encoder output (bug found in US-IMG-02)."""

import io

import pytest
from PIL import Image

from domain.image_validation import image_dimensions, validate_image


def _webp(width: int, height: int, mode: str = "RGB", **kwargs) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, (width, height)).save(buffer, "WEBP", **kwargs)
    return buffer.getvalue()


@pytest.mark.parametrize(
    "options,chunk",
    [({}, b"VP8 "), ({"lossless": True}, b"VP8L"), ({"mode": "RGBA"}, b"VP8X")],
)
def test_webp_dimensions_are_read_for_every_chunk_kind(options, chunk):
    data = _webp(320, 240, **options)
    assert data[12:16] == chunk
    assert image_dimensions(data, "webp") == (320, 240)


def test_a_normal_lossy_webp_passes_validation():
    assert validate_image(_webp(320, 240)) == "webp"
