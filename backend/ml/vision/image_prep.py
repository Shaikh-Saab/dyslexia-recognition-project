"""Shared, provider-agnostic image preparation for the vision pathway.

Currently just EXIF orientation correction -- a real, previously-missing gap
for phone photos (confirmed absent project-wide before this change). Applied
once at ml.vision.service.assess_image, so both the CNN and Gemini providers
see a consistently-oriented image, without touching the separate production
/assess/handwriting CNN pathway (which never calls assess_image).

Deliberately conservative: this function never raises. Any decode/encode
failure returns the original bytes/mime_type unchanged, so a genuinely bad
upload still surfaces through each provider's own existing error handling
exactly as before this change -- this module only ever improves orientation,
it never becomes a new failure path.
"""

import io
import logging

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

logger = logging.getLogger(__name__)

# Phone photos are frequently HEIC/HEIF; plain Pillow can't decode them
# without this. Mirrors ml/cnn/preprocessing.py's identical registration.
register_heif_opener()


def normalize_image_orientation(image_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    try:
        image = Image.open(io.BytesIO(image_bytes))
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")

        out_format = "PNG" if mime_type == "image/png" else "JPEG"
        buffer = io.BytesIO()
        image.save(buffer, format=out_format)
        out_mime = "image/png" if out_format == "PNG" else "image/jpeg"
        return buffer.getvalue(), out_mime
    except Exception as exc:  # noqa: BLE001 -- deliberately never propagates; see module docstring
        logger.warning("normalize_image_orientation: falling back to original bytes (%s)", exc)
        return image_bytes, mime_type
