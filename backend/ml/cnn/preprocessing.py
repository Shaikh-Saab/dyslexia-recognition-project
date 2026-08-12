"""Image preprocessing shared by training (val/test), evaluation, and live
inference -- all three MUST use the same non-augmented transform so that a
served prediction matches what the model was validated against. Only
`build_train_transform` (used exclusively for the training split) adds mild
augmentation.

Two properties of the actual dataset (see DATASET.md / results/dataset_inspection/)
shaped these choices:

  1. Extreme aspect ratio variation (e.g. 396x59 up to 1377x360 -- these are
     handwriting *line* crops, not square pages). Naively resizing to a square
     would squash/stretch stroke proportions, which are meaningful for this
     task. We letterbox instead: resize preserving aspect ratio, then pad to
     a square canvas.
  2. Images are already clean, inverted digital scans (white ink on a black
     background, not noisy paper photos) -- no denoising step is applied, since
     smoothing risks blurring exactly the stroke-level irregularity the model
     needs to learn from. `invert_to_dark_on_light` in configs/model_config.yaml
     exists as an opt-in if a future dataset needs it, but defaults to off so
     the original appearance is preserved.
"""

import io
import random
from functools import lru_cache

import numpy as np
import torch
from PIL import Image, ImageOps, ImageStat
from pillow_heif import register_heif_opener
from torchvision import transforms
from transformers import AutoImageProcessor

from ml.config_loader import load_model_config

# Registers HEIC/HEIF as a format Image.open() can decode -- iPhone/iPad photo
# libraries commonly store images this way, and plain Pillow can't read them
# without this.
register_heif_opener()

# Matches this dataset's black background (see DATASET.md). Used both to pad
# letterboxed images and to fill any area exposed by augmentation.
_PAD_COLOR = (0, 0, 0)


def _get_cnn_config() -> dict:
    return load_model_config().get("cnn", {})


@lru_cache
def _get_normalization_stats() -> tuple[list[float], list[float]]:
    """Reads mean/std from the configured backbone's own HF image processor,
    instead of assuming generic ImageNet stats -- keeps normalization correct
    no matter which pretrained checkpoint `configs/model_config.yaml` names."""
    checkpoint = _get_cnn_config()["hf_checkpoint"]
    processor = AutoImageProcessor.from_pretrained(checkpoint)
    return list(processor.image_mean), list(processor.image_std)


def _get_image_size(image_size: tuple[int, int] | None) -> tuple[int, int]:
    if image_size is not None:
        return image_size
    return tuple(_get_cnn_config().get("image_size", (224, 224)))


