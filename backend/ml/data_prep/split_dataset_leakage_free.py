"""Builds a leakage-controlled, group-aware train/val/test split of the raw
Dysgraphia Handwriting Dataset and materializes it under
data/processed_leakage_free/.

Unlike ml/data_prep/split_dataset.py (image-level random split), this script
assigns whole duplicate/near-duplicate groups (see
ml/data_prep/build_leakage_groups.py) to a single split atomically, so no
visually-confirmed near-identical handwriting sample can cross a split
boundary. Participant-level metadata is not available for this dataset (see
DATASET.md) -- visual near-duplicate grouping is used as a conservative proxy,
not as proof of true participant-level independence.

Never touches data/raw/ (copy-only) or the original
results/dataset_inspection/split_manifest.csv (preserved for reproducibility
of the original, potentially-leaky evaluation).

Run from backend/ with the venv active:
    python -m ml.data_prep.split_dataset_leakage_free
"""

import csv
import shutil
import sys
from pathlib import Path

from ml.config_loader import load_dataset_config
from ml.data_prep.build_leakage_groups import build_groups
from ml.data_prep.group_split import group_stratified_split, summarize_split, verify_no_cross_split_leakage

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _clear_and_prepare_processed_dirs(processed_root: Path, class_names: list[str]) -> None:
    for split_name in ("train", "val", "test"):
        split_dir = processed_root / split_name
        if split_dir.exists():
            shutil.rmtree(split_dir)
        for class_name in class_names:
            (split_dir / class_name).mkdir(parents=True, exist_ok=True)


def main() -> None:
    cfg = load_dataset_config()["handwriting_leakage_free"]

    raw_root = _resolve(cfg["raw_dataset_root"])
    processed_root = _resolve(cfg["processed_root"])
    class_names = cfg["class_names"]
    ratios = cfg["split_ratios"]
    seed = cfg["split_seed"]

    print(f"Raw dataset root:       {raw_root}")
    print(f"Processed dataset root: {processed_root}")
    print(f"Target split ratios: {ratios}   seed={seed}")
    print("Participant-level metadata unavailable for this dataset (see DATASET.md) -- "
          "visual near-duplicate grouping used as a conservative proxy (see "
          "ml/data_prep/build_leakage_groups.py).\n")

    groups_report = build_groups()
    groups = groups_report["groups"]
    filename_to_group = groups_report["filename_to_group"]
    filename_to_path: dict[str, Path] = {}
    filename_to_class: dict[str, str] = {}
    for class_slug, folder_name in cfg["raw_class_folders"].items():
        for file_path in sorted((raw_root / folder_name).iterdir()):
            if file_path.is_file():
                filename_to_path[file_path.name] = file_path
                filename_to_class[file_path.name] = class_slug

    items = [
        (filename, filename_to_class[filename], filename_to_group[filename])
        for filename in filename_to_path
    ]
    print(f"Found {len(items)} source images across {len(cfg['raw_class_folders'])} classes, "
          f"grouped into {groups_report['n_groups']} groups "
          f"({groups_report['n_confirmed_duplicate_groups']} confirmed duplicate groups covering "
          f"{groups_report['n_images_in_confirmed_groups']} images).")

    assignment = group_stratified_split(items, ratios, seed)

    _clear_and_prepare_processed_dirs(processed_root, class_names)
    manifest_rows = []
    for split_name, members in assignment.items():
        for filename, class_slug, group_id in members:
            src_path = filename_to_path[filename]
            dest_path = processed_root / split_name / class_slug / filename
            shutil.copy2(src_path, dest_path)
            manifest_rows.append(
                {
                    "participant_id": "",
                    "filename": filename,
                    "original_path": str(src_path.relative_to(_REPO_ROOT)),
                    "processed_path": str(dest_path.relative_to(_REPO_ROOT)),
                    "class_label": class_slug,
                    "split": split_name,
                    "group_id": group_id,
                    "group_category": groups[group_id]["category"],
                }
            )

    manifest_path = _resolve(cfg["split_manifest_path"])
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "participant_id", "filename", "original_path", "processed_path",
                "class_label", "split", "group_id", "group_category",
            ],
        )
        writer.writeheader()
        writer.writerows(manifest_rows)

    summary = summarize_split(assignment)
    print(f"\nTotal images placed: {len(manifest_rows)}")
    header = f"{'split':<8}" + "".join(f"{c:>28}" for c in sorted({r['class_label'] for r in manifest_rows})) + f"{'total':>10}"
    print(header)
    for split_name in ("train", "val", "test"):
        s = summary[split_name]
        row = f"{split_name:<8}"
        for cls in sorted({r["class_label"] for r in manifest_rows}):
            row += f"{s['class_counts'].get(cls, 0):>28}"
        row += f"{s['count']:>10}  ({s['percentage']:.1f}%)"
        print(row)

    verification = verify_no_cross_split_leakage(manifest_rows, groups)
    print("\n=== Leakage verification (leakage-controlled split) ===")
    print(f"Exact duplicate violations: {verification['exact_duplicate_violations']}")
    print(f"Confirmed duplicate-group violations: {verification['confirmed_duplicate_group_violations']}")
    print(f"Known near-duplicate-group violations: {verification['near_duplicate_group_violations']}")

    total_violations = (
        verification["exact_duplicate_violations"]
        + verification["confirmed_duplicate_group_violations"]
        + verification["near_duplicate_group_violations"]
    )
    if total_violations > 0:
        print("\nSTOPPING: leakage verification failed. Offending groups:", verification["offending_groups"], file=sys.stderr)
        sys.exit(1)

    print(f"\nSplit manifest saved to {manifest_path}")
    print(f"Processed dataset materialized at {processed_root}")
    print("Original files under data/raw/ were not modified, moved, or deleted (copy-only).")

    import json

    results_dir = _REPO_ROOT / "results" / "leakage_free_evaluation"
    results_dir.mkdir(parents=True, exist_ok=True)
    split_summary = {
        "seed": seed,
        "target_ratios": ratios,
        "actual_split": summary,
        "n_groups_total": groups_report["n_groups"],
        "n_confirmed_duplicate_groups": groups_report["n_confirmed_duplicate_groups"],
        "n_images_in_confirmed_groups": groups_report["n_images_in_confirmed_groups"],
        "n_singletons": groups_report["n_singletons"],
        "leakage_verification": verification,
        "grouping_method": (
            "Participant-level metadata was unavailable; visual near-duplicate grouping "
            "was therefore used as a conservative proxy. See "
            "ml/data_prep/build_leakage_groups.py module docstring for the full method."
        ),
    }
    with open(results_dir / "split_summary.json", "w", encoding="utf-8") as f:
        json.dump(split_summary, f, indent=2)
    print(f"Split summary saved to {results_dir / 'split_summary.json'}")

    verification_report_path = _REPO_ROOT / "results" / "leakage_audit" / "leakage_verification_report.json"
    with open(verification_report_path, "w", encoding="utf-8") as f:
        json.dump(verification, f, indent=2)
    print(f"Leakage verification report saved to {verification_report_path}")


if __name__ == "__main__":
    main()
