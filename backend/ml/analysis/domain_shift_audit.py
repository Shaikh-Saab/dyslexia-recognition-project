"""Phase 3 domain-shift / preprocessing-robustness audit.

Answers: "why can a model that performs reasonably well on the
leakage-controlled dataset test set still produce inaccurate-looking
predictions on images submitted through the website?"

This is a MEASUREMENT script. It does not retrain, does not modify the
architecture, does not modify preprocessing, and does not tune anything. It
uses the frozen leakage-controlled checkpoint
(models/cnn/handwriting_cnn_leakage_free_best.pt) throughout, and reuses the
existing ml.cnn.preprocessing functions and ml.analysis.perturbation_utils
helpers rather than reimplementing any perturbation logic.

Run from backend/ with the venv active:
    python -m ml.analysis.domain_shift_audit

Outputs (results/domain_shift_audit/):
    audit_report.json          all numbers below, machine-readable
    DOMAIN_SHIFT_REPORT.md     written separately (not by this script)
    flip_rates.png
    probability_shift.png
    brightness_contrast_robustness.png
    letterbox_sensitivity.png
    distribution_comparison.png        (only if external images are available)
    preprocessed_examples/*.png
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image, ImageOps
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

from ml.analysis.perturbation_utils import (
    adjust_brightness as _adjust_brightness,
    adjust_contrast as _adjust_contrast,
    custom_pipeline as _custom_pipeline,
    flip_stats as _flip_stats,
    pad_loose_framing as _pad_loose_framing,
    predict_batch as _predict_batch,
    resize_raw as _resize_raw,
    tighter_framing as _tighter_framing,
    trim_edges as _trim_edges,
    trim_edges_left_top as _trim_edges_left_top,
)
from ml.cnn.model import build_model
from ml.cnn.preprocessing import (
    _autocrop_to_content,
    _get_normalization_stats,
    _letterbox_resize,
    _maybe_invert,
    _normalize_contrast,
    _normalize_polarity,
    build_eval_transform,
)
from ml.config_loader import load_dataset_config, load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CHECKPOINT_PATH = _REPO_ROOT / "models" / "cnn" / "handwriting_cnn_leakage_free_best.pt"
_DATASET_KEY = "handwriting_leakage_free"
_EXTERNAL_EVAL_ROOT = _REPO_ROOT / "data" / "external_eval"
_RESULTS_DIR = _REPO_ROOT / "results" / "domain_shift_audit"
_EXAMPLES_DIR = _RESULTS_DIR / "preprocessed_examples"
_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _image_size() -> tuple:
    dataset_cfg = load_dataset_config()[_DATASET_KEY]
    model_cfg = load_model_config()["cnn"]
    return tuple(dataset_cfg.get("image_size", model_cfg.get("image_size", (224, 224))))


def _load_test_images() -> list:
    """Raw (not yet preprocessed) RGB images from
    data/processed_leakage_free/test/, with ground-truth label index
    (alphabetical class order, matching ImageFolder)."""
    dataset_cfg = load_dataset_config()[_DATASET_KEY]
    processed_root = _resolve(dataset_cfg["processed_root"])
    test_dir = processed_root / "test"
    class_names = sorted(dataset_cfg["class_names"])

    items = []
    for label_idx, class_name in enumerate(class_names):
        for file_path in sorted((test_dir / class_name).glob("*.jpg")):
            items.append((Image.open(file_path).convert("RGB"), label_idx, file_path.name))
    return items


def _tensor_to_image(tensor: torch.Tensor) -> Image.Image:
    """Reverses ToTensor+Normalize so a preprocessed model input can be saved
    as a viewable PNG."""
    mean, std = _get_normalization_stats()
    mean_t = torch.tensor(mean).view(3, 1, 1)
    std_t = torch.tensor(std).view(3, 1, 1)
    denorm = (tensor * std_t + mean_t).clamp(0, 1)
    arr = (denorm.permute(1, 2, 0).numpy() * 255).astype(np.uint8)
    return Image.fromarray(arr)


def _image_stats(image: Image.Image) -> dict:
    width, height = image.size
    gray = np.asarray(image.convert("L"), dtype=np.float64)
    cropped = _autocrop_to_content(image)
    content_fraction = (cropped.width * cropped.height) / (width * height) if width and height else 0.0
    return {
        "width": width,
        "height": height,
        "aspect_ratio": width / height if height else 0.0,
        "mean_brightness": float(gray.mean()),
        "contrast_std": float(gray.std()),
        "content_fraction": content_fraction,
    }


def _aggregate_stats(records: list[dict], keys: list[str]) -> dict:
    return {
        key: {
            "mean": float(np.mean([r[key] for r in records])),
            "std": float(np.std([r[key] for r in records])),
        }
        for key in keys
    }


# ---------------------------------------------------------------------------
# 1. Baseline verification
# ---------------------------------------------------------------------------


def _run_baseline(model, items: list) -> dict:
    labels = [label for _, label, _ in items]
    tensors = [build_eval_transform()(image) for image, _, _ in items]
    with torch.no_grad():
        probs = torch.softmax(model(torch.stack(tensors)), dim=1)
    preds = torch.argmax(probs, dim=1).numpy()
    pos_probs = probs[:, 1].numpy()

    per_image = []
    for (_, label, filename), pred, pos_prob in zip(items, preds, pos_probs):
        confidence = float(pos_prob if pred == 1 else 1 - pos_prob)
        per_image.append(
            {
                "filename": filename,
                "ground_truth_label": int(label),
                "predicted_label": int(pred),
                "positive_class_probability": float(pos_prob),
                "confidence": confidence,
                "correct": bool(pred == label),
            }
        )

    metrics = {
        "accuracy": float(accuracy_score(labels, preds)),
        "precision": float(precision_score(labels, preds, zero_division=0)),
        "recall": float(recall_score(labels, preds, zero_division=0)),
        "f1_score": float(f1_score(labels, preds, zero_division=0)),
        "roc_auc": float(roc_auc_score(labels, pos_probs)) if len(set(labels)) == 2 else None,
        "test_set_size": len(items),
    }

    reported_path = _REPO_ROOT / "results" / "leakage_free_evaluation" / "test_metrics.json"
    reproduces_reported = None
    max_metric_diff = None
    if reported_path.exists():
        with open(reported_path, encoding="utf-8") as f:
            reported = json.load(f)
        diffs = [abs(metrics[k] - reported[k]) for k in ("accuracy", "precision", "recall", "f1_score", "roc_auc")]
        max_metric_diff = max(diffs)
        reproduces_reported = max_metric_diff < 1e-6

    return {
        "metrics": metrics,
        "per_image": per_image,
        "preds": preds,
        "pos_probs": pos_probs,
        "labels": labels,
        "reproduces_phase2_reported_metrics": reproduces_reported,
        "max_metric_diff_vs_reported": max_metric_diff,
    }


# ---------------------------------------------------------------------------
# 2. Website pipeline audit
# ---------------------------------------------------------------------------


def _website_pipeline_audit(sample_image_path: Path) -> dict:
    from app.services.handwriting_service import resolve_checkpoint_path
    from ml.cnn.preprocessing import load_and_transform

    resolved_checkpoint = resolve_checkpoint_path()

    with open(sample_image_path, "rb") as f:
        image_bytes = f.read()
    live_tensor = load_and_transform(image_bytes).squeeze(0)
    offline_tensor = build_eval_transform()(Image.open(sample_image_path).convert("RGB"))

    identical = torch.equal(live_tensor, offline_tensor)
    max_abs_diff = float((live_tensor - offline_tensor).abs().max().item())

    resolved_name = Path(resolved_checkpoint).name if resolved_checkpoint else None
    return {
        "resolved_checkpoint_path": resolved_checkpoint,
        "resolved_checkpoint_filename": resolved_name,
        "resolved_checkpoint_is_leakage_controlled": resolved_name == _CHECKPOINT_PATH.name,
        "live_vs_offline_preprocessing_tensor_identical": identical,
        "max_abs_tensor_diff_live_vs_offline": max_abs_diff,
        "notes": [
            "Live path: routes_handwriting.py -> handwriting_service.assess_handwriting "
            "-> handwriting_service.run_cnn_inference -> ml.cnn.inference.predict_image "
            "-> ml.cnn.preprocessing.load_and_transform.",
            "Offline path (evaluate.py, and this audit's own baseline/perturbation "
            "experiments): ml.cnn.preprocessing.build_eval_transform, called directly "
            "on a PIL image instead of raw upload bytes.",
            "load_and_transform() is a thin wrapper around build_eval_transform() (decodes "
            "bytes -> PIL, applies the same transform, adds a batch dimension) -- confirmed "
            "empirically above to produce identical tensors for the same input image.",
            "No EXIF-orientation handling exists in either path (frontend or backend) -- a "
            "phone photo's rotation metadata is not corrected anywhere, but identically so "
            "in both live and offline paths, so this is a shared limitation, not a "
            "live/offline mismatch.",
            "Frontend file-picker/drag-drop path sends the original file bytes unmodified. "
            "The separate camera-capture path re-encodes to JPEG quality 0.92 at native "
            "camera resolution via canvas, but does not resize.",
            f"CNN_MODEL_PATH fix applied in backend/.env this phase: live app now resolves "
            f"to {resolved_name}.",
        ],
    }


# ---------------------------------------------------------------------------
# 3. Polarity + background/ink presentation
# ---------------------------------------------------------------------------


def _simulate_paper_background(image: Image.Image, seed: int = 0) -> Image.Image:
    """SYNTHETIC simulation only -- not a real photograph. Adds a mild uneven
    lighting gradient plus grain noise to a polarity-inverted (light
    background, dark ink) image, approximating some superficial
    characteristics of a phone photo of paper. Used only as a stand-in in the
    absence of real external images (see data/external_eval/README.md)."""
    rng = np.random.default_rng(seed)
    arr = np.asarray(image.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    gradient = np.linspace(-15, 15, w, dtype=np.float32)[None, :, None]
    noise = rng.normal(0, 6, arr.shape).astype(np.float32)
    arr = np.clip(arr + gradient + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _run_polarity_and_background_experiment(model, items: list, baseline: dict) -> dict:
    labels, baseline_preds, baseline_probs = baseline["labels"], baseline["preds"], baseline["pos_probs"]

    inverted = [ImageOps.invert(image) for image, _, _ in items]
    tensors = [build_eval_transform()(img) for img in inverted]
    preds, probs = _predict_batch(model, tensors)
    polarity = {"full_pipeline_inverted_input": _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)}

    steps = [_maybe_invert, _autocrop_to_content, _normalize_contrast, lambda img: _letterbox_resize(img, _image_size())]
    tensors = [_custom_pipeline(img, steps) for img in inverted]
    preds, probs = _predict_batch(model, tensors)
    polarity["normalizer_bypassed_worst_case"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)

    # Background/ink presentation: A vs B should be handled by the polarity
    # normalizer (already measured above as full_pipeline_inverted_input --
    # flip_rate 0 there means A and B produce the SAME prediction). C adds a
    # synthetic paper-texture/lighting simulation on top of B.
    simulated = [_simulate_paper_background(img, seed=i) for i, img in enumerate(inverted)]
    tensors = [build_eval_transform()(img) for img in simulated]
    preds, probs = _predict_batch(model, tensors)
    background = {
        "note": "C is a SYNTHETIC simulation (lighting gradient + grain noise), not a real photograph.",
        "inverted_plus_synthetic_paper_simulation": _flip_stats(baseline_preds, preds, baseline_probs, probs, labels),
    }

    # Save a few representative before/after examples.
    _EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for i in range(min(3, len(items))):
        image, _, filename = items[i]
        stem = Path(filename).stem
        image.save(_EXAMPLES_DIR / f"{stem}_A_original_raw.png")
        build_eval_transform()(image)
        _tensor_to_image(build_eval_transform()(image)).save(_EXAMPLES_DIR / f"{stem}_A_original_preprocessed.png")
        inverted[i].save(_EXAMPLES_DIR / f"{stem}_B_inverted_raw.png")
        _tensor_to_image(build_eval_transform()(inverted[i])).save(_EXAMPLES_DIR / f"{stem}_B_inverted_preprocessed.png")
        simulated[i].save(_EXAMPLES_DIR / f"{stem}_C_synthetic_paper_raw.png")
        _tensor_to_image(build_eval_transform()(simulated[i])).save(_EXAMPLES_DIR / f"{stem}_C_synthetic_paper_preprocessed.png")

    return polarity, background


# ---------------------------------------------------------------------------
# 4/5. Brightness + contrast robustness
# ---------------------------------------------------------------------------


def _run_level_sweep(model, items: list, baseline: dict, adjust_fn, factors: tuple) -> dict:
    labels, baseline_preds, baseline_probs = baseline["labels"], baseline["preds"], baseline["pos_probs"]
    results = {}
    for factor in factors:
        variants = [adjust_fn(image, factor) for image, _, _ in items]
        tensors = [build_eval_transform()(img) for img in variants]
        preds, probs = _predict_batch(model, tensors)
        results[f"factor_{factor}"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)
    return results


# ---------------------------------------------------------------------------
# 6. Letterbox / fill fraction
# ---------------------------------------------------------------------------


def _run_letterbox_experiment(model, items: list, baseline: dict) -> dict:
    labels, baseline_preds, baseline_probs = baseline["labels"], baseline["preds"], baseline["pos_probs"]
    image_size = _image_size()
    results = {}
    for fill_fraction in (0.70, 0.85, 1.00):
        steps = [
            _maybe_invert,
            _normalize_polarity,
            _autocrop_to_content,
            _normalize_contrast,
            lambda img, f=fill_fraction: _letterbox_resize(img, image_size, fill_fraction=f),
        ]
        tensors = [_custom_pipeline(image, steps) for image, _, _ in items]
        preds, probs = _predict_batch(model, tensors)
        results[f"fill_fraction_{fill_fraction}"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)

        for i in range(min(2, len(items))):
            image, _, filename = items[i]
            stem = Path(filename).stem
            processed = _custom_pipeline(image, steps[:-1] + [lambda img, f=fill_fraction: _letterbox_resize(img, image_size, fill_fraction=f)])
            _tensor_to_image(processed).save(_EXAMPLES_DIR / f"{stem}_letterbox_fill_{fill_fraction}.png")

    return results


# ---------------------------------------------------------------------------
# 7. Cropping / framing
# ---------------------------------------------------------------------------


def _run_cropping_experiment(model, items: list, baseline: dict) -> dict:
    labels, baseline_preds, baseline_probs = baseline["labels"], baseline["preds"], baseline["pos_probs"]
    variants = {
        "extra_margin_30pct": lambda img: _pad_loose_framing(img, 0.3),
        "trim_right_bottom_5pct": lambda img: _trim_edges(img, 0.05),
        "trim_left_top_5pct": lambda img: _trim_edges_left_top(img, 0.05),
        "tighter_framing_5pct_all_sides": lambda img: _tighter_framing(img, 0.05),
    }
    results = {}
    for name, fn in variants.items():
        transformed = [fn(image) for image, _, _ in items]
        tensors = [build_eval_transform()(img) for img in transformed]
        preds, probs = _predict_batch(model, tensors)
        results[name] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)
    return results


# ---------------------------------------------------------------------------
# 8. Resolution
# ---------------------------------------------------------------------------


def _run_resolution_experiment(model, items: list, baseline: dict) -> dict:
    labels, baseline_preds, baseline_probs = baseline["labels"], baseline["preds"], baseline["pos_probs"]
    results = {}
    for scale in (0.5, 2.0):
        variants = [_resize_raw(image, scale) for image, _, _ in items]
        tensors = [build_eval_transform()(img) for img in variants]
        preds, probs = _predict_batch(model, tensors)
        results[f"scale_{scale}"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)
    return results


# ---------------------------------------------------------------------------
# 9/10/11/12/13. External dataset, image statistics, distribution shift, confidence
# ---------------------------------------------------------------------------


def _scan_external_images() -> list[tuple[Path, str]]:
    records = []
    if not _EXTERNAL_EVAL_ROOT.exists():
        return records
    for subdir in sorted(p for p in _EXTERNAL_EVAL_ROOT.iterdir() if p.is_dir()):
        for file_path in sorted(subdir.iterdir()):
            if file_path.suffix.lower() in _IMAGE_EXTENSIONS:
                records.append((file_path, subdir.name))
    return records


def _run_external_dataset_analysis(model) -> dict:
    external_files = _scan_external_images()
    n = len(external_files)
    if n == 0:
        return {
            "n_external_images": 0,
            "labels_available": False,
            "accuracy_calculated": False,
            "note": (
                "No genuine external validation has occurred yet -- data/external_eval/ "
                "currently contains no images (tooling is ready; see "
                "data/external_eval/README.md for the expected format). External accuracy "
                "was not calculated because no images -- and therefore no ground-truth "
                "labels -- were available."
            ),
            "per_image": [],
            "image_stats": None,
        }

    per_image, stats_records = [], []
    for file_path, subfolder in external_files:
        image = Image.open(file_path).convert("RGB")
        tensor = build_eval_transform()(image)
        with torch.no_grad():
            probs = torch.softmax(model(tensor.unsqueeze(0)), dim=1).squeeze(0)
        pred = int(torch.argmax(probs).item())
        pos_prob = float(probs[1].item())
        confidence = float(probs[pred].item())
        per_image.append(
            {
                "filename": file_path.name,
                "subfolder": subfolder,
                "predicted_label": pred,
                "positive_class_probability": pos_prob,
                "confidence": confidence,
            }
        )
        stats_records.append(_image_stats(image))

    return {
        "n_external_images": n,
        "labels_available": False,
        "accuracy_calculated": False,
        "note": "Unlabeled external images -- reporting predictions/probabilities/confidence only, never accuracy.",
        "per_image": per_image,
        "image_stats": _aggregate_stats(stats_records, ["width", "height", "aspect_ratio", "mean_brightness", "contrast_std", "content_fraction"]),
        "predicted_class_distribution": {
            "fraction_predicted_potential_dysgraphia": float(np.mean([r["predicted_label"] for r in per_image])),
        },
        "probability_distribution": {
            "mean": float(np.mean([r["positive_class_probability"] for r in per_image])),
            "median": float(np.median([r["positive_class_probability"] for r in per_image])),
            "std": float(np.std([r["positive_class_probability"] for r in per_image])),
        },
    }


def _confidence_buckets(confidences: list[float]) -> dict:
    arr = np.array(confidences)
    return {
        "high_confidence_ge_0.80": int((arr >= 0.80).sum()),
        "moderate_confidence_0.60_to_0.80": int(((arr >= 0.60) & (arr < 0.80)).sum()),
        "borderline_below_0.60": int((arr < 0.60).sum()),
        "mean_confidence": float(arr.mean()),
        "n": int(len(arr)),
    }


# ---------------------------------------------------------------------------
# Plots
# ---------------------------------------------------------------------------


def _plot_flip_rates(all_perturbations: dict, path: Path) -> None:
    labels = list(all_perturbations.keys())
    flip_rates = [all_perturbations[k]["flip_rate"] for k in labels]
    fig, ax = plt.subplots(figsize=(9, max(5, len(labels) * 0.35)))
    ax.barh(labels, flip_rates, color="#4C72B0")
    ax.set_xlabel("Prediction flip rate vs. baseline")
    ax.set_title("Phase 3: perturbation robustness (leakage-controlled model, test set)")
    ax.set_xlim(0, 1)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_probability_shift(all_perturbations: dict, path: Path) -> None:
    labels = list(all_perturbations.keys())
    shifts = [all_perturbations[k]["mean_abs_prob_delta"] for k in labels]
    fig, ax = plt.subplots(figsize=(9, max(5, len(labels) * 0.35)))
    ax.barh(labels, shifts, color="#DD8452")
    ax.set_xlabel("Mean absolute probability shift vs. baseline")
    ax.set_title("Phase 3: probability shift by perturbation")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_brightness_contrast(brightness: dict, contrast: dict, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for ax, results, title in ((axes[0], brightness, "Brightness"), (axes[1], contrast, "Contrast")):
        labels = list(results.keys())
        flip_rates = [results[k]["flip_rate"] for k in labels]
        acc = [results[k]["variant_accuracy"] for k in labels]
        x = np.arange(len(labels))
        ax.bar(x - 0.2, flip_rates, width=0.4, label="flip rate", color="#4C72B0")
        ax.bar(x + 0.2, acc, width=0.4, label="accuracy", color="#55A868")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=30, ha="right")
        ax.set_title(f"{title} robustness")
        ax.set_ylim(0, 1)
        ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_letterbox(letterbox: dict, path: Path) -> None:
    labels = list(letterbox.keys())
    flip_rates = [letterbox[k]["flip_rate"] for k in labels]
    acc = [letterbox[k]["variant_accuracy"] for k in labels]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.bar(x - 0.2, flip_rates, width=0.4, label="flip rate", color="#4C72B0")
    ax.bar(x + 0.2, acc, width=0.4, label="accuracy", color="#55A868")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=20, ha="right")
    ax.set_title("Letterbox fill-fraction sensitivity")
    ax.set_ylim(0, 1)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_distribution_comparison(dataset_probs: list[float], external_probs: list[float], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bins = np.linspace(0, 1, 21)
    ax.hist(dataset_probs, bins=bins, alpha=0.6, label="Dataset test", color="#4C72B0", density=True)
    ax.hist(external_probs, bins=bins, alpha=0.6, label="External", color="#DD8452", density=True)
    ax.set_xlabel("Positive-class (potential_dysgraphia) probability")
    ax.set_title("Prediction probability distribution: dataset test vs. external")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    if not _CHECKPOINT_PATH.exists():
        print(f"No leakage-controlled checkpoint found at {_CHECKPOINT_PATH}.", file=sys.stderr)
        sys.exit(1)

    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    _EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading leakage-controlled model (frozen, no retraining)...")
    model = build_model(str(_CHECKPOINT_PATH))
    model.eval()

    print("Loading leakage-controlled test split...")
    items = _load_test_images()
    print(f"  {len(items)} test images")

    print("=== 1. Baseline verification ===")
    baseline = _run_baseline(model, items)
    print(f"  accuracy={baseline['metrics']['accuracy']:.4f}  roc_auc={baseline['metrics']['roc_auc']:.4f}")
    print(f"  reproduces Phase 2 reported metrics: {baseline['reproduces_phase2_reported_metrics']}")
    if baseline["reproduces_phase2_reported_metrics"] is False:
        print("STOPPING: baseline does not reproduce Phase 2 reported metrics.", file=sys.stderr)
        sys.exit(1)

    print("=== 2. Website pipeline audit ===")
    sample_path = _resolve(load_dataset_config()[_DATASET_KEY]["processed_root"]) / "test"
    sample_path = next((sample_path / c) for c in sorted(p.name for p in sample_path.iterdir()))
    sample_path = next(sample_path.glob("*.jpg"))
    website_audit = _website_pipeline_audit(sample_path)
    print(f"  resolved checkpoint: {website_audit['resolved_checkpoint_filename']}")
    print(f"  live/offline preprocessing tensors identical: {website_audit['live_vs_offline_preprocessing_tensor_identical']}")

    print("=== 3. Polarity + background/ink presentation ===")
    polarity, background = _run_polarity_and_background_experiment(model, items, baseline)

    print("=== 4. Brightness robustness ===")
    brightness = _run_level_sweep(model, items, baseline, _adjust_brightness, (0.70, 1.00, 1.30))

    print("=== 5. Contrast robustness ===")
    contrast = _run_level_sweep(model, items, baseline, _adjust_contrast, (0.70, 1.00, 1.30))

    print("=== 6. Letterbox / fill fraction ===")
    letterbox = _run_letterbox_experiment(model, items, baseline)

    print("=== 7. Cropping / framing ===")
    cropping = _run_cropping_experiment(model, items, baseline)

    print("=== 8. Resolution ===")
    resolution = _run_resolution_experiment(model, items, baseline)

    print("=== 9-13. External dataset / distribution shift / confidence ===")
    external = _run_external_dataset_analysis(model)

    dataset_stats = [_image_stats(image) for image, _, _ in items]
    dataset_image_stats = _aggregate_stats(dataset_stats, ["width", "height", "aspect_ratio", "mean_brightness", "contrast_std", "content_fraction"])

    distribution_shift = {
        "dataset_test": {
            "mean_probability": float(np.mean(baseline["pos_probs"])),
            "median_probability": float(np.median(baseline["pos_probs"])),
            "std_probability": float(np.std(baseline["pos_probs"])),
            "fraction_predicted_potential_dysgraphia": float(np.mean(baseline["preds"])),
        },
        "external": (
            external["probability_distribution"] | external["predicted_class_distribution"]
            if external["n_external_images"] > 0
            else None
        ),
        "note": "External distribution is None if no external images were available -- not computed, not assumed.",
    }

    confidence_analysis = {
        "dataset_test": _confidence_buckets([r["confidence"] for r in baseline["per_image"]]),
        "external": (
            _confidence_buckets([r["confidence"] for r in external["per_image"]])
            if external["n_external_images"] > 0
            else None
        ),
    }

    print("Generating plots...")
    all_perturbations = {
        "polarity_full_pipeline_inverted": polarity["full_pipeline_inverted_input"],
        "polarity_normalizer_bypassed": polarity["normalizer_bypassed_worst_case"],
        "background_synthetic_paper": background["inverted_plus_synthetic_paper_simulation"],
        **{f"brightness_{k}": v for k, v in brightness.items()},
        **{f"contrast_{k}": v for k, v in contrast.items()},
        **{f"letterbox_{k}": v for k, v in letterbox.items()},
        **{f"crop_{k}": v for k, v in cropping.items()},
        **{f"resolution_{k}": v for k, v in resolution.items()},
    }
    _plot_flip_rates(all_perturbations, _RESULTS_DIR / "flip_rates.png")
    _plot_probability_shift(all_perturbations, _RESULTS_DIR / "probability_shift.png")
    _plot_brightness_contrast(brightness, contrast, _RESULTS_DIR / "brightness_contrast_robustness.png")
    _plot_letterbox(letterbox, _RESULTS_DIR / "letterbox_sensitivity.png")
    if external["n_external_images"] > 0:
        _plot_distribution_comparison(
            list(baseline["pos_probs"]),
            [r["positive_class_probability"] for r in external["per_image"]],
            _RESULTS_DIR / "distribution_comparison.png",
        )

    report = {
        "checkpoint_used": str(_CHECKPOINT_PATH.relative_to(_REPO_ROOT)),
        "baseline": {"metrics": baseline["metrics"], "per_image": baseline["per_image"],
                     "reproduces_phase2_reported_metrics": baseline["reproduces_phase2_reported_metrics"],
                     "max_metric_diff_vs_reported": baseline["max_metric_diff_vs_reported"]},
        "website_pipeline": website_audit,
        "polarity": polarity,
        "background_presentation": background,
        "brightness": brightness,
        "contrast": contrast,
        "letterbox": letterbox,
        "cropping": cropping,
        "resolution": resolution,
        "external_dataset": external,
        "dataset_test_image_stats": dataset_image_stats,
        "distribution_shift": distribution_shift,
        "confidence_analysis": confidence_analysis,
    }

    report_path = _RESULTS_DIR / "audit_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"\nFull report saved to {report_path}")
    print(f"Plots + preprocessed examples saved under {_RESULTS_DIR}")


if __name__ == "__main__":
    main()