def _letterbox_resize(
    image: Image.Image, target_size: tuple[int, int], fill_fraction: float = 1.0
) -> Image.Image:
    """Resizes preserving aspect ratio, then pads to an exact target_size square.
    `fill_fraction` (training-only, see build_train_transform) shrinks how much
    of the canvas the resized content fills, leaving extra padding -- this
    randomizes the amount of black border per sample instead of it being a
    fixed, memorizable function of each image's original crop dimensions
    (measured: raw width/height/aspect-ratio alone predict the training label
    with 0.68 ROC-AUC, with zero handwriting content -- almost certainly
    visible via the letterbox padding's border thickness)."""
    target_w, target_h = target_size
    orig_w, orig_h = image.size
    scale = min(target_w / orig_w, target_h / orig_h) * fill_fraction
    new_w, new_h = max(1, round(orig_w * scale)), max(1, round(orig_h * scale))
    resized = image.resize((new_w, new_h), Image.BILINEAR)

    canvas = Image.new("RGB", target_size, _PAD_COLOR)
    offset = ((target_w - new_w) // 2, (target_h - new_h) // 2)
    canvas.paste(resized, offset)
    return canvas


def _maybe_invert(image: Image.Image) -> Image.Image:
    if _get_cnn_config().get("invert_to_dark_on_light", False):
        return ImageOps.invert(image)
    return image


def _normalize_polarity(image: Image.Image) -> Image.Image:
    """Training images are inverted scans (light ink on a dark background).
    Real-world uploads are usually normal photos (dark ink on light paper) --
    without this, those reach the model in a polarity it never saw during
    training. Detects which case an image is via mean brightness and inverts
    only when the background looks light, so already-correct images
    (including the training/val/test set) pass through unchanged."""
    mean_brightness = ImageStat.Stat(image.convert("L")).mean[0]
    if mean_brightness > 127:
        return ImageOps.invert(image)
    return image


def _autocrop_to_content(image: Image.Image, threshold: int = 30) -> Image.Image:
    """Crops out empty background/margin so the framing is closer to the
    tight handwriting-line crops the model was trained on. Only removes
    blank space around the ink -- a photo with multiple lines of text will
    still be cropped to all of them together, which remains a different
    composition than the single-line training crops (not fully solved by
    this step alone)."""
    mask = image.convert("L").point(lambda p: 255 if p > threshold else 0)
    bbox = mask.getbbox()
    if bbox is None:
        return image
    return image.crop(bbox)


def _normalize_contrast(image: Image.Image, clip_std: float = 3.0) -> Image.Image:
    """Per-image z-score normalization (mean 0, std 1, clipped to +/-clip_std,
    then rescaled back to 0-255), removing absolute brightness/contrast as a
    usable shortcut between classes.

    Note: `PIL.ImageOps.autocontrast` was tried first and rejected -- these
    images' pixel values already span the full 0-255 range (min/max extrema),
    so autocontrast (a min/max rescale) was measured to be a no-op here. The
    actual confound is in the mean/stddev of the intensity *distribution*
    (roughly, how much of the image is ink vs. background), which only an
    explicit mean/std normalization addresses. Measured: file size, mean
    brightness, and contrast alone -- zero shape/size info, zero actual
    handwriting content -- predict the training label with 0.82 ROC-AUC,
    almost certainly because the two class folders were captured/scanned/
    compressed under different conditions, not a real handwriting-quality
    signal."""
    arr = np.asarray(image.convert("L"), dtype=np.float32)
    mean, std = arr.mean(), arr.std()
    if std < 1e-6:
        return image
    normalized = np.clip((arr - mean) / std, -clip_std, clip_std)
    rescaled = ((normalized + clip_std) / (2 * clip_std) * 255).astype(np.uint8)
    return Image.fromarray(rescaled, mode="L").convert("RGB")


def build_eval_transform(image_size: tuple[int, int] | None = None) -> transforms.Compose:
    """No augmentation. Used for validation, test, and live inference."""
    image_size = _get_image_size(image_size)
    return transforms.Compose(
        [
            transforms.Lambda(_maybe_invert),
            transforms.Lambda(_normalize_polarity),
            transforms.Lambda(_autocrop_to_content),
            transforms.Lambda(_normalize_contrast),
            transforms.Lambda(lambda img: _letterbox_resize(img, image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=_get_normalization_stats()[0], std=_get_normalization_stats()[1]),
        ]
    )


def build_train_transform(image_size: tuple[int, int] | None = None) -> transforms.Compose:
    """Mild augmentation only. Handwriting orientation/structure is
    meaningful, so this deliberately avoids flips (not left-right or
    top-bottom symmetric) and any aggressive geometric or color distortion --
    just small rotation/translation/scale (simulating natural scan variance)
    and slight brightness/contrast jitter."""
    image_size = _get_image_size(image_size)
    return transforms.Compose(
        [
            transforms.Lambda(_maybe_invert),
            transforms.Lambda(_normalize_polarity),
            transforms.Lambda(_autocrop_to_content),
            transforms.Lambda(_normalize_contrast),
            transforms.Lambda(lambda img: _letterbox_resize(img, image_size, fill_fraction=random.uniform(0.75, 1.0))),
            transforms.RandomAffine(degrees=5, translate=(0.03, 0.03), scale=(0.97, 1.03), fill=_PAD_COLOR),
            transforms.ColorJitter(brightness=0.15, contrast=0.15),
            transforms.ToTensor(),
            transforms.Normalize(mean=_get_normalization_stats()[0], std=_get_normalization_stats()[1]),
        ]
    )


def load_and_transform(image_bytes: bytes, image_size: tuple[int, int] | None = None) -> torch.Tensor:
    """Turns raw uploaded image bytes into a normalized, batched tensor ready
    for the CNN. Uses the same non-augmented transform as validation/test, so
    a served prediction is preprocessed identically to how the model was
    evaluated.

    The whole decode+transform pipeline is wrapped, not just the initial
    decode -- any failure here (bad file, unsupported format, a preprocessing
    edge case) must become this same clean ValueError, which the service
    layer turns into a proper 400 response. Letting anything past this point
    raise unhandled produces a bare 500 with no CORS headers (Starlette's
    ServerErrorMiddleware sits outside CORSMiddleware), which browsers then
    report as a generic, undiagnosable "Failed to fetch" instead of a real
    error message."""
    try:
        pil_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        transform = build_eval_transform(image_size)
        tensor = transform(pil_image)
        return tensor.unsqueeze(0)  # add batch dimension
    except Exception as exc:
        raise ValueError(f"Could not process image: {exc}") from exc
