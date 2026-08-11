from dataclasses import dataclass
from functools import lru_cache

import torch

from ml.cnn.model import build_model
from ml.cnn.preprocessing import load_and_transform
from ml.config_loader import load_dataset_config


@dataclass
class CNNOutput:
    class_probabilities: dict[str, float]
    predicted_class: str
    confidence: float


@lru_cache
def get_cnn_model(checkpoint_path: str | None = None):
    """Loads the CNN once and caches it; reused across requests."""
    return build_model(checkpoint_path or None)


def predict_image(image_bytes: bytes, checkpoint_path: str | None = None) -> CNNOutput:
    model = get_cnn_model(checkpoint_path)
    class_names = load_dataset_config()["handwriting"]["class_names"]

    tensor = load_and_transform(image_bytes)
    with torch.no_grad():
        logits = model(tensor)
        probs = torch.softmax(logits, dim=1).squeeze(0).tolist()

    class_probabilities = dict(zip(class_names, probs, strict=True))
    predicted_class = max(class_probabilities, key=class_probabilities.get)
    return CNNOutput(
        class_probabilities=class_probabilities,
        predicted_class=predicted_class,
        confidence=class_probabilities[predicted_class],
    )
