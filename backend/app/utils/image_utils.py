from __future__ import annotations

import io
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.image_config import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, SUPPORTED_IMAGE_FORMATS


class InvalidImageError(ValueError):
    pass


class ImageTooLargeError(ValueError):
    pass


@dataclass(frozen=True)
class ProcessedImage:
    data: bytes
    original_width: int
    original_height: int
    processed_width: int
    processed_height: int
    source_format: str


def process_image(data: bytes) -> ProcessedImage:
    """Validate image bytes, correct orientation, convert to RGB, resize, and JPEG encode."""
    if not data:
        raise InvalidImageError("The uploaded file is empty")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as probe:
                image_format = (probe.format or "").upper()
                if image_format not in SUPPORTED_IMAGE_FORMATS:
                    raise InvalidImageError("Only JPEG, PNG, and WebP images are supported")
                width, height = probe.size
                if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                    raise ImageTooLargeError("Image dimensions exceed the supported limit")
                probe.verify()
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                image = ImageOps.exif_transpose(image).convert("RGB")
                image.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                image.save(out, format="JPEG", quality=88, optimize=True, progressive=True)
                return ProcessedImage(
                    data=out.getvalue(),
                    original_width=width,
                    original_height=height,
                    processed_width=image.width,
                    processed_height=image.height,
                    source_format=image_format,
                )
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ImageTooLargeError("Image dimensions exceed the supported limit") from exc
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise InvalidImageError("The file is not a valid supported image") from exc
