"""Phase 4 external domain evaluation.

Runs the frozen leakage-controlled model
(models/cnn/handwriting_cnn_leakage_free_best.pt) against the real external
handwriting images the user added to data/external_eval/, to determine
whether the model behaves differently on website-style input than on the
published dataset, and whether framing/letterbox sensitivity plausibly
explains real-world prediction problems.

This is a MEASUREMENT script: no retraining, no architecture/preprocessing
changes, no threshold tuning, and the external images are never added to
training. Reuses ml.analysis.domain_shift_audit (Phase 3), ml.analysis.hashing
and ml.analysis.perturbation_utils (Phase 2/3) rather than duplicating logic.

## Label-credibility decision (see EXTERNAL_EVALUATION_REPORT.md Section 2)

data/external_eval/white_background_black_ink/{normal,potential_dysgraphia}/
has no metadata -- the only label signal is which folder an image was placed
in. Direct visual inspection of all 60 images found: at least 3 "normal"
images are not genuine handwriting (2 printed/typeset book pages, 1
handwriting-style font rendering of Lorem Ipsum placeholder text); 2 confirmed
exact-duplicate pairs; visible evidence of informal internet curation
(a forum-style username signature, a self-reported non-clinical "what's
dysgraphia" mention). Per the task's own rule ("if labels are uncertain, do
NOT calculate accuracy") and explicit user confirmation, folder labels are
treated as uncertain: this script does NOT compute accuracy/precision/recall/
F1/ROC-AUC as a validated external-performance measure. It reports
descriptive group comparisons instead, clearly labeled as such.

## Content-type review is NOT a silent filter

Every image below has a proposed `content_type` classification from direct
visual inspection, presented as a reviewable finding (see
content_type_review_grid.png) -- not an authoritative filter. No image is
excluded from any aggregate statistic, distribution, or sensitivity
experiment because of its content_type. The ONLY images excluded from
aggregate statistics are the two confirmed exact-duplicate second copies
(EXACT_DUPLICATE_EXCLUSIONS below), each with an explicit filename + reason.

Run from backend/ with the venv active:
    python -m ml.analysis.external_evaluation
"""

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageOps

