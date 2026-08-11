"""Builds a stratified, reproducible train/val/test split of the raw Dysgraphia
Handwriting Dataset and materializes it under data/processed/.

Never touches data/raw/ — files are copied, never moved/renamed/deleted there.

Participant-level splitting was requested by the project spec, but
ml/data_prep/inspect_dataset.py determined that participant IDs are NOT
recoverable from this dataset (sequential per-class filenames only, no
metadata). Per that finding, this script performs a stratified IMAGE-LEVEL
split instead — see DATASET.md for the documented limitation.

data/processed/ is a derived artifact: re-running this script wipes and
regenerates it from data/raw/ + the configured seed, so it is always safe to
delete and rebuild.

Run from backend/ with the venv active:
    python -m ml.data_prep.split_dataset
"""

import csv
import shutil
import sys
from pathlib import Path

from sklearn.model_selection import train_test_split

from ml.config_loader import load_dataset_config

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _collect_files(raw_root: Path, class_folders: dict[str, str]) -> list[tuple[Path, str]]:
    """Returns a list of (file_path, class_slug) pairs."""
    items = []
    for class_slug, folder_name in class_folders.items():
        folder = raw_root / folder_name
        if not folder.exists():
            print(f"ERROR: expected class folder not found: {folder}", file=sys.stderr)
            sys.exit(1)
        for file_path in sorted(folder.iterdir()):
            if file_path.is_file():
                items.append((file_path, class_slug))
    return items


def _stratified_three_way_split(
    items: list[tuple[Path, str]],
    train_ratio: float,
    val_ratio: float,
    test_ratio: float,
    seed: int,
) -> dict[str, list[tuple[Path, str]]]:
    assert abs(train_ratio + val_ratio + test_ratio - 1.0) < 1e-6, "split ratios must sum to 1.0"

    labels = [label for _, label in items]
    train_items, holdout_items = train_test_split(
        items, train_size=train_ratio, stratify=labels, random_state=seed
    )

    holdout_labels = [label for _, label in holdout_items]
    # val:test ratio within the holdout portion
    val_fraction_of_holdout = val_ratio / (val_ratio + test_ratio)
    val_items, test_items = train_test_split(
        holdout_items, train_size=val_fraction_of_holdout, stratify=holdout_labels, random_state=seed
    )

    return {"train": train_items, "val": val_items, "test": test_items}


def _clear_and_prepare_processed_dirs(processed_root: Path, class_names: list[str]) -> None:
    for split_name in ("train", "val", "test"):
        split_dir = processed_root / split_name
        if split_dir.exists():
            shutil.rmtree(split_dir)
        for class_name in class_names:
            (split_dir / class_name).mkdir(parents=True, exist_ok=True)


def _copy_split(split_assignments: dict[str, list[tuple[Path, str]]], processed_root: Path) -> list[dict]:
    manifest_rows = []
    for split_name, items in split_assignments.items():
        for src_path, class_slug in items:
            dest_path = processed_root / split_name / class_slug / src_path.name
            shutil.copy2(src_path, dest_path)  # copy, never move -- data/raw/ stays untouched
            manifest_rows.append(
                {
                    "participant_id": "",  # not determinable -- see DATASET.md
                    "filename": src_path.name,
                    "original_path": str(src_path.relative_to(_REPO_ROOT)),
                    "processed_path": str(dest_path.relative_to(_REPO_ROOT)),
                    "class_label": class_slug,
                    "split": split_name,
                }
            )
    return manifest_rows


def _write_manifest(rows: list[dict], manifest_path: Path) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["participant_id", "filename", "original_path", "processed_path", "class_label", "split"]
        )
        writer.writeheader()
        writer.writerows(rows)


def _print_verification(rows: list[dict]) -> None:
    from collections import Counter

    counts = Counter((r["split"], r["class_label"]) for r in rows)
    splits = ["train", "val", "test"]
    classes = sorted({r["class_label"] for r in rows})

    total = len(rows)
    print(f"\nTotal images placed: {total}")
    header = f"{'split':<8}" + "".join(f"{c:>28}" for c in classes) + f"{'total':>10}"
    print(header)
    for split_name in splits:
        split_total = sum(counts[(split_name, c)] for c in classes)
        row = f"{split_name:<8}" + "".join(f"{counts[(split_name, c)]:>28}" for c in classes)
        row += f"{split_total:>10}  ({split_total / total:.1%})"
        print(row)

    # Leakage check: every (filename, class_label) should appear in exactly one split.
    seen = {}
    leaks = []
    for r in rows:
        key = (r["class_label"], r["filename"])
        if key in seen and seen[key] != r["split"]:
            leaks.append(key)
        seen[key] = r["split"]
    print(f"\nLeakage check (same file in >1 split): {'FAIL - ' + str(leaks) if leaks else 'PASS, no leakage'}")


def main() -> None:
    cfg = load_dataset_config()["handwriting"]

    raw_root = _resolve(cfg["raw_dataset_root"])
    processed_root = _resolve(cfg["processed_root"])
    class_names = cfg["class_names"]
    ratios = cfg["split_ratios"]
    seed = cfg["split_seed"]

    print(f"Raw dataset root:       {raw_root}")
    print(f"Processed dataset root: {processed_root}")
    print(f"Split ratios: {ratios}   seed={seed}")
    print("Participant-level split requested but NOT possible for this dataset "
          "(see DATASET.md) -- using stratified image-level split.\n")

    items = _collect_files(raw_root, cfg["raw_class_folders"])
    print(f"Found {len(items)} source images across {len(cfg['raw_class_folders'])} classes.")

    split_assignments = _stratified_three_way_split(
        items, ratios["train"], ratios["val"], ratios["test"], seed
    )

    _clear_and_prepare_processed_dirs(processed_root, class_names)
    manifest_rows = _copy_split(split_assignments, processed_root)

    manifest_path = _resolve(cfg["split_manifest_path"])
    _write_manifest(manifest_rows, manifest_path)

    _print_verification(manifest_rows)
    print(f"\nSplit manifest saved to {manifest_path}")
    print(f"Processed dataset materialized at {processed_root}")
    print("\nOriginal files under data/raw/ were not modified, moved, or deleted (copy-only).")


if __name__ == "__main__":
    main()
