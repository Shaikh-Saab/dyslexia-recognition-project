import io

from PIL import Image

from ml.cnn.preprocessing import load_and_transform


def _synthetic_png_bytes(size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, color=(255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_load_and_transform_produces_expected_shape():
    tensor = load_and_transform(_synthetic_png_bytes())
    # batch dim=1, 3 color channels, default 224x224 input size
    assert tensor.shape == (1, 3, 224, 224)


def test_load_and_transform_rejects_garbage_bytes():
    try:
        load_and_transform(b"not an image")
        assert False, "expected ValueError for undecodable image bytes"
    except ValueError:
        pass
