"""Pure, model-free utilities for the Phase 5 content-scale investigation
(ml.analysis.content_scale_experiments). No CNN/inference calls here -- only
image-array logic, kept separate so it can be unit-tested quickly without
loading the model.

Reuses the existing production preprocessing functions
(ml.cnn.preprocessing) as building blocks rather than reimplementing them;
never changes their behavior.
"""

from collections import Counter

import numpy as np
from PIL import Image

from ml.analysis.perturbation_utils import resize_raw
from ml.cnn.preprocessing import (
    _autocrop_to_content,
    _letterbox_resize,
    _maybe_invert,
    _normalize_contrast,
    _normalize_polarity,
)


def detect_line_bands(image: Image.Image, threshold_fraction: float = 0.15) -> tuple[list[tuple[int, int]], Image.Image]:
    """Row-wise ink-density projection (same method as Phase 4's
    _estimate_line_count), extended to return the actual (y_start, y_end)
    band ranges rather than only a count, plus the
    _autocrop_to_content(_normalize_polarity(...))-normalized image the band
    coordinates are relative to.

    A blank/no-ink image returns a single fallback band spanning the full
    normalized height (documented, not silently empty).
    """
    normalized = _autocrop_to_content(_normalize_polarity(_maybe_invert(image)))
    gray = np.asarray(normalized.convert("L"), dtype=np.float64)
    height = gray.shape[0]
    if height == 0:
        return [(0, 0)], normalized

    row_ink = (gray > gray.mean()).sum(axis=1)
    if row_ink.max() == 0:
        return [(0, height)], normalized

    threshold = row_ink.max() * threshold_fraction
    is_ink_row = row_ink > threshold

    bands: list[tuple[int, int]] = []
    start = None
    for y, is_ink in enumerate(is_ink_row):
        if is_ink and start is None:
            start = y
        elif not is_ink and start is not None:
            bands.append((start, y))
            start = None
    if start is not None:
        bands.append((start, height))

    if not bands:
        bands = [(0, height)]
    return bands, normalized


def group_bands_into_regions(
    bands: list[tuple[int, int]], lines_per_region: int, pad_frac: float = 0.15, image_height: int | None = None
) -> list[tuple[int, int]]:
    """Groups consecutive bands into non-overlapping regions of
    `lines_per_region` bands each, with a small padding margin."""
    regions = []
    for i in range(0, len(bands), lines_per_region):
        group = bands[i : i + lines_per_region]
        y0, y1 = group[0][0], group[-1][1]
        pad = int((y1 - y0) * pad_frac)
        y0p, y1p = max(0, y0 - pad), y1 + pad
        if image_height is not None:
            y1p = min(image_height, y1p)
        regions.append((y0p, y1p))
    return regions


def sliding_windows(
    image_height: int, avg_band_height: float, window_height_lines: float, overlap_frac: float, max_windows: int = 12
) -> list[tuple[int, int]]:
    """Overlapping horizontal windows sized from the image's own measured
    average band height (not a fixed pixel constant), capped at
    `max_windows`."""
    if image_height <= 0:
        return []
    if avg_band_height <= 0:
        avg_band_height = max(1.0, image_height / max(1.0, window_height_lines))

    window_px = max(1, min(image_height, int(round(avg_band_height * window_height_lines * 1.3))))
    step = max(1, int(round(window_px * (1 - overlap_frac))))

    windows: list[tuple[int, int]] = []
    y = 0
    while y < image_height and len(windows) < max_windows:
        y_end = min(y + window_px, image_height)
        windows.append((y, y_end))
        if y_end >= image_height:
            break
        y += step
    return windows


def scale_variants(image: Image.Image, scale_factors: list[float]) -> dict[float, Image.Image]:
    """Thin wrapper around perturbation_utils.resize_raw for each factor."""
    return {factor: resize_raw(image, factor) for factor in scale_factors}


def aggregate_predictions(probs: list[float], preds: list[int], method: str) -> tuple[int, float]:
    """Combines a page's per-region predictions into a single (pred, prob).

    mean/median: threshold the aggregated probability at 0.5.
    majority: mode of predicted labels; ties broken by higher mean probability.
    max: the single region with the highest positive-class probability.
    """
    probs_arr = np.asarray(probs, dtype=float)
    preds_arr = np.asarray(preds, dtype=int)
    if len(probs_arr) == 0:
        raise ValueError("Cannot aggregate an empty list of region predictions.")

    if method == "mean":
        mean_prob = float(probs_arr.mean())
        return int(mean_prob >= 0.5), mean_prob
    if method == "median":
        median_prob = float(np.median(probs_arr))
        return int(median_prob >= 0.5), median_prob
    if method == "majority":
        counts = Counter(preds_arr.tolist())
        top_count = max(counts.values())
        tied = [label for label, c in counts.items() if c == top_count]
        if len(tied) > 1:
            pred = int(probs_arr.mean() >= 0.5)
        else:
            pred = tied[0]
        matching = probs_arr[preds_arr == pred]
        prob = float(matching.mean()) if len(matching) else float(probs_arr.mean())
        return pred, prob
    if method == "max":
        idx = int(np.argmax(probs_arr))
        return int(preds_arr[idx]), float(probs_arr[idx])
    raise ValueError(f"Unknown aggregation method: {method!r}")


def content_occupancy_fraction(image: Image.Image, threshold: int = 30) -> float:
    """Fraction of the image's own area occupied by its autocrop bounding
    box -- same measure used by domain_shift_audit._image_stats."""
    w, h = image.size
    if w == 0 or h == 0:
        return 0.0
    cropped = _autocrop_to_content(image, threshold=threshold)
    return (cropped.width * cropped.height) / (w * h)


def final_pipeline_content_occupancy(
    image: Image.Image, image_size: tuple[int, int], fill_fraction: float = 1.0, threshold: int = 30
) -> float:
    """Empirically measures how much of the FINAL 224x224 (or configured
    size) canvas is actually occupied by non-background content, by running
    the image through the real production steps up to and including
    _letterbox_resize (reused, not reimplemented) and then thresholding the
    result -- an actual measurement of the pipeline's output, not a computed
    assumption about what the letterbox math "should" produce."""
    normalized = _normalize_contrast(_autocrop_to_content(_normalize_polarity(_maybe_invert(image))))
    letterboxed = _letterbox_resize(normalized, image_size, fill_fraction=fill_fraction)
    mask = letterboxed.convert("L").point(lambda p: 255 if p > threshold else 0)
    bbox = mask.getbbox()
    if bbox is None:
        return 0.0
    bbox_w, bbox_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    return (bbox_w * bbox_h) / (image_size[0] * image_size[1])
