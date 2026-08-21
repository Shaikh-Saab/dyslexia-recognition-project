"""Phase 6, Step 6: evaluates every candidate checkpoint (A = frozen
leakage-controlled baseline, B/C/D/D+aug = Phase 6 variants) against the
external HELD-OUT subset only -- never the dev subset used to build Phase 6
training additions. Also runs a threshold diagnostic on the DEV subset only,
strictly separate from the held-out benchmark and never used to alter any
production threshold.

Every prediction uses the exact standard single full-page inference path
(ml.cnn.inference.predict_image / build_eval_transform) -- the same
representation used everywhere in production and in every prior phase's
evaluation. No region aggregation is used here at all, so there is no
possibility of an accidental max-aggregation artifact in this evaluation.

External folder labels remain uncertain (Phase 4's rule): this script never
reports "accuracy" against them as validated ground truth. It reports
descriptive group statistics, explicitly labeled "external held-out,
provisional labels, not clinically validated."

Run from backend/ with the venv active (after training all Phase 6 models):
    python -m ml.analysis.phase6_external_evaluation
"""

import csv
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from ml.cnn.inference import predict_image
from ml.cnn.model import build_model
from ml.config_loader import load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RESULTS_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"
_EXTERNAL_ROOT = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"

_MODELS = {
    "A_baseline": _REPO_ROOT / "models" / "cnn" / "handwriting_cnn_leakage_free_best.pt",
    "B_external_adapted": _REPO_ROOT / "models" / "cnn" / "phase6_model_b_external_adapted_best.pt",
    "C_linegroup": _REPO_ROOT / "models" / "cnn" / "phase6_model_c_linegroup_best.pt",
    "D_mixed": _REPO_ROOT / "models" / "cnn" / "phase6_model_d_mixed_best.pt",
    "D_augmented": _REPO_ROOT / "models" / "cnn" / "phase6_model_d_augmented_best.pt",
}


def _folder_for_class(class_label: str) -> str:
    return "normal" if class_label == "low_potential_dysgraphia" else "potential_dysgraphia"


def _load_split_subset(split_name: str) -> list[dict]:
    with open(_RESULTS_DIR / "split_manifest.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r["split"] == split_name]


def _evaluate_model_on_subset(checkpoint_path: Path, subset: list[dict]) -> list[dict]:
    checkpoint_str = str(checkpoint_path)
    records = []
    for row in subset:
        filename, class_label = row["filename"], row["class_label"]
        folder = _folder_for_class(class_label)
        path = _EXTERNAL_ROOT / folder / filename
        image_bytes = path.read_bytes()
        output = predict_image(image_bytes, checkpoint_path=checkpoint_str)
        records.append(
            {
                "filename": filename,
                "folder": folder,
                "predicted_class": output.predicted_class,
                "positive_class_probability": output.class_probabilities["potential_dysgraphia"],
                "confidence": output.confidence,
            }
        )
    return records


def _group_stats(records: list[dict], folder: str) -> dict:
    subset = [r for r in records if r["folder"] == folder]
    if not subset:
        return {"n": 0}
    probs = [r["positive_class_probability"] for r in subset]
    preds = [1 if r["predicted_class"] == "potential_dysgraphia" else 0 for r in subset]
    confidences = [r["confidence"] for r in subset]
    return {
        "n": len(subset),
        "percentage_predicted_potential_dysgraphia": float(np.mean(preds)) * 100,
        "mean_positive_class_probability": float(np.mean(probs)),
        "median_positive_class_probability": float(np.median(probs)),
        "mean_confidence": float(np.mean(confidences)),
        "median_confidence": float(np.median(confidences)),
        "confidence_histogram": {
            "high_ge_0.80": int(sum(1 for c in confidences if c >= 0.80)),
            "moderate_0.60_to_0.80": int(sum(1 for c in confidences if 0.60 <= c < 0.80)),
            "borderline_below_0.60": int(sum(1 for c in confidences if c < 0.60)),
        },
    }


def _threshold_diagnostic(records: list[dict], thresholds: list[float]) -> dict:
    """Dev-subset only. Purely descriptive -- never used to change any
    production threshold."""
    probs_by_folder = {
        "normal": [r["positive_class_probability"] for r in records if r["folder"] == "normal"],
        "potential_dysgraphia": [r["positive_class_probability"] for r in records if r["folder"] == "potential_dysgraphia"],
    }
    result = {}
    for threshold in thresholds:
        result[str(threshold)] = {
            folder: float(np.mean([p >= threshold for p in probs])) * 100 if probs else None
            for folder, probs in probs_by_folder.items()
        }
    return result


def main() -> None:
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    cfg = load_model_config()["phase6_domain_adaptation"]

    held_out = _load_split_subset("held_out")
    dev = _load_split_subset("dev")
    print(f"External held-out subset: {len(held_out)} images. Dev subset (diagnostic only): {len(dev)} images.")

    all_results = {}
    for model_name, checkpoint_path in _MODELS.items():
        if not checkpoint_path.exists():
            print(f"  SKIPPING {model_name}: checkpoint not found at {checkpoint_path}")
            continue
        print(f"=== Evaluating {model_name} on external held-out subset ===")
        held_out_records = _evaluate_model_on_subset(checkpoint_path, held_out)
        normal_stats = _group_stats(held_out_records, "normal")
        dysgraphia_stats = _group_stats(held_out_records, "potential_dysgraphia")
        print(f"  normal: {normal_stats['percentage_predicted_potential_dysgraphia']:.1f}% predicted positive, mean_prob={normal_stats['mean_positive_class_probability']:.3f}")
        print(f"  potential_dysgraphia: {dysgraphia_stats['percentage_predicted_potential_dysgraphia']:.1f}% predicted positive, mean_prob={dysgraphia_stats['mean_positive_class_probability']:.3f}")

        dev_records = _evaluate_model_on_subset(checkpoint_path, dev)
        threshold_diag = _threshold_diagnostic(dev_records, cfg["threshold_diagnostic_values"])

        all_results[model_name] = {
            "note": "External held-out results are descriptive group statistics based on provisional, unvalidated folder labels -- NOT clinical accuracy.",
            "checkpoint_used": str(checkpoint_path.relative_to(_REPO_ROOT)),
            "held_out_n": len(held_out_records),
            "held_out_normal_folder": normal_stats,
            "held_out_potential_dysgraphia_folder": dysgraphia_stats,
            "held_out_per_image": held_out_records,
            "dev_threshold_diagnostic_percent_predicted_positive_by_threshold": threshold_diag,
        }

    with open(_RESULTS_DIR / "external_held_out_results.json", "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)

    print(f"\nSaved to {_RESULTS_DIR / 'external_held_out_results.json'}")


if __name__ == "__main__":
    main()
