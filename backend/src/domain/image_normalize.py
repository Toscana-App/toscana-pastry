"""Re-encode an uploaded product photo to a clean WebP (US-IMG-02).

Pure bytes in, bytes out: no DB and no storage. Decoding is CPU work, so
callers run it off the event loop (``anyio.to_thread``).
"""

import base64
import io
from dataclasses import dataclass

from PIL import Image, ImageCms, ImageOps

from domain.image_validation import (
    MIN_IMAGE_DIMENSION,
    ImageValidationError,
    image_dimensions,
    image_too_small_error,
    validate_image,
)

# DI4: a 15 MB upload is fine because it is re-encoded, but its pixel count
# is capped so a small file cannot expand into a huge bitmap.
MAX_IMAGE_PIXELS = 40_000_000
# DI3: the stored photo keeps at most 2048 px on its long side.
MAX_IMAGE_SIDE = 2048
WEBP_QUALITY = 85
WEBP_CONTENT_TYPE = "image/webp"
WEBP_EXTENSION = "webp"

# Pillow refuses anything bigger than twice this while decoding; the header
# check below rejects past 1x before Pillow ever opens the file.
# Image.MAX_IMAGE_PIXELS is process-wide: importing this module sets the limit
# for every Pillow use in the backend, which today is only this module.
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

_ALPHA_MODES = ("RGBA", "LA", "PA")
_SRGB_PROFILE = ImageCms.createProfile("sRGB")


@dataclass(frozen=True)
class NormalizedImage:
    data: bytes
    width: int
    height: int
    content_type: str = WEBP_CONTENT_TYPE
    extension: str = WEBP_EXTENSION


def normalize_image(data: bytes) -> NormalizedImage:
    image_type = validate_image(data)
    _reject_too_many_pixels(data, image_type)
    try:
        with Image.open(io.BytesIO(data)) as source:
            if getattr(source, "is_animated", False):
                raise ImageValidationError(
                    "image_animated", "No se aceptan imágenes animadas"
                )
            source.load()
            image = _to_display_pixels(source)
    except ImageValidationError:
        raise
    except Image.DecompressionBombError as error:
        raise _too_many_pixels() from error
    except (OSError, SyntaxError, ValueError) as error:
        raise ImageValidationError(
            "image_unreadable", "No se pudo leer la imagen. Probá con otro archivo."
        ) from error

    image = _fit_long_side(image)
    # The 200 px minimum holds for the stored photo, not only the upload:
    # a very elongated picture (say 4000x200) would shrink below it.
    if min(image.size) < MIN_IMAGE_DIMENSION:
        raise image_too_small_error()
    buffer = io.BytesIO()
    # Only the pixels are written: no EXIF, XMP or ICC from the upload.
    image.save(buffer, format="WEBP", quality=WEBP_QUALITY, exif=b"", xmp=b"")
    return NormalizedImage(data=buffer.getvalue(), width=image.width, height=image.height)


def _reject_too_many_pixels(data: bytes, image_type: str) -> None:
    dimensions = image_dimensions(data, image_type)
    if dimensions is not None and dimensions[0] * dimensions[1] > MAX_IMAGE_PIXELS:
        raise _too_many_pixels()


def _too_many_pixels() -> ImageValidationError:
    return ImageValidationError(
        "image_too_large_dimensions",
        "La imagen tiene demasiados píxeles (máximo 40 megapíxeles).",
    )


def _to_display_pixels(source: Image.Image) -> Image.Image:
    """Upright, sRGB, RGB or RGBA pixels with every piece of metadata dropped."""
    image = ImageOps.exif_transpose(source)
    has_alpha = image.mode in _ALPHA_MODES or (
        image.mode == "P" and "transparency" in image.info
    )
    target_mode = "RGBA" if has_alpha else "RGB"
    icc = image.info.get("icc_profile")
    if icc:
        image = _to_srgb(image, icc, target_mode)
    clean = image.convert(target_mode)
    clean.info = {}
    return clean


def _to_srgb(image: Image.Image, icc: bytes, target_mode: str) -> Image.Image:
    try:
        source_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        return ImageCms.profileToProfile(
            image, source_profile, _SRGB_PROFILE, outputMode=target_mode
        )
    except (ImageCms.PyCMSError, OSError, ValueError):
        # A broken or unsupported profile: keep the pixels as they are.
        return image


def _fit_long_side(image: Image.Image) -> Image.Image:
    long_side = max(image.size)
    if long_side <= MAX_IMAGE_SIDE:
        return image
    scale = MAX_IMAGE_SIDE / long_side
    size = (
        max(1, round(image.width * scale)),
        max(1, round(image.height * scale)),
    )
    return image.resize(size, Image.Resampling.LANCZOS)


# US-IMG-06: a tiny blurred preview the store shows while the photo loads.
PLACEHOLDER_SIDE = 16
PLACEHOLDER_QUALITY = 40
PLACEHOLDER_DATA_URL_PREFIX = f"data:{WEBP_CONTENT_TYPE};base64,"


def make_blur_placeholder(data: bytes) -> str:
    """A data URL of the photo shrunk to 16 px on its long side.

    ``data`` is a photo already produced by ``normalize_image``.
    """
    with Image.open(io.BytesIO(data)) as source:
        source.draft(source.mode, (PLACEHOLDER_SIDE, PLACEHOLDER_SIDE))
        image = source.convert("RGBA" if source.mode in _ALPHA_MODES else "RGB")
    scale = PLACEHOLDER_SIDE / max(image.size)
    size = (
        max(1, round(image.width * scale)),
        max(1, round(image.height * scale)),
    )
    tiny = image.resize(size, Image.Resampling.BOX)
    buffer = io.BytesIO()
    tiny.save(buffer, format="WEBP", quality=PLACEHOLDER_QUALITY)
    return PLACEHOLDER_DATA_URL_PREFIX + base64.b64encode(buffer.getvalue()).decode("ascii")
