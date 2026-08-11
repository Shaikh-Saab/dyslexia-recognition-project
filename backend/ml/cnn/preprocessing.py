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

import torch
from PIL import Image, ImageOps
from torchvision import transforms

from ml.config_loader import load_model_config

# ImageNet normalization stats — required because the backbone is
# ImageNet-pretrained (see model.py).
_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]

# Matches this dataset's black background (see DATASET.md). Used both to pad
# letterboxed images and to fill any area exposed by augmentation.
_PAD_COLOR = (0, 0, 0)


def _get_cnn_config() -> dict:
    return load_model_config().get("cnn", {})


def _get_image_size(image_size: tuple[int, int] | None) -> tuple[int, int]:
    if image_size is not None:
        return image_size
    return tuple(_get_cnn_config().get("image_size", (224, 224)))


def _letterbox_resize(image: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """Resizes preserving aspect ratio, then pads to an exact target_size square."""
    target_w, target_h = target_size
    orig_w, orig_h = image.size
    scale = min(target_w / orig_w, target_h / orig_h)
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


def build_eval_transform(image_size: tuple[int, int] | None = None) -> transforms.Compose:
    """No augmentation. Used for validation, test, and live inference."""
    image_size = _get_image_size(image_size)
    return transforms.Compose(
        [
            transforms.Lambda(_maybe_invert),
            transforms.Lambda(lambda img: _letterbox_resize(img, image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=_IMAGENET_MEAN, std=_IMAGENET_STD),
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
            transforms.Lambda(lambda img: _letterbox_resize(img, image_size)),
            transforms.RandomAffine(degrees=5, translate=(0.03, 0.03), scale=(0.97, 1.03), fill=_PAD_COLOR),
            transforms.ColorJitter(brightness=0.15, contrast=0.15),
            transforms.ToTensor(),
            transforms.Normalize(mean=_IMAGENET_MEAN, std=_IMAGENET_STD),
        ]
    )


def load_and_transform(image_bytes: bytes, image_size: tuple[int, int] | None = None) -> torch.Tensor:
    """Turns raw uploaded image bytes into a normalized, batched tensor ready
    for the CNN. Uses the same non-augmented transform as validation/test, so
    a served prediction is preprocessed identically to how the model was
    evaluated."""
    try:
        pil_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:  # PIL raises various error types for malformed images
        raise ValueError(f"Could not decode image: {exc}") from exc

    transform = build_eval_transform(image_size)
    tensor = transform(pil_image)
    return tensor.unsqueeze(0)  # add batch dimension
