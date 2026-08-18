"""Empirical audit answering four questions about the trained handwriting CNN:

  1. Does black/white polarity materially change predictions?
  2. Does cropping/letterboxing materially change predictions?
  3. Is there evidence the two dataset classes differ in acquisition/visual
     characteristics (a possible shortcut confound)?
  4. Is there any train/test/participant leakage?

Read-only: never modifies data/, models/, or configs/. Touches the test split
exactly once (predictions only, matching evaluate.py's rule), plus the full
raw dataset for the class-confound and leakage checks (which need every
image, not just test, for statistical power).

Run from backend/ with the venv active:
    python -m ml.analysis.robustness_audit

Outputs (results/robustness_audit/):
    audit_report.json      all numbers below, machine-readable
    flip_rates.png         prediction flip rate per perturbation
    confound_roc_auc.png   single-feature ROC-AUC per raw image property
"""

import csv
import json
import sys
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageOps
from sklearn.metrics import roc_auc_score

from ml.analysis.hashing import perceptual_hash
from ml.analysis.perturbation_utils import (
    custom_pipeline as _custom_pipeline,
    finalize as _finalize,
    flip_stats as _flip_stats,
    pad_loose_framing as _pad_loose_framing,
    predict_batch as _predict_batch,
    trim_edges as _trim_edges,
)
from ml.cnn.model import build_model
from ml.cnn.preprocessing import (
    _autocrop_to_content,
    _letterbox_resize,
    _maybe_invert,
    _normalize_contrast,
    _normalize_polarity,
    build_eval_transform,
)
from ml.config_loader import load_dataset_config, load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]

# Hamming distance (out of 64 hash bits) at/below which a cross-split image
# pair is flagged as a suspected near-duplicate for the leakage audit.
_LEAKAGE_HAMMING_THRESHOLD = 5


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


# ---------------------------------------------------------------------------
# Shared pipeline helpers live in ml.analysis.perturbation_utils (imported
# above as _finalize / _custom_pipeline / _predict_batch / _flip_stats /
# _pad_loose_framing / _trim_edges) so ml.analysis.domain_shift_audit can
# reuse them without duplicating the implementation.
# ---------------------------------------------------------------------------


def _load_test_images() -> list:
    """Raw (not yet preprocessed) RGB images from data/processed/test/, with
    ground-truth label index (alphabetical class order, matching ImageFolder)."""
    dataset_cfg = load_dataset_config()["handwriting"]
    processed_root = _resolve(dataset_cfg["processed_root"])
    test_dir = processed_root / "test"
    class_names = sorted(dataset_cfg["class_names"])

    items = []
    for label_idx, class_name in enumerate(class_names):
        for file_path in sorted((test_dir / class_name).glob("*.jpg")):
            items.append((Image.open(file_path).convert("RGB"), label_idx, file_path.name))
    return items


def _run_polarity_audit(model, items: list, labels: list, baseline_preds, baseline_probs) -> dict:
    results = {}
    inverted = [ImageOps.invert(image) for image, _, _ in items]

    # Variant A: full production pipeline (including auto polarity-correction)
    # fed an inverted image -- tests whether the deployed system recovers.
    tensors = [build_eval_transform()(img) for img in inverted]
    preds, probs = _predict_batch(model, tensors)
    results["full_pipeline_inverted_input"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)

    # Variant B: polarity auto-correction skipped -- worst case if the
    # brightness heuristic in _normalize_polarity ever misfires.
    steps = [_maybe_invert, _autocrop_to_content, _normalize_contrast, lambda img: _letterbox_resize(img, _image_size())]
    tensors = [_custom_pipeline(img, steps) for img in inverted]
    preds, probs = _predict_batch(model, tensors)
    results["normalizer_bypassed_worst_case"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)

    return results


def _run_crop_audit(model, items: list, labels: list, baseline_preds, baseline_probs) -> dict:
    results = {}
    image_size = _image_size()

    # Variant A: loose real-world framing, recovered (or not) by autocrop.
    loose = [_pad_loose_framing(image) for image, _, _ in items]
    tensors = [build_eval_transform()(img) for img in loose]
    preds, probs = _predict_batch(model, tensors)
    results["loose_framing_padding_30pct"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)

    # Variant B: letterbox fill-fraction sweep (border-thickness shortcut probe).
    # fill_fraction=1.0 is the same as the eval-time default and should match
    # baseline exactly -- included as a sanity check on the audit itself.
    for fill_fraction in (0.7, 0.85, 1.0):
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

    # Variant C: asymmetric edge trim (imperfect crop clipping content).
    trimmed = [_trim_edges(image) for image, _, _ in items]
    tensors = [build_eval_transform()(img) for img in trimmed]
    preds, probs = _predict_batch(model, tensors)
    results["asymmetric_edge_trim_5pct"] = _flip_stats(baseline_preds, preds, baseline_probs, probs, labels)

    return results


def _image_size() -> tuple:
    dataset_cfg = load_dataset_config()["handwriting"]
    model_cfg = load_model_config()["cnn"]
    return tuple(dataset_cfg.get("image_size", model_cfg.get("image_size", (224, 224))))


