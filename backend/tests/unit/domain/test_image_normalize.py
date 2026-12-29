"""normalize_image: WebP 85, <= 2048 px, no metadata, pixel cap (US-IMG-02 T2)."""

import base64
import io
import struct
import zlib

import pytest
from PIL import Image

import domain.image_normalize as normalize_module
from domain.image_normalize import (
    MAX_IMAGE_PIXELS,
    MAX_IMAGE_SIDE,
    PLACEHOLDER_DATA_URL_PREFIX,
    PLACEHOLDER_SIDE,
    WEBP_QUALITY,
    NormalizedImage,
    make_blur_placeholder,
    normalize_image,
)
from domain.image_validation import ImageValidationError

EXIF_ORIENTATION = 0x0112
EXIF_GPS_IFD = 0x8825


def _encode(image: Image.Image, fmt: str, **kwargs) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def _photo(width: int, height: int, mode: str = "RGB") -> Image.Image:
    image = Image.new(mode, (width, height))
    # A gradient, so the encoder has real content to keep.
    for x in range(0, width, max(1, width // 16)):
        for y in range(0, height, max(1, height // 16)):
            image.putpixel(
                (x, y), (x % 256, y % 256, 128) + ((200,) if mode == "RGBA" else ())
            )
    return image


def _decode(result: NormalizedImage) -> Image.Image:
    return Image.open(io.BytesIO(result.data))


def test_constants_follow_the_design():
    assert MAX_IMAGE_SIDE == 2048
    assert WEBP_QUALITY == 85
    assert MAX_IMAGE_PIXELS == 40_000_000
    assert Image.MAX_IMAGE_PIXELS == MAX_IMAGE_PIXELS


def test_large_photo_is_scaled_to_2048_on_the_long_side():
    result = normalize_image(_encode(_photo(3000, 2000), "PNG"))
    assert (result.width, result.height) == (2048, 1365)
    assert _decode(result).size == (2048, 1365)


def test_tall_photo_is_scaled_on_its_long_side():
    result = normalize_image(_encode(_photo(1000, 3000), "JPEG"))
    assert (result.width, result.height) == (683, 2048)


def test_photo_within_the_limit_keeps_its_size():
    result = normalize_image(_encode(_photo(1200, 800), "JPEG"))
    assert (result.width, result.height) == (1200, 800)


def test_output_is_webp():
    result = normalize_image(_encode(_photo(400, 300), "PNG"))
    assert result.content_type == "image/webp"
    assert result.data[:4] == b"RIFF" and result.data[8:12] == b"WEBP"
    assert _decode(result).format == "WEBP"


def test_exif_orientation_is_applied_and_dropped():
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = 6  # rotate 90 degrees clockwise to display
    data = _encode(_photo(300, 200), "JPEG", exif=exif.tobytes())

    result = normalize_image(data)

    assert (result.width, result.height) == (200, 300)
    decoded = _decode(result)
    assert decoded.getexif().get(EXIF_ORIENTATION) is None
    assert "exif" not in decoded.info


def test_gps_and_xmp_metadata_are_removed():
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"
    exif.get_ifd(EXIF_GPS_IFD)[2] = (31.0, 23.0, 0.0)
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF/></x:xmpmeta>'
    data = _encode(_photo(400, 300), "JPEG", exif=exif.tobytes(), xmp=xmp)
    assert b"PhoneMaker" in data

    result = normalize_image(data)

    assert b"PhoneMaker" not in result.data
    assert b"xmpmeta" not in result.data
    decoded = _decode(result)
    assert len(decoded.getexif()) == 0
    assert "xmp" not in decoded.info


def test_png_alpha_is_kept():
    result = normalize_image(_encode(_photo(300, 300, "RGBA"), "PNG"))
    assert _decode(result).mode == "RGBA"


def test_cmyk_jpeg_becomes_rgb():
    data = _encode(Image.new("CMYK", (300, 300), (0, 128, 255, 0)), "JPEG")
    decoded = _decode(normalize_image(data))
    assert decoded.mode == "RGB"


def test_animated_webp_is_rejected():
    frames = [_photo(300, 300), Image.new("RGB", (300, 300), (255, 0, 0))]
    data = _encode(
        frames[0], "WEBP", save_all=True, append_images=frames[1:], duration=100
    )
    with pytest.raises(ImageValidationError) as error:
        normalize_image(data)
    assert error.value.code == "image_animated"


def _png_header_only(width: int, height: int) -> bytes:
    payload = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr = struct.pack(">I", len(payload)) + b"IHDR" + payload
    ihdr += struct.pack(">I", zlib.crc32(b"IHDR" + payload) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + ihdr


def test_more_than_40_megapixels_is_rejected_before_decoding(monkeypatch):
    def must_not_decode(*args, **kwargs):
        raise AssertionError("the image was decoded")

    monkeypatch.setattr(normalize_module.Image, "open", must_not_decode)
    with pytest.raises(ImageValidationError) as error:
        normalize_image(_png_header_only(8000, 6000))
    assert error.value.code == "image_too_large_dimensions"


def test_exactly_40_megapixels_passes_the_header_check(monkeypatch):
    decoded: list[bool] = []

    def fake_open(*args, **kwargs):
        decoded.append(True)
        raise OSError("stop here")

    monkeypatch.setattr(normalize_module.Image, "open", fake_open)
    with pytest.raises(ImageValidationError) as error:
        normalize_image(_png_header_only(8000, 5000))
    assert decoded == [True]
    assert error.value.code == "image_unreadable"


def test_corrupt_image_is_rejected_as_unreadable():
    with pytest.raises(ImageValidationError) as error:
        normalize_image(_png_header_only(300, 300) + b"garbage")
    assert error.value.code == "image_unreadable"


@pytest.mark.parametrize(
    "data,code",
    [
        (b"GIF89a" + b"\x00" * 64, "image_invalid_type"),
        (None, "image_too_small"),
    ],
)
def test_existing_validation_still_runs_first(data, code):
    payload = data if data is not None else _encode(_photo(100, 100), "PNG")
    with pytest.raises(ImageValidationError) as error:
        normalize_image(payload)
    assert error.value.code == code


def test_same_input_gives_same_bytes():
    data = _encode(_photo(2500, 1500), "JPEG")
    assert normalize_image(data).data == normalize_image(data).data


def _icc(profile_name: str) -> bytes:
    from PIL import ImageCms

    return ImageCms.ImageCmsProfile(ImageCms.createProfile(profile_name)).tobytes()


def test_embedded_color_profile_is_converted_and_not_kept():
    data = _encode(_photo(400, 300), "JPEG", icc_profile=_icc("sRGB"))
    decoded = _decode(normalize_image(data))
    assert decoded.mode == "RGB"
    assert "icc_profile" not in decoded.info


def test_broken_color_profile_keeps_the_pixels():
    data = _encode(_photo(400, 300), "JPEG", icc_profile=b"not a profile")
    result = normalize_image(data)
    assert (result.width, result.height) == (400, 300)
    assert "icc_profile" not in _decode(result).info


def test_palette_png_with_transparency_keeps_alpha():
    image = Image.new("P", (300, 300), 0)
    image.putpalette([0, 0, 0, 255, 0, 0] + [0] * 762)
    image.putpixel((10, 10), 1)
    data = _encode(image, "PNG", transparency=0)
    assert _decode(normalize_image(data)).mode == "RGBA"


def test_decoder_pixel_guard_maps_to_too_large_dimensions(monkeypatch):
    def bomb(*args, **kwargs):
        raise Image.DecompressionBombError("too many pixels")

    monkeypatch.setattr(normalize_module.Image, "open", bomb)
    with pytest.raises(ImageValidationError) as error:
        normalize_image(_encode(_photo(300, 300), "PNG"))
    assert error.value.code == "image_too_large_dimensions"


# --- US-IMG-06 T1: blur placeholder -------------------------------------------


def _placeholder_image(placeholder: str) -> Image.Image:
    assert placeholder.startswith(PLACEHOLDER_DATA_URL_PREFIX)
    return Image.open(
        io.BytesIO(base64.b64decode(placeholder[len(PLACEHOLDER_DATA_URL_PREFIX) :]))
    )


def test_placeholder_is_a_webp_data_url_of_16_px_on_the_long_side():
    assert PLACEHOLDER_SIDE == 16
    assert PLACEHOLDER_DATA_URL_PREFIX == "data:image/webp;base64,"
    photo = normalize_image(_encode(_photo(3000, 2000), "JPEG"))

    placeholder = make_blur_placeholder(photo.data)

    decoded = _placeholder_image(placeholder)
    assert decoded.format == "WEBP"
    assert decoded.size == (16, 11)


def test_placeholder_keeps_the_proportion_of_a_tall_photo():
    photo = normalize_image(_encode(_photo(1000, 3000), "PNG"))
    assert _placeholder_image(make_blur_placeholder(photo.data)).size == (5, 16)


def test_placeholder_of_a_2048_px_photo_weighs_less_than_1_kb():
    noise = Image.frombytes(
        "RGB", (2048, 2048), bytes(range(256)) * (2048 * 2048 * 3 // 256)
    )
    photo = normalize_image(_encode(noise, "PNG"))
    assert len(make_blur_placeholder(photo.data).encode()) < 1024


def test_placeholder_keeps_transparency():
    photo = normalize_image(_encode(_photo(300, 300, "RGBA"), "PNG"))
    assert _placeholder_image(make_blur_placeholder(photo.data)).mode == "RGBA"


def test_same_photo_gives_the_same_placeholder():
    photo = normalize_image(_encode(_photo(2500, 1500), "JPEG"))
    assert make_blur_placeholder(photo.data) == make_blur_placeholder(photo.data)


def test_very_elongated_photo_too_thin_after_resize_is_rejected():
    # 4000x200 passes the 200 px check on the upload but would be stored as 2048x102.
    with pytest.raises(ImageValidationError) as error:
        normalize_image(_encode(_photo(4000, 200), "PNG"))
    assert error.value.code == "image_too_small"


def test_elongated_photo_still_200_px_after_resize_passes():
    result = normalize_image(_encode(_photo(2400, 240), "PNG"))
    assert (result.width, result.height) == (2048, 205)


def test_minimum_is_checked_on_the_rotated_photo():
    # EXIF orientation 6 turns 240x2400 into 2400x240: stored as 2048x205.
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = 6
    result = normalize_image(_encode(_photo(240, 2400), "JPEG", exif=exif))
    assert (result.width, result.height) == (2048, 205)
