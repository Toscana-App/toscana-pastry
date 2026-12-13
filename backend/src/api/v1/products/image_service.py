"""Product image validation, re-exported from the domain (US-IMG-02)."""

from domain.image_validation import (
    MAX_IMAGE_BYTES,
    MIN_IMAGE_DIMENSION,
    ImageValidationError,
    detect_image_type,
    image_dimensions,
    validate_image,
)

IMAGE_CONTENT_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "webp": "image/webp",
}

__all__ = [
    "IMAGE_CONTENT_TYPES",
    "MAX_IMAGE_BYTES",
    "MIN_IMAGE_DIMENSION",
    "ImageValidationError",
    "detect_image_type",
    "image_dimensions",
    "validate_image",
]