from ml.analysis.domain_shift_audit import (
    _aggregate_stats,
    _confidence_buckets,
    _image_stats,
    _load_test_images,
    _run_baseline,
    _tensor_to_image,
    _CHECKPOINT_PATH,
)
from ml.analysis.hashing import hamming_distance, perceptual_hash
from ml.analysis.perturbation_utils import (
    custom_pipeline,
    flip_stats,
    pad_loose_framing,
    predict_batch,
    tighter_framing,
    trim_edges,
    trim_edges_left_top,
)
from ml.cnn.inference import predict_image
from ml.cnn.model import build_model
from ml.cnn.preprocessing import (
    _autocrop_to_content,
    _letterbox_resize,
    _maybe_invert,
    _normalize_contrast,
    _normalize_polarity,
    build_eval_transform,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_EXTERNAL_ROOT = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
_RESULTS_DIR = _REPO_ROOT / "results" / "external_evaluation"
_IMAGE_SIZE = (224, 224)


# ---------------------------------------------------------------------------
# Manually-curated review tables (from direct visual inspection of all 60
# images -- see module docstring). Proposed classifications, presented for
# review via content_type_review_grid.png, never used to exclude data.
# ---------------------------------------------------------------------------

CONTENT_TYPE: dict[str, tuple[str, str]] = {
    # filename: (content_type, rationale)
    "Normal_1.jpg": ("printed_or_typeset", "Printed/typeset book page ('How to Speak English Confidently'), not handwriting."),
    "Normal_2.jpg": ("printed_or_typeset", "Printed/typeset quote page ('NEVER GIVE UP'), visible print-shop/academy watermark, not handwriting."),
    "Normal_17.jpg": ("printed_or_typeset", "Printed/typeset quote page ('BELIEVE IN YOURSELF'), uniform typeset font, not handwriting."),
    "Normal_21.png": ("font_rendered_placeholder", "Handwriting-style font rendering 'Lorem Ipsum' placeholder text, not real handwriting."),
    "Normal_26.png": ("unclear", "Branded 'Handwriting Series' product page (SHRIRAM Chits) with an explicit 'Font Author' credit alongside an 'author' credit -- ambiguous whether the cursive text is genuine handwritten copy-work or a font specimen."),
}
_DEFAULT_CONTENT_TYPE = ("genuine_handwriting", "Visually confirmed handwritten content on paper/notebook.")

# Confirmed exact-duplicate pairs (Hamming distance 0 on the Phase 2 hashing
# method, applied after _normalize_polarity + _autocrop_to_content). Visually
# re-confirmed by direct side-by-side inspection.
EXACT_DUPLICATE_EXCLUSIONS: list[tuple[str, str, str]] = [
    ("Normal_28.png", "Normal_4.jpg", "Exact duplicate (Hamming distance 0) of Normal_4.jpg -- same physical image saved twice under different filenames."),
    ("Normal_30.png", "Normal_7.jpg", "Exact duplicate (Hamming distance 0) of Normal_7.jpg -- same physical image saved twice under different filenames."),
]

# Weaker (non-exact) near-duplicate candidates noted for transparency during
# visual review -- NOT excluded from any statistic (see module docstring).
NEAR_DUPLICATE_NOTES: dict[str, str] = {
    "dysgraphia_9.png": "Hamming distance 3 to dysgraphia_17.png; visually very similar content ('shark' passage) -- likely the same underlying sample photographed/cropped twice, not excluded from statistics.",
    "dysgraphia_17.png": "See dysgraphia_9.png.",
}

# Provenance signals visible in image content, paraphrased (never quoting
# usernames verbatim) per the anonymization instruction.
PROVENANCE_NOTES: dict[str, str] = {
    "Normal_20.jpg": "Visible watermark indicates this is from an online handwriting-practice/tutorial account, not an incidental personal sample.",
    "Normal_22.jpg": "Same watermarked source as Normal_20.jpg (handwriting-tutorial account) -- a different essay, same curated series.",
    "Normal_23.jpg": "Same watermarked source as Normal_20.jpg/Normal_22.jpg -- three images from one curated tutorial series, not three independent handwriting samples.",
    "Normal_24.png": "Visible text includes an online-forum-style username signature, indicating this was sourced from a public handwriting-sharing forum post.",
    "dysgraphia_4.png": "Signed 'Anna age 6' -- a commonly-recirculated stock example image of children's early handwriting, not necessarily an original/unique sample.",
    "dysgraphia_5.png": "Visible text is a first-person narrative including a self-reported, non-clinical mention of dysgraphia ('What's dysgraphia?... I'm still trying to answer it') -- a self-report, not a diagnosis.",
    "dysgraphia_14.png": "Visible text explicitly states 'This is a sample of my best handwriting' -- a deliberately-labeled handwriting-tracking sample rather than incidental writing.",
    "dysgraphia_27.png": "Adult/professional-level training notes (EMT-style material); handwriting quality and legibility are visually comparable to several 'normal'-folder samples, an internal inconsistency worth flagging.",
    "dysgraphia_28.png": "A repeated pangram-copying exercise ('the quick brown fox...') -- a structured handwriting-assessment task, not free writing.",
}


def _content_type_of(filename: str) -> tuple[str, str]:
    return CONTENT_TYPE.get(filename, _DEFAULT_CONTENT_TYPE)


def _class_from_folder(folder: str) -> str:
    return {"normal": "low_potential_dysgraphia", "potential_dysgraphia": "potential_dysgraphia"}[folder]


def _collect_external_files() -> list[tuple[Path, str]]:
    """Returns (path, folder_name) for every image under
    data/external_eval/white_background_black_ink/{normal,potential_dysgraphia}/."""
    files = []
    for folder in ("normal", "potential_dysgraphia"):
        folder_dir = _EXTERNAL_ROOT / folder
        if not folder_dir.exists():
            continue
        for path in sorted(folder_dir.iterdir()):
            if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
                files.append((path, folder))
    return files


# ---------------------------------------------------------------------------
# Section 1: Inventory (dimensions, format, duplicates, content-type review)
# ---------------------------------------------------------------------------


def _build_inventory(files: list[tuple[Path, str]]) -> dict:
    excluded_filenames = {excluded for excluded, _, _ in EXACT_DUPLICATE_EXCLUSIONS}

    records = []
    hashes = {}
    for path, folder in files:
        entry = {
            "filename": path.name,
            "folder": folder,
            "format": None,
            "width": None,
            "height": None,
            "aspect_ratio": None,
            "color_mode": None,
            "file_size_bytes": path.stat().st_size,
            "corrupt": False,
            "content_type_proposed": None,
            "content_type_rationale": None,
            "provenance_note": PROVENANCE_NOTES.get(path.name),
            "excluded_from_aggregate_stats": path.name in excluded_filenames,
        }
        try:
            with Image.open(path) as img:
                img.load()
                entry["format"] = img.format
                entry["width"], entry["height"] = img.size
                entry["aspect_ratio"] = img.width / img.height if img.height else None
                entry["color_mode"] = img.mode
                normalized = _autocrop_to_content(_normalize_polarity(img.convert("RGB")))
                hashes[path.name] = perceptual_hash(normalized)
        except Exception as exc:  # noqa: BLE001 -- inventory must not crash on one bad file
            entry["corrupt"] = True
            entry["corrupt_reason"] = str(exc)

        content_type, rationale = _content_type_of(path.name)
        entry["content_type_proposed"] = content_type
        entry["content_type_rationale"] = rationale
        records.append(entry)

    names = list(hashes.keys())
    exact_pairs, close_pairs = [], []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = hamming_distance(hashes[names[i]], hashes[names[j]])
            if d == 0:
                exact_pairs.append({"file_a": names[i], "file_b": names[j], "hamming_distance": d})
            elif d <= 10:
                close_pairs.append({"file_a": names[i], "file_b": names[j], "hamming_distance": d})
    close_pairs.sort(key=lambda p: p["hamming_distance"])

    content_type_counts: dict[str, int] = {}
    for r in records:
        content_type_counts[r["content_type_proposed"]] = content_type_counts.get(r["content_type_proposed"], 0) + 1

    return {
        "n_images": len(records),
        "n_by_folder": {folder: sum(1 for r in records if r["folder"] == folder) for folder in ("normal", "potential_dysgraphia")},
        "content_type_counts_proposed": content_type_counts,
        "records": records,
        "exact_duplicate_pairs_detected": exact_pairs,
        "close_pairs_hamming_le_10": close_pairs,
        "excluded_from_aggregate_stats": [
            {"excluded_filename": excluded, "kept_filename": kept, "reason": reason}
            for excluded, kept, reason in EXACT_DUPLICATE_EXCLUSIONS
        ],
        "near_duplicate_notes": NEAR_DUPLICATE_NOTES,
        "participant_independence": (
            "No participant/session metadata exists for this external set. Participant-level "
            "independence could not be verified. Confirmed exact-duplicate pairs and the "
            "provenance notes above indicate at least some images are not independent even at "
            "the image level."
        ),
    }


def _build_content_type_review_grid(files: list[tuple[Path, str]], path: Path, thumb_size: int = 150) -> None:
    cols = 6
    rows = (len(files) + cols - 1) // cols
    label_h = 34
    cell_w, cell_h = thumb_size, thumb_size + label_h
    sheet = Image.new("RGB", (cell_w * cols, cell_h * rows), (30, 30, 30))
    draw = ImageDraw.Draw(sheet)

    for idx, (file_path, folder) in enumerate(files):
        row, col = divmod(idx, cols)
        try:
            thumb = Image.open(file_path).convert("RGB")
            thumb.thumbnail((thumb_size, thumb_size))
        except Exception:  # noqa: BLE001
            thumb = Image.new("RGB", (thumb_size, thumb_size), (80, 0, 0))
        x, y = col * cell_w, row * cell_h
        sheet.paste(thumb, (x, y))
        content_type, _ = _content_type_of(file_path.name)
        label = f"{file_path.name[:16]}\n{content_type}"
        draw.text((x + 2, y + thumb_size + 2), label, fill=(255, 255, 255))

    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


# ---------------------------------------------------------------------------
# Section 2/3: Website pipeline + checkpoint verification
# ---------------------------------------------------------------------------


def _verify_website_pipeline(sample_files: list[Path]) -> dict:
    from app.main import app
    from app.services.handwriting_service import resolve_checkpoint_path
    from fastapi.testclient import TestClient

    resolved_checkpoint = resolve_checkpoint_path()
    resolved_name = Path(resolved_checkpoint).name if resolved_checkpoint else None

    comparisons = []
    with TestClient(app) as client:
        for path in sample_files:
            image_bytes = path.read_bytes()
            direct = predict_image(image_bytes, checkpoint_path=resolved_checkpoint)

            content_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
            response = client.post("/assess/handwriting", files={"file": (path.name, image_bytes, content_type)})

            match = None
            if response.status_code == 200:
                body = response.json()
                match = (
                    body["predicted_class"] == direct.predicted_class
                    and abs(body["confidence"] - direct.confidence) < 1e-6
                )
            comparisons.append(
                {
                    "filename": path.name,
                    "http_status": response.status_code,
                    "direct_predicted_class": direct.predicted_class,
                    "direct_confidence": direct.confidence,
                    "http_predicted_class": response.json().get("predicted_class") if response.status_code == 200 else None,
                    "http_confidence": response.json().get("confidence") if response.status_code == 200 else None,
                    "direct_and_http_match": match,
                }
            )

    all_matched = all(c["direct_and_http_match"] for c in comparisons if c["http_status"] == 200)
    return {
        "resolved_checkpoint_path": resolved_checkpoint,
        "resolved_checkpoint_filename": resolved_name,
        "resolved_checkpoint_is_leakage_controlled": resolved_name == _CHECKPOINT_PATH.name,
        "sample_comparisons": comparisons,
        "all_sampled_predictions_match": all_matched,
    }


# ---------------------------------------------------------------------------
# Section 4: External inference (production pipeline, via ml.cnn.inference)
# ---------------------------------------------------------------------------


def _run_external_inference(files: list[tuple[Path, str]], checkpoint_path: str) -> list[dict]:
    records = []
    for path, folder in files:
        try:
            image_bytes = path.read_bytes()
            output = predict_image(image_bytes, checkpoint_path=checkpoint_path)
            with Image.open(path) as img:
                width, height = img.size
            records.append(
                {
                    "filename": path.name,
                    "folder": folder,
                    "predicted_class": output.predicted_class,
                    "positive_class_probability": output.class_probabilities["potential_dysgraphia"],
                    "confidence": output.confidence,
                    "width": width,
                    "height": height,
                    "aspect_ratio": width / height if height else None,
                    "preprocessing_success": True,
                }
            )
        except Exception as exc:  # noqa: BLE001
            records.append(
                {
                    "filename": path.name,
                    "folder": folder,
                    "predicted_class": None,
                    "positive_class_probability": None,
                    "confidence": None,
                    "width": None,
                    "height": None,
                    "aspect_ratio": None,
                    "preprocessing_success": False,
                    "error": str(exc),
                }
            )
    return records


def _write_predictions_csv(records: list[dict], path: Path) -> None:
    fieldnames = [
        "filename", "folder", "predicted_class", "positive_class_probability", "confidence",
        "width", "height", "aspect_ratio", "preprocessing_success",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


# ---------------------------------------------------------------------------
# Section 5: Group comparison (descriptive, NOT accuracy)
# ---------------------------------------------------------------------------


def _group_comparison(records: list[dict], excluded_filenames: set[str]) -> dict:
    valid = [r for r in records if r["preprocessing_success"] and r["filename"] not in excluded_filenames]

    def _stats(group_records: list[dict]) -> dict:
        probs = [r["positive_class_probability"] for r in group_records]
        preds = [1 if r["predicted_class"] == "potential_dysgraphia" else 0 for r in group_records]
        return {
            "n": len(group_records),
            "mean_probability": float(np.mean(probs)) if probs else None,
            "median_probability": float(np.median(probs)) if probs else None,
            "std_probability": float(np.std(probs)) if probs else None,
            "fraction_predicted_potential_dysgraphia": float(np.mean(preds)) if preds else None,
        }

    normal_group = [r for r in valid if r["folder"] == "normal"]
    dysgraphia_group = [r for r in valid if r["folder"] == "potential_dysgraphia"]

    return {
        "note": (
            "Descriptive comparison by folder placement -- NOT a validated accuracy measure. "
            "Folder labels are self-declared with no documented labeling protocol (see "
            "dataset_inventory.json); accuracy/precision/recall/F1/ROC-AUC were deliberately "
            "not computed. 'normal'-folder here maps to the low_potential_dysgraphia class "
            "label for probability purposes only."
        ),
        "normal_folder": _stats(normal_group),
        "potential_dysgraphia_folder": _stats(dysgraphia_group),
        "n_excluded_as_duplicates": len(excluded_filenames),
    }


# ---------------------------------------------------------------------------
# Section 6: Image statistics comparison
# ---------------------------------------------------------------------------


def _external_image_stats(files: list[tuple[Path, str]], excluded_filenames: set[str]) -> dict:
    records = []
    for path, _ in files:
        if path.name in excluded_filenames:
            continue
        try:
            image = Image.open(path).convert("RGB")
            records.append(_image_stats(image))
        except Exception:  # noqa: BLE001
            continue
    return _aggregate_stats(records, ["width", "height", "aspect_ratio", "mean_brightness", "contrast_std", "content_fraction"])


def _plot_image_statistics_comparison(internal_stats: dict, external_stats: dict, path: Path) -> None:
    features = ["mean_brightness", "contrast_std", "content_fraction"]
    x = np.arange(len(features))
    internal_vals = [internal_stats[f]["mean"] for f in features]
    external_vals = [external_stats[f]["mean"] for f in features]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar(x - 0.2, internal_vals, width=0.4, label="Internal test", color="#4C72B0")
    ax.bar(x + 0.2, external_vals, width=0.4, label="External", color="#DD8452")
    ax.set_xticks(x)
    ax.set_xticklabels(features, rotation=15, ha="right")
    ax.set_title("Internal vs. external image statistics")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Section 7: Raw + preprocessed comparison grids
# ---------------------------------------------------------------------------


def _build_comparison_grid(pairs: list[tuple[str, Image.Image]], path: Path, thumb_size: int = 220) -> None:
    label_h = 22
    cell_w, cell_h = thumb_size, thumb_size + label_h
    sheet = Image.new("RGB", (cell_w * len(pairs), cell_h), (30, 30, 30))
    draw = ImageDraw.Draw(sheet)
    for i, (label, img) in enumerate(pairs):
        thumb = img.copy().convert("RGB")
        thumb.thumbnail((thumb_size, thumb_size))
        x = i * cell_w
        sheet.paste(thumb, (x, 0))
        draw.text((x + 2, thumb_size + 2), label, fill=(255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


# ---------------------------------------------------------------------------
# Section 10/11: Framing/cropping + letterbox sensitivity on external images
# ---------------------------------------------------------------------------


def _external_baseline_predictions(model, images: list[Image.Image]) -> tuple[np.ndarray, np.ndarray]:
    tensors = [build_eval_transform()(img) for img in images]
    return predict_batch(model, tensors)


def _flip_stats_no_labels(baseline_preds, variant_preds, baseline_probs, variant_probs) -> dict:
    """Same as perturbation_utils.flip_stats, but for external images with no
    trustworthy ground truth: only flip_rate and probability-shift fields are
    meaningful without labels, so the accuracy-shaped fields flip_stats would
    otherwise compute (which need real labels) are omitted rather than
    reported as if they were a real accuracy measure."""
    full = flip_stats(baseline_preds, variant_preds, baseline_probs, variant_probs, baseline_preds)
    return {k: v for k, v in full.items() if k in ("flip_rate", "mean_abs_prob_delta", "median_abs_prob_delta", "max_abs_prob_delta")}


def _run_external_framing_experiment(model, images: list[Image.Image], baseline_preds, baseline_probs) -> dict:
    variants = {
        "extra_margin_30pct": lambda img: pad_loose_framing(img, 0.3),
        "trim_right_bottom_5pct": lambda img: trim_edges(img, 0.05),
        "trim_left_top_5pct": lambda img: trim_edges_left_top(img, 0.05),
        "tighter_framing_5pct_all_sides": lambda img: tighter_framing(img, 0.05),
    }
    results = {}
    for name, fn in variants.items():
        transformed = [fn(img) for img in images]
        tensors = [build_eval_transform()(img) for img in transformed]
        preds, probs = predict_batch(model, tensors)
        results[name] = _flip_stats_no_labels(baseline_preds, preds, baseline_probs, probs)
    return results


def _run_external_letterbox_experiment(model, images: list[Image.Image], baseline_preds, baseline_probs) -> dict:
    results = {}
    for fill_fraction in (0.70, 0.85, 1.00):
        steps = [
            _maybe_invert,
            _normalize_polarity,
            _autocrop_to_content,
            _normalize_contrast,
            lambda img, f=fill_fraction: _letterbox_resize(img, _IMAGE_SIZE, fill_fraction=f),
        ]
        tensors = [custom_pipeline(img, steps) for img in images]
        preds, probs = predict_batch(model, tensors)
        results[f"fill_fraction_{fill_fraction}"] = _flip_stats_no_labels(baseline_preds, preds, baseline_probs, probs)
    return results


# ---------------------------------------------------------------------------
# Section 12: Content scale / line-count estimate
# ---------------------------------------------------------------------------


def _estimate_line_count(image: Image.Image) -> int:
    """Row-wise ink-density projection: counts contiguous bands of rows whose
    ink-pixel count exceeds 15% of the row-max, as a rough line-count
    estimate. Pure image-layout analysis -- no OCR."""
    normalized = _autocrop_to_content(_normalize_polarity(_maybe_invert(image)))
    gray = np.asarray(normalized.convert("L"), dtype=np.float64)
    if gray.size == 0:
        return 0
    row_ink = (gray > gray.mean()).sum(axis=1)
    if row_ink.max() == 0:
        return 0
    threshold = row_ink.max() * 0.15
    is_ink_row = row_ink > threshold
    bands, prev = 0, False
    for v in is_ink_row:
        if v and not prev:
            bands += 1
        prev = bool(v)
    return bands


def _content_scale_comparison(internal_items: list, external_files: list[tuple[Path, str]], excluded_filenames: set[str]) -> dict:
    internal_lines = [_estimate_line_count(image) for image, _, _ in internal_items]
    external_lines = []
    for path, _ in external_files:
        if path.name in excluded_filenames:
            continue
        try:
            external_lines.append(_estimate_line_count(Image.open(path).convert("RGB")))
        except Exception:  # noqa: BLE001
            continue
    return {
        "internal_estimated_line_count": {"mean": float(np.mean(internal_lines)), "std": float(np.std(internal_lines))},
        "external_estimated_line_count": {"mean": float(np.mean(external_lines)), "std": float(np.std(external_lines))},
        "method": "Row-wise ink-density projection banding after autocrop; no OCR used.",
    }


# ---------------------------------------------------------------------------
# Phase 4 extension: ink color / color confound
# ---------------------------------------------------------------------------


def _dominant_ink_color(image: Image.Image) -> dict:
    """Samples foreground/ink pixels (darker than the image mean, since these
    are white-paper/dark-ink photos) in the ORIGINAL color image and
    classifies black/gray vs. blue by comparing the blue channel against the
    red/green average. No OCR."""
    arr = np.asarray(image.convert("RGB"), dtype=np.float64)
    gray = np.asarray(image.convert("L"), dtype=np.float64)
    threshold = gray.mean() - gray.std() * 0.5
    mask = gray < threshold
    if mask.sum() < 20:
        mask = gray < np.percentile(gray, 15)
    ink_pixels = arr[mask]
    if len(ink_pixels) == 0:
        return {"mean_ink_rgb": None, "classified_ink_color": "unclear"}
    r, g, b = ink_pixels.mean(axis=0)
    blue_bias = b - (r + g) / 2
    if blue_bias > 8:
        color = "blue"
    elif abs(r - g) < 8 and abs(g - b) < 8:
        color = "black_or_gray"
    else:
        color = "other"
    return {"mean_ink_rgb": [float(r), float(g), float(b)], "classified_ink_color": color, "blue_bias": float(blue_bias)}


def _verify_color_neutralization(image: Image.Image) -> bool:
    """Confirms _normalize_contrast already collapses the image to a
    grayscale-derived (R==G==B) representation before letterbox/model stage."""
    step_img = _normalize_contrast(_autocrop_to_content(_normalize_polarity(_maybe_invert(image))))
    arr = np.asarray(step_img.convert("RGB"))
    return bool(np.array_equal(arr[:, :, 0], arr[:, :, 1]) and np.array_equal(arr[:, :, 1], arr[:, :, 2]))


def _run_ink_color_experiment(model, files: list[tuple[Path, str]], excluded_filenames: set[str]) -> dict:
    ink_records = []
    for path, folder in files:
        if path.name in excluded_filenames:
            continue
        try:
            image = Image.open(path).convert("RGB")
        except Exception:  # noqa: BLE001
            continue
        ink_info = _dominant_ink_color(image)
        ink_records.append({"filename": path.name, "folder": folder, **ink_info})

    balance: dict[str, dict[str, int]] = {}
    for r in ink_records:
        folder_key = "normal" if r["folder"] == "normal" else "potential_dysgraphia"
        balance.setdefault(folder_key, {}).setdefault(r["classified_ink_color"], 0)
        balance[folder_key][r["classified_ink_color"]] += 1

    sample_images = []
    for r in ink_records:
        if r["classified_ink_color"] == "black_or_gray" and len(sample_images) < 1:
            sample_images.append(next(p for p, _ in files if p.name == r["filename"]))
        if r["classified_ink_color"] == "blue" and len(sample_images) < 2:
            sample_images.append(next(p for p, _ in files if p.name == r["filename"]))

    neutralization_checks = {}
    for p in sample_images:
        image = Image.open(p).convert("RGB")
        neutralization_checks[p.name] = _verify_color_neutralization(image)

    images_for_experiment = []
    for path, _ in files:
        if path.name in excluded_filenames:
            continue
        try:
            images_for_experiment.append(Image.open(path).convert("RGB"))
        except Exception:  # noqa: BLE001
            continue
    baseline_preds, baseline_probs = _external_baseline_predictions(model, images_for_experiment)

    grayscale_variants = [img.convert("L").convert("RGB") for img in images_for_experiment]
    tensors = [build_eval_transform()(img) for img in grayscale_variants]
    gs_preds, gs_probs = predict_batch(model, tensors)
    grayscale_flip = _flip_stats_no_labels(baseline_preds, gs_preds, baseline_probs, gs_probs)

    normalized_variants = [ImageOps.autocontrast(img.convert("L")).convert("RGB") for img in images_for_experiment]
    tensors = [build_eval_transform()(img) for img in normalized_variants]
    norm_preds, norm_probs = predict_batch(model, tensors)
    color_normalized_flip = _flip_stats_no_labels(baseline_preds, norm_preds, baseline_probs, norm_probs)

    return {
        "per_image_ink_color": ink_records,
        "class_by_ink_color_balance": balance,
        "preprocessing_color_neutralization_verified": neutralization_checks,
        "controlled_experiment": {
            "note": "A=original color, B=explicit grayscale, C=grayscale+autocontrast. All run through the full production pipeline.",
            "B_grayscale_vs_A_original_flip_rate": grayscale_flip,
            "C_color_normalized_vs_A_original_flip_rate": color_normalized_flip,
        },
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    excluded_filenames = {excluded for excluded, _, _ in EXACT_DUPLICATE_EXCLUSIONS}

    print("=== Step 1: Inventory + duplicate scan + content-type review ===")
    files = _collect_external_files()
    print(f"  {len(files)} external images found")
    inventory = _build_inventory(files)
    with open(_RESULTS_DIR / "dataset_inventory.json", "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2)
    _build_content_type_review_grid(files, _RESULTS_DIR / "content_type_review_grid.png")
    print(f"  content_type_counts_proposed: {inventory['content_type_counts_proposed']}")
    print(f"  exact duplicate pairs: {len(inventory['exact_duplicate_pairs_detected'])}")

    print("=== Step 2: Internal baseline reference ===")
    model = build_model(str(_CHECKPOINT_PATH))
    model.eval()
    internal_items = _load_test_images()
    baseline = _run_baseline(model, internal_items)
    print(f"  accuracy={baseline['metrics']['accuracy']:.4f}  reproduces_phase2={baseline['reproduces_phase2_reported_metrics']}")
    if baseline["reproduces_phase2_reported_metrics"] is False:
        raise SystemExit("STOPPING: internal baseline does not reproduce Phase 2 reported metrics.")

    print("=== Step 3: Website pipeline / checkpoint verification ===")
    non_duplicate_files = [(p, f) for p, f in files if p.name not in excluded_filenames]
    sample_files = [p for p, _ in non_duplicate_files[:5]]
    website_verification = _verify_website_pipeline(sample_files)
    print(f"  resolved checkpoint: {website_verification['resolved_checkpoint_filename']}")
    print(f"  all sampled predictions match (direct vs HTTP): {website_verification['all_sampled_predictions_match']}")
    if not website_verification["all_sampled_predictions_match"]:
        raise SystemExit("STOPPING: direct inference and HTTP endpoint predictions disagree.")

    print("=== Step 4: External inference (production pipeline) ===")
    checkpoint_path = website_verification["resolved_checkpoint_path"]
    prediction_records = _run_external_inference(files, checkpoint_path)
    _write_predictions_csv(prediction_records, _RESULTS_DIR / "predictions.csv")

    print("=== Step 5: Group comparison (descriptive, not accuracy) ===")
    group_comparison = _group_comparison(prediction_records, excluded_filenames)
    print(f"  normal-folder mean prob: {group_comparison['normal_folder']['mean_probability']:.4f}")
    print(f"  potential_dysgraphia-folder mean prob: {group_comparison['potential_dysgraphia_folder']['mean_probability']:.4f}")

    print("=== Step 6: Image statistics comparison ===")
    internal_stats_records = [_image_stats(image) for image, _, _ in internal_items]
    internal_stats = _aggregate_stats(internal_stats_records, ["width", "height", "aspect_ratio", "mean_brightness", "contrast_std", "content_fraction"])
    external_stats = _external_image_stats(files, excluded_filenames)
    _plot_image_statistics_comparison(internal_stats, external_stats, _RESULTS_DIR / "image_statistics_comparison.png")

    print("=== Step 7: Raw + preprocessed comparison grids ===")
    internal_samples = [(f"internal_{internal_items[i][2]}", internal_items[i][0]) for i in (0, 1)]
    normal_samples_paths = [p for p, f in non_duplicate_files if f == "normal"][:2]
    dysgraphia_samples_paths = [p for p, f in non_duplicate_files if f == "potential_dysgraphia"][:2]
    external_samples = [(f"ext_normal_{p.name}", Image.open(p).convert("RGB")) for p in normal_samples_paths]
    external_samples += [(f"ext_dysg_{p.name}", Image.open(p).convert("RGB")) for p in dysgraphia_samples_paths]

    raw_pairs = internal_samples + external_samples
    _build_comparison_grid(raw_pairs, _RESULTS_DIR / "raw_comparison_grid.png")
    preprocessed_pairs = [(label, _tensor_to_image(build_eval_transform()(img))) for label, img in raw_pairs]
    _build_comparison_grid(preprocessed_pairs, _RESULTS_DIR / "preprocessed_comparison_grid.png")

    print("=== Step 8: Prediction distribution + confidence ===")
    valid_predictions = [r for r in prediction_records if r["preprocessing_success"] and r["filename"] not in excluded_filenames]
    external_probs = [r["positive_class_probability"] for r in valid_predictions]
    external_confidences = [r["confidence"] for r in valid_predictions]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    bins = np.linspace(0, 1, 21)
    ax.hist(baseline["pos_probs"], bins=bins, alpha=0.6, label="Internal test", color="#4C72B0", density=True)
    ax.hist(external_probs, bins=bins, alpha=0.6, label="External (all)", color="#DD8452", density=True)
    ax.set_xlabel("Positive-class (potential_dysgraphia) probability")
    ax.set_title("Prediction probability distribution: internal vs. external")
    ax.legend()
    fig.tight_layout()
    fig.savefig(_RESULTS_DIR / "prediction_distribution.png", dpi=120)
    plt.close(fig)

    confidence_analysis = {
        "internal_test": _confidence_buckets([r["confidence"] for r in baseline["per_image"]]),
        "external_normal_folder": _confidence_buckets([r["confidence"] for r in valid_predictions if r["folder"] == "normal"]),
        "external_dysgraphia_folder": _confidence_buckets([r["confidence"] for r in valid_predictions if r["folder"] == "potential_dysgraphia"]),
    }

    print("=== Step 9: Framing/cropping + letterbox sensitivity (external) ===")
    external_images_for_experiments = [Image.open(p).convert("RGB") for p, _ in non_duplicate_files]
    ext_baseline_preds, ext_baseline_probs = _external_baseline_predictions(model, external_images_for_experiments)
    framing_results = _run_external_framing_experiment(model, external_images_for_experiments, ext_baseline_preds, ext_baseline_probs)
    letterbox_results = _run_external_letterbox_experiment(model, external_images_for_experiments, ext_baseline_preds, ext_baseline_probs)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    labels = list(framing_results.keys())
    ax.barh(labels, [framing_results[k]["flip_rate"] for k in labels], color="#4C72B0")
    ax.set_xlabel("Flip rate (external images)")
    ax.set_title("Framing/cropping sensitivity -- external images")
    ax.set_xlim(0, 1)
    fig.tight_layout()
    fig.savefig(_RESULTS_DIR / "framing_sensitivity.png", dpi=120)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    labels = list(letterbox_results.keys())
    ax.barh(labels, [letterbox_results[k]["flip_rate"] for k in labels], color="#DD8452")
    ax.set_xlabel("Flip rate (external images)")
    ax.set_title("Letterbox sensitivity -- external images")
    ax.set_xlim(0, 1)
    fig.tight_layout()
    fig.savefig(_RESULTS_DIR / "letterbox_sensitivity.png", dpi=120)
    plt.close(fig)

    print("=== Step 10: Content scale / line-count ===")
    content_scale = _content_scale_comparison(internal_items, files, excluded_filenames)

    print("=== Step 11: Ink color / color confound ===")
    ink_color_results = _run_ink_color_experiment(model, files, excluded_filenames)

    print("=== Step 12: Individual case analysis ===")
    sorted_by_prob = sorted(valid_predictions, key=lambda r: r["positive_class_probability"])
    individual_cases = {
        "highest_confidence_potential_dysgraphia_folder": max(
            (r for r in valid_predictions if r["folder"] == "potential_dysgraphia"),
            key=lambda r: r["positive_class_probability"], default=None,
        ),
        "highest_confidence_normal_folder": min(
            (r for r in valid_predictions if r["folder"] == "normal"),
            key=lambda r: r["positive_class_probability"], default=None,
        ),
        "most_borderline": min(valid_predictions, key=lambda r: abs(r["positive_class_probability"] - 0.5), default=None),
        "flagged_non_handwriting_example": next(
            (r for r in valid_predictions if CONTENT_TYPE.get(r["filename"], (None,))[0] in ("printed_or_typeset", "font_rendered_placeholder")),
            None,
        ),
    }

    report = {
        "checkpoint_used": checkpoint_path,
        "dataset_inventory_summary": {
            "n_images": inventory["n_images"],
            "n_by_folder": inventory["n_by_folder"],
            "content_type_counts_proposed": inventory["content_type_counts_proposed"],
            "exact_duplicate_pairs_detected": inventory["exact_duplicate_pairs_detected"],
            "excluded_from_aggregate_stats": inventory["excluded_from_aggregate_stats"],
        },
        "internal_baseline": {
            "metrics": baseline["metrics"],
            "reproduces_phase2_reported_metrics": baseline["reproduces_phase2_reported_metrics"],
        },
        "website_pipeline_verification": website_verification,
        "external_group_comparison": group_comparison,
        "external_performance": {
            "computed": False,
            "reason": "Folder labels treated as uncertain per the label-integrity rule and explicit user decision; see dataset_inventory_summary and EXTERNAL_EVALUATION_REPORT.md Section 2.",
        },
        "image_statistics": {"internal_test": internal_stats, "external": external_stats},
        "prediction_distribution_and_confidence": confidence_analysis,
        "framing_sensitivity": framing_results,
        "letterbox_sensitivity": letterbox_results,
        "content_scale": content_scale,
        "ink_color_analysis": ink_color_results,
        "individual_case_analysis": individual_cases,
    }

    with open(_RESULTS_DIR / "audit_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)

    print(f"\nFull report saved to {_RESULTS_DIR / 'audit_report.json'}")
    print(f"All artifacts saved under {_RESULTS_DIR}")


if __name__ == "__main__":
    main()
