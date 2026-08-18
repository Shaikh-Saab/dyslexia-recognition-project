"""Perturbation/measurement helpers shared by the robustness audit
(ml.analysis.robustness_audit) and the domain-shift audit
(ml.analysis.domain_shift_audit). Kept in one place so both consumers apply
identical perturbations and identical flip/probability-shift statistics.
"""

import numpy as np
import torch
from PIL import Image, ImageEnhance, ImageOps
from torchvision import transforms

from ml.cnn.preprocessing import _get_normalization_stats, _PAD_COLOR


def finalize(image: Image.Image) -> torch.Tensor:
    """ToTensor + Normalize -- the last two steps of build_eval_transform,
    shared by every custom pipeline variant."""
    mean, std = _get_normalization_stats()
    tensor = transforms.ToTensor()(image)
    return transforms.Normalize(mean=mean, std=std)(tensor)


def custom_pipeline(image: Image.Image, steps: list) -> torch.Tensor:
    for step in steps:
        image = step(image)
    return finalize(image)


def predict_batch(model, tensors: list) -> tuple:
    batch = torch.stack(tensors)
    with torch.no_grad():
        probs = torch.softmax(model(batch), dim=1)
    preds = torch.argmax(probs, dim=1).numpy()
    pos_probs = probs[:, 1].numpy()
    return preds, pos_probs


def pad_loose_framing(image: Image.Image, frac: float = 0.3) -> Image.Image:
    """Simulates a real-world photo with sloppy framing: extra dark margin
    around the content, which _autocrop_to_content must then strip back out."""
    w, h = image.size
    bw, bh = int(w * frac), int(h * frac)
    return ImageOps.expand(image, border=(bw, bh, bw, bh), fill=_PAD_COLOR)


def trim_edges(image: Image.Image, frac: float = 0.05) -> Image.Image:
    """Simulates an imperfect crop that clips part of the content off the
    right/bottom edges."""
    w, h = image.size
    return image.crop((0, 0, int(w * (1 - frac)), int(h * (1 - frac))))


def trim_edges_left_top(image: Image.Image, frac: float = 0.05) -> Image.Image:
    """Simulates an imperfect crop that clips part of the content off the
    left/top edges."""
    w, h = image.size
    return image.crop((int(w * frac), int(h * frac), w, h))


def tighter_framing(image: Image.Image, frac: float = 0.05) -> Image.Image:
    """Simulates a slightly tighter crop than the original framing, trimming
    a small margin off every side."""
    w, h = image.size
    return image.crop((int(w * frac), int(h * frac), int(w * (1 - frac)), int(h * (1 - frac))))


def adjust_brightness(image: Image.Image, factor: float) -> Image.Image:
    return ImageEnhance.Brightness(image).enhance(factor)


def adjust_contrast(image: Image.Image, factor: float) -> Image.Image:
    return ImageEnhance.Contrast(image).enhance(factor)


def resize_raw(image: Image.Image, scale: float) -> Image.Image:
    """Resizes the raw image by `scale` before it enters the production
    pipeline, simulating a lower/higher resolution source photo."""
    w, h = image.size
    new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
    return image.resize((new_w, new_h), Image.LANCZOS)


def flip_stats(baseline_preds, variant_preds, baseline_probs, variant_probs, labels) -> dict:
    baseline_preds, variant_preds = np.array(baseline_preds), np.array(variant_preds)
    baseline_probs, variant_probs = np.array(baseline_probs), np.array(variant_probs)
    labels = np.array(labels)
    deltas = np.abs(variant_probs - baseline_probs)
    baseline_acc = float((baseline_preds == labels).mean())
    variant_acc = float((variant_preds == labels).mean())
    return {
        "flip_rate": float((baseline_preds != variant_preds).mean()),
        "mean_abs_prob_delta": float(deltas.mean()),
        "median_abs_prob_delta": float(np.median(deltas)),
        "max_abs_prob_delta": float(deltas.max()),
        "baseline_accuracy": baseline_acc,
        "variant_accuracy": variant_acc,
        "accuracy_delta": variant_acc - baseline_acc,
    }
