"""Real, immediately-executable image preprocessing pipeline.

load bytes -> decode -> RGB -> resize -> denoise -> normalize -> tensor.
Runs on any uploaded image today, independent of whether the CNN head has
been trained.
"""

import io

import cv2
import numpy as np
import torch
from PIL import Image
from torchvision import transforms

from ml.config_loader import load_model_config

# ImageNet normalization stats — required because the backbone is
# ImageNet-pretrained (see model.py).
_IMAGENET_MEAN = [0.485, 0.456, 0.406]
_IMAGENET_STD = [0.229, 0.224, 0.225]


def _denoise(image: np.ndarray) -> np.ndarray:
    """Light denoising pass; safe no-op-ish for already-clean scans."""
    return cv2.fastNlMeansDenoisingColored(image, None, h=5, hColor=5, templateWindowSize=7, searchWindowSize=21)


def load_and_transform(image_bytes: bytes, image_size: tuple[int, int] | None = None) -> torch.Tensor:
    """Turns raw uploaded image bytes into a normalized, batched tensor ready for the CNN."""
    if image_size is None:
        cnn_cfg = load_model_config().get("cnn", {})
        image_size = tuple(cnn_cfg.get("image_size", (224, 224)))

    try:
        pil_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:  # PIL raises various error types for malformed images
        raise ValueError(f"Could not decode image: {exc}") from exc

    np_image = np.array(pil_image)
    denoised = _denoise(np_image)
    denoised_pil = Image.fromarray(denoised)

    transform = transforms.Compose(
        [
            transforms.Resize(image_size),
            transforms.ToTensor(),
            transforms.Normalize(mean=_IMAGENET_MEAN, std=_IMAGENET_STD),
        ]
    )
    tensor = transform(denoised_pil)
    return tensor.unsqueeze(0)  # add batch dimension
