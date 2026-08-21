import io

from PIL import Image

from ml.vision.image_prep import normalize_image_orientation


def _png_bytes(size: tuple[int, int], color=(200, 50, 50)) -> bytes:
    image = Image.new("RGB", size, color=color)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _jpeg_bytes_with_exif_orientation(size: tuple[int, int], orientation: int) -> bytes:
    """Builds a JPEG whose pixel grid is `size` but whose EXIF Orientation
    tag says the viewer should rotate it -- exactly what a phone camera
    produces for a portrait photo taken with the sensor in a rotated
    physical position."""
    image = Image.new("RGB", size, color=(10, 200, 10))
    exif = image.getexif()
    exif[0x0112] = orientation  # Orientation tag
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


def test_exif_orientation_is_corrected():
    # Orientation=6 means "rotate 90 CW to display correctly" -- a 100x50
    # stored grid should come out as 50x100 once corrected.
    raw = _jpeg_bytes_with_exif_orientation((100, 50), orientation=6)
    corrected_bytes, mime_type = normalize_image_orientation(raw, "image/jpeg")

    corrected = Image.open(io.BytesIO(corrected_bytes))
    assert corrected.size == (50, 100)
    assert mime_type == "image/jpeg"
    # The corrected image must not carry a leftover non-normal orientation tag.
    assert corrected.getexif().get(0x0112, 1) == 1


def test_image_without_exif_passes_through_unchanged_visually():
    raw = _png_bytes((64, 48))
    corrected_bytes, mime_type = normalize_image_orientation(raw, "image/png")

    corrected = Image.open(io.BytesIO(corrected_bytes))
    assert corrected.size == (64, 48)
    assert mime_type == "image/png"


def test_corrupt_bytes_fall_back_to_original_unchanged():
    garbage = b"this is not an image"
    corrected_bytes, mime_type = normalize_image_orientation(garbage, "image/png")
    assert corrected_bytes == garbage
    assert mime_type == "image/png"


def test_non_png_mime_normalizes_to_jpeg():
    raw = _png_bytes((32, 32))
    _, mime_type = normalize_image_orientation(raw, "image/heic")
    assert mime_type == "image/jpeg"


def test_png_mime_stays_png():
    raw = _png_bytes((32, 32))
    _, mime_type = normalize_image_orientation(raw, "image/png")
    assert mime_type == "image/png"