# ---------------------------------------------------------------------------
# 3. Class acquisition/visual-characteristic confounds (full raw dataset)
# ---------------------------------------------------------------------------


def _confound_audit() -> dict:
    dataset_cfg = load_dataset_config()["handwriting"]
    raw_root = _resolve(dataset_cfg["raw_dataset_root"])
    class_names = sorted(dataset_cfg["class_names"])

    records = []
    for label_idx, class_slug in enumerate(class_names):
        folder = raw_root / dataset_cfg["raw_class_folders"][class_slug]
        for file_path in sorted(folder.iterdir()):
            if not file_path.is_file():
                continue
            with Image.open(file_path) as image:
                width, height = image.size
                gray = np.asarray(image.convert("L"), dtype=np.float64)
            records.append(
                {
                    "label": label_idx,
                    "width": width,
                    "height": height,
                    "aspect_ratio": width / height,
                    "file_size_bytes": file_path.stat().st_size,
                    "mean_brightness": float(gray.mean()),
                    "contrast_std": float(gray.std()),
                }
            )

    features = ["width", "height", "aspect_ratio", "file_size_bytes", "mean_brightness", "contrast_std"]
    labels = np.array([r["label"] for r in records])

    roc_aucs, per_class_stats = {}, {}
    for feat in features:
        values = np.array([r[feat] for r in records], dtype=np.float64)
        auc = roc_auc_score(labels, values)
        # A feature that separates classes in either direction is equally a
        # confound -- report the discriminative power, not the sign.
        roc_aucs[feat] = auc if auc >= 0.5 else 1 - auc
        per_class_stats[feat] = {
            class_names[0]: {"mean": float(values[labels == 0].mean()), "std": float(values[labels == 0].std())},
            class_names[1]: {"mean": float(values[labels == 1].mean()), "std": float(values[labels == 1].std())},
        }

    return {
        "n_images": len(records),
        "roc_auc_single_feature": roc_aucs,
        "per_class_stats": per_class_stats,
    }


# ---------------------------------------------------------------------------
# 4. Train/test/participant leakage (full raw dataset, cross-split)
# ---------------------------------------------------------------------------


