"""Phase 6, Step 7: assembles model_comparison.csv and the mandatory
causal-attribution check (if Model C/D appears better, why?) from the
outputs of ml.cnn.evaluate (internal, per dataset_key) and
ml.analysis.phase6_external_evaluation (external held-out).

Run from backend/ with the venv active (after training + both evaluation
scripts have produced their outputs):
    python -m ml.analysis.phase6_model_comparison
"""

import csv
import json
from itertools import combinations
from pathlib import Path

from ml.analysis.hashing import hamming_distance, perceptual_hash
from PIL import Image

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RESULTS_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"

_MODEL_INTERNAL_RESULTS = {
    "A_baseline": _REPO_ROOT / "results" / "leakage_free_evaluation" / "test_metrics.json",
    "B_external_adapted": _RESULTS_DIR / "model_b_external_adapted" / "test_metrics.json",
    "C_linegroup": _RESULTS_DIR / "model_c_linegroup" / "test_metrics.json",
    "D_mixed": _RESULTS_DIR / "model_d_mixed" / "test_metrics.json",
    "D_augmented": _RESULTS_DIR / "model_d_augmented" / "test_metrics.json",
}

_MODEL_COMPOSITIONS = {
    "B_external_adapted": _RESULTS_DIR / "model_b_external_adapted" / "training_set_composition.json",
    "C_linegroup": _RESULTS_DIR / "model_c_linegroup" / "training_set_composition.json",
    "D_mixed": _RESULTS_DIR / "model_d_mixed" / "training_set_composition.json",
    "D_augmented": _RESULTS_DIR / "model_d_augmented" / "training_set_composition.json",
}


def _load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _build_comparison_rows(internal: dict, external: dict) -> list[dict]:
    rows = []
    for model_name in _MODEL_INTERNAL_RESULTS:
        internal_metrics = internal.get(model_name) or {}
        external_metrics = (external or {}).get(model_name) or {}
        normal_stats = external_metrics.get("held_out_normal_folder", {})
        dysg_stats = external_metrics.get("held_out_potential_dysgraphia_folder", {})
        rows.append(
            {
                "model": model_name,
                "internal_accuracy": internal_metrics.get("accuracy"),
                "internal_precision": internal_metrics.get("precision"),
                "internal_recall": internal_metrics.get("recall"),
                "internal_f1": internal_metrics.get("f1_score"),
                "internal_roc_auc": internal_metrics.get("roc_auc"),
                "external_heldout_normal_pct_positive": normal_stats.get("percentage_predicted_potential_dysgraphia"),
                "external_heldout_normal_mean_prob": normal_stats.get("mean_positive_class_probability"),
                "external_heldout_dysgraphia_pct_positive": dysg_stats.get("percentage_predicted_potential_dysgraphia"),
                "external_heldout_dysgraphia_mean_prob": dysg_stats.get("mean_positive_class_probability"),
            }
        )
    return rows


def _detect_near_duplicate_crops(composition_path: Path, processed_root: Path, class_names: list[str]) -> dict:
    """Perceptual-hash pass over generated crop files within each source
    group, flagging near-identical crops that inflate training file count
    without adding information (causal-attribution factor 'd')."""
    composition = _load_json(composition_path)
    if composition is None or composition["n_external_line_group_crop_files_added"] == 0:
        return {"applicable": False}

    crop_files = []
    for class_name in class_names:
        class_dir = processed_root / "train" / class_name
        if class_dir.exists():
            crop_files.extend(f for f in class_dir.glob("ext_*_crop*.jpg"))

    hashes = {}
    for f in crop_files:
        img = Image.open(f).convert("RGB")
        hashes[f.name] = perceptual_hash(img)

    near_dup_pairs = 0
    names = list(hashes.keys())
    for a, b in combinations(names, 2):
        if hamming_distance(hashes[a], hashes[b]) <= 5:
            near_dup_pairs += 1

    return {
        "applicable": True,
        "n_crop_files_checked": len(crop_files),
        "n_near_duplicate_pairs_hamming_le_5": near_dup_pairs,
        "note": "Near-duplicate crops (very low Hamming distance) add training file count without adding independent information.",
    }


def main() -> None:
    internal = {name: (_load_json(path) or {}) for name, path in _MODEL_INTERNAL_RESULTS.items()}
    external = _load_json(_RESULTS_DIR / "external_held_out_results.json")

    rows = _build_comparison_rows(internal, external)
    with open(_RESULTS_DIR / "model_comparison.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print("=== Model comparison ===")
    for row in rows:
        print(f"  {row['model']}: internal_acc={row['internal_accuracy']} ext_normal_pos%={row['external_heldout_normal_pct_positive']} ext_dysg_pos%={row['external_heldout_dysgraphia_pct_positive']}")

    baseline_acc = rows[0]["internal_accuracy"]
    causal_attribution = {}
    for model_name in ("C_linegroup", "D_mixed", "D_augmented"):
        row = next(r for r in rows if r["model"] == model_name)
        composition_path = _MODEL_COMPOSITIONS[model_name]
        composition = _load_json(composition_path)
        dataset_key = f"handwriting_phase6_{model_name.split('_')[0].lower()}" if model_name != "D_augmented" else "handwriting_phase6_d_augmented"
        from ml.config_loader import load_dataset_config

        dataset_cfg = load_dataset_config()[dataset_key]
        processed_root = (_REPO_ROOT / "configs" / dataset_cfg["processed_root"]).resolve()
        near_dup_check = _detect_near_duplicate_crops(composition_path, processed_root, dataset_cfg["class_names"])

        improved = row["internal_accuracy"] is not None and baseline_acc is not None and row["internal_accuracy"] > baseline_acc
        causal_attribution[model_name] = {
            "internal_accuracy_vs_baseline": {"model": row["internal_accuracy"], "baseline": baseline_acc, "improved": improved},
            "b_class_balance_check": composition.get("class_counts_by_external_source_group") if composition else None,
            "d_duplicate_crop_check": near_dup_check,
            "note": "See PHASE6_DOMAIN_ADAPTATION_REPORT.md for the full (a)-(e) causal-attribution discussion using these measurements plus representation_consistency.json and external_held_out_results.json.",
        }

    with open(_RESULTS_DIR / "causal_attribution_check.json", "w", encoding="utf-8") as f:
        json.dump(causal_attribution, f, indent=2)

    print(f"\nSaved model_comparison.csv and causal_attribution_check.json to {_RESULTS_DIR}")


if __name__ == "__main__":
    main()