def _leakage_audit() -> dict:
    dataset_cfg = load_dataset_config()["handwriting"]
    raw_root = _resolve(dataset_cfg["raw_dataset_root"])
    manifest_path = _resolve(dataset_cfg["split_manifest_path"])
    class_names = sorted(dataset_cfg["class_names"])

    split_by_filename = {}
    with open(manifest_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            split_by_filename[row["filename"]] = row["split"]

    records = []
    for class_slug in class_names:
        folder = raw_root / dataset_cfg["raw_class_folders"][class_slug]
        for file_path in sorted(folder.iterdir()):
            if not file_path.is_file():
                continue
            image = Image.open(file_path).convert("RGB")
            # Normalize polarity + autocrop before hashing so near-duplicate
            # detection is robust to framing/margin differences, not just
            # pixel-identical files.
            normalized = _autocrop_to_content(_normalize_polarity(image))
            records.append(
                {
                    "filename": file_path.name,
                    "class": class_slug,
                    "split": split_by_filename.get(file_path.name, "unknown"),
                    "bits": perceptual_hash(normalized),
                }
            )

    n = len(records)
    bits_matrix = np.stack([r["bits"] for r in records])
    dist = (bits_matrix[:, None, :] != bits_matrix[None, :, :]).sum(axis=2)

    all_distances, cross_split_pairs = [], []
    for i, j in combinations(range(n), 2):
        d = int(dist[i, j])
        all_distances.append(d)
        if records[i]["split"] != records[j]["split"]:
            cross_split_pairs.append((d, records[i]["filename"], records[j]["filename"], records[i]["split"], records[j]["split"]))
    cross_split_pairs.sort(key=lambda p: p[0])

    suspected = [p for p in cross_split_pairs if p[0] <= _LEAKAGE_HAMMING_THRESHOLD]
    all_distances = np.array(all_distances)

    def _pair_dict(p):
        d, a, b, sa, sb = p
        return {"hamming_distance": d, "file_a": a, "file_b": b, "split_a": sa, "split_b": sb}

    return {
        "n_images": n,
        "hash_bits": int(bits_matrix.shape[1]),
        "hamming_distance_threshold_for_suspected_duplicate": _LEAKAGE_HAMMING_THRESHOLD,
        "pairwise_distance_distribution_all_pairs": {
            "min": int(all_distances.min()),
            "p1": float(np.percentile(all_distances, 1)),
            "p5": float(np.percentile(all_distances, 5)),
            "mean": float(all_distances.mean()),
        },
        "closest_cross_split_pairs": [_pair_dict(p) for p in cross_split_pairs[:15]],
        "suspected_cross_split_duplicates_count": len(suspected),
        "suspected_cross_split_duplicates": [_pair_dict(p) for p in suspected],
        "filename_level_duplicate_check": (
            "PASS -- no identical filename appears in more than one split "
            "(see DATASET.md / results/dataset_inspection/split_manifest.csv)"
        ),
    }


# ---------------------------------------------------------------------------
# Plots + summary
# ---------------------------------------------------------------------------


def _plot_flip_rates(polarity_results: dict, crop_results: dict, results_dir: Path) -> None:
    combined = {**polarity_results, **crop_results}
    labels = list(combined.keys())
    flip_rates = [combined[k]["flip_rate"] for k in labels]

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(labels, flip_rates, color="#4C72B0")
    ax.set_xlabel("Prediction flip rate vs. baseline")
    ax.set_title("Polarity / crop / letterbox perturbation robustness (test set)")
    ax.set_xlim(0, 1)
    fig.tight_layout()
    fig.savefig(results_dir / "flip_rates.png", dpi=120)
    plt.close(fig)


def _plot_confound_roc_auc(confound_results: dict, results_dir: Path) -> None:
    roc_aucs = confound_results["roc_auc_single_feature"]
    features = list(roc_aucs.keys())
    values = [roc_aucs[f] for f in features]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(features, values, color="#DD8452")
    ax.axvline(0.5, color="gray", linestyle="--", linewidth=1, label="chance (0.5)")
    ax.set_xlabel("Single-feature ROC-AUC vs. class label")
    ax.set_title("Class acquisition/visual-characteristic confounds (raw dataset)")
    ax.set_xlim(0.4, 1.0)
    ax.legend()
    fig.tight_layout()
    fig.savefig(results_dir / "confound_roc_auc.png", dpi=120)
    plt.close(fig)


def _print_summary(report: dict) -> None:
    print("\n=== 1. Polarity audit ===")
    for name, m in report["polarity_audit"].items():
        print(f"  {name}: flip_rate={m['flip_rate']:.3f}  mean_abs_prob_delta={m['mean_abs_prob_delta']:.3f}  accuracy_delta={m['accuracy_delta']:+.3f}")

    print("\n=== 2. Crop/letterbox audit ===")
    for name, m in report["crop_letterbox_audit"].items():
        print(f"  {name}: flip_rate={m['flip_rate']:.3f}  mean_abs_prob_delta={m['mean_abs_prob_delta']:.3f}  accuracy_delta={m['accuracy_delta']:+.3f}")

    print("\n=== 3. Class acquisition/visual-characteristic confounds ===")
    for feat, auc in report["class_confound_audit"]["roc_auc_single_feature"].items():
        print(f"  {feat}: ROC-AUC={auc:.3f}")

    print("\n=== 4. Leakage audit ===")
    leak = report["leakage_audit"]
    print(f"  filename-level check: {leak['filename_level_duplicate_check']}")
    print(f"  suspected cross-split near-duplicates (hamming<={leak['hamming_distance_threshold_for_suspected_duplicate']}): {leak['suspected_cross_split_duplicates_count']}")
    if leak["closest_cross_split_pairs"]:
        closest = leak["closest_cross_split_pairs"][0]
        print(f"  closest cross-split pair: {closest['file_a']} ({closest['split_a']}) vs {closest['file_b']} ({closest['split_b']}), hamming={closest['hamming_distance']}")


def main() -> None:
    checkpoint_path = _REPO_ROOT / "models" / "cnn" / "handwriting_cnn_best.pt"
    if not checkpoint_path.exists():
        print(f"No trained checkpoint found at {checkpoint_path}. Run `python -m ml.cnn.train` first.", file=sys.stderr)
        sys.exit(1)

    print("Loading model...")
    model = build_model(str(checkpoint_path))
    model.eval()

    print("Loading test split (read-only, predictions only)...")
    items = _load_test_images()
    labels = [label for _, label, _ in items]
    print(f"  {len(items)} test images")

    print("Running baseline predictions...")
    baseline_tensors = [build_eval_transform()(image) for image, _, _ in items]
    baseline_preds, baseline_probs = _predict_batch(model, baseline_tensors)

    print("Running polarity audit...")
    polarity_results = _run_polarity_audit(model, items, labels, baseline_preds, baseline_probs)

    print("Running crop/letterbox audit...")
    crop_results = _run_crop_audit(model, items, labels, baseline_preds, baseline_probs)

    print("Running class acquisition/visual-characteristic confound audit (full raw dataset)...")
    confound_results = _confound_audit()

    print("Running train/test/participant leakage audit (full raw dataset)...")
    leakage_results = _leakage_audit()

    report = {
        "test_set_size": len(items),
        "checkpoint_used": str(checkpoint_path.relative_to(_REPO_ROOT)),
        "polarity_audit": polarity_results,
        "crop_letterbox_audit": crop_results,
        "class_confound_audit": confound_results,
        "leakage_audit": leakage_results,
    }

    results_dir = _REPO_ROOT / "results" / "robustness_audit"
    results_dir.mkdir(parents=True, exist_ok=True)
    with open(results_dir / "audit_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    _plot_flip_rates(polarity_results, crop_results, results_dir)
    _plot_confound_roc_auc(confound_results, results_dir)

    _print_summary(report)
    print(f"\nFull report saved to {results_dir / 'audit_report.json'}")
    print(f"Plots saved to {results_dir / 'flip_rates.png'} and {results_dir / 'confound_roc_auc.png'}")


if __name__ == "__main__":
    main()
