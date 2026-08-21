"""Phase 6, Step 1 (+ 1b): audits the 60 external images, builds
leakage-free groups, splits them into a development subset (used to derive
Phase 6 training-set additions) and a held-out subset (used only for final
evaluation in ml.analysis.phase6_external_evaluation -- never for
training/tuning), and measures representation-consistency statistics across
four populations.

Reuses Phase 2's group_split module (identical algorithm/verification used
for the original leakage-controlled train/val/test split), Phase 4's
external-image audit constants, and Phase 5's content-scale utilities --
nothing here reimplements that logic.

Run from backend/ with the venv active:
    python -m ml.data_prep.build_phase6_external_split
"""

import json
from pathlib import Path

from PIL import Image

from ml.analysis.domain_shift_audit import _image_stats
from ml.analysis.content_scale_utils import content_occupancy_fraction, detect_line_bands, final_pipeline_content_occupancy, group_bands_into_regions
from ml.analysis.external_evaluation import (
    CONTENT_TYPE,
    EXACT_DUPLICATE_EXCLUSIONS,
    PROVENANCE_NOTES,
    _class_from_folder,
    _collect_external_files,
    _content_type_of,
    _dominant_ink_color,
)
from ml.cnn.preprocessing import build_eval_transform
from ml.config_loader import load_dataset_config, load_model_config
from ml.data_prep.group_split import group_stratified_split, summarize_split, verify_no_cross_split_leakage

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RESULTS_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"
_IMAGE_SIZE = (224, 224)

# Proxy source groups identified from Phase 4's provenance notes (visual/
# source grouping -- NOT confirmed participant metadata; documented as such
# everywhere this is used).
PROXY_SOURCE_GROUPS: dict[str, list[str]] = {
    "group_tutorial_account": ["Normal_20.jpg", "Normal_22.jpg", "Normal_23.jpg"],
    "group_near_dup_shark": ["dysgraphia_9.png", "dysgraphia_17.png"],
}


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _cfg() -> dict:
    return load_model_config()["phase6_domain_adaptation"]


def _build_groups(files: list[tuple[Path, str]]) -> dict[str, dict]:
    excluded_filenames = {excluded for excluded, _, _ in EXACT_DUPLICATE_EXCLUSIONS}
    filename_to_folder = {p.name: folder for p, folder in files}

    grouped_filenames: set[str] = set()
    groups: dict[str, dict] = {}

    for group_id, members in PROXY_SOURCE_GROUPS.items():
        classes = {_class_from_folder(filename_to_folder[m]) for m in members}
        assert len(classes) == 1, f"{group_id} spans multiple classes: {classes}"
        groups[group_id] = {"members": members, "class_label": next(iter(classes)), "size": len(members), "category": "proxy_source_group"}
        grouped_filenames.update(members)

    singleton_idx = 0
    for path, folder in files:
        if path.name in excluded_filenames or path.name in grouped_filenames:
            continue
        singleton_idx += 1
        group_id = f"singleton_{singleton_idx:03d}"
        groups[group_id] = {"members": [path.name], "class_label": _class_from_folder(folder), "size": 1, "category": "singleton"}

    return groups


def _audit_image(path: Path, folder: str, cfg: dict) -> dict:
    entry = {
        "filename": path.name,
        "folder": folder,
        "class_label": _class_from_folder(folder),
        "file_size_bytes": path.stat().st_size,
        "excluded_exact_duplicate": path.name in {excluded for excluded, _, _ in EXACT_DUPLICATE_EXCLUSIONS},
        "provenance_note": PROVENANCE_NOTES.get(path.name),
    }
    content_type, rationale = _content_type_of(path.name)
    entry["content_type_proposed"], entry["content_type_rationale"] = content_type, rationale

    try:
        with Image.open(path) as img:
            img.load()
            entry["format"] = img.format
            entry["color_mode"] = img.mode
            entry["width"], entry["height"] = img.size
            entry["aspect_ratio"] = img.width / img.height if img.height else None
            rgb = img.convert("RGB")
            entry["content_occupancy_fraction"] = content_occupancy_fraction(rgb)
            bands, _ = detect_line_bands(rgb, cfg.get("line_band_threshold_fraction", 0.15))
            entry["estimated_line_count"] = len(bands)
            entry["final_224_content_occupancy"] = final_pipeline_content_occupancy(rgb, _IMAGE_SIZE, fill_fraction=1.0)
            ink = _dominant_ink_color(rgb)
            entry["ink_color"] = ink
            entry["corrupt"] = False
    except Exception as exc:  # noqa: BLE001
        entry["corrupt"] = True
        entry["corrupt_reason"] = str(exc)

    return entry


def build_inventory_and_split() -> dict:
    cfg = _cfg()
    files = _collect_external_files()
    groups = _build_groups(files)
    excluded_filenames = {excluded for excluded, _, _ in EXACT_DUPLICATE_EXCLUSIONS}

    per_image = [_audit_image(path, folder, cfg) for path, folder in files]

    filename_to_group = {m: gid for gid, g in groups.items() for m in g["members"]}
    items = [
        (path.name, _class_from_folder(folder), filename_to_group[path.name])
        for path, folder in files
        if path.name in filename_to_group  # excludes the 2 confirmed exact duplicates
    ]

    ratios = {"dev": cfg["external_dev_ratio"], "held_out": 1.0 - cfg["external_dev_ratio"]}
    assignment = group_stratified_split(items, ratios, seed=cfg["split_seed"])
    summary = summarize_split(assignment)

    manifest_rows = [
        {"filename": filename, "class_label": class_label, "group_id": group_id, "split": split}
        for split, members in assignment.items()
        for filename, class_label, group_id in members
    ]
    verification = verify_no_cross_split_leakage(manifest_rows, groups)
    total_violations = (
        verification["exact_duplicate_violations"]
        + verification["confirmed_duplicate_group_violations"]
        + verification["near_duplicate_group_violations"]
    )

    proposed_types = [r.get("content_type_proposed") for r in per_image]
    inventory = {
        "n_images_total": len(files),
        "n_excluded_exact_duplicates": len(excluded_filenames),
        "n_groups": len(groups),
        "groups": groups,
        "per_image_audit": per_image,
        "content_type_counts_proposed": {ct: proposed_types.count(ct) for ct in set(proposed_types)},
        "split_summary": summary,
        "leakage_verification": verification,
        "grouping_method": (
            "Visual/source proxy grouping (watermark/provenance signals, perceptual-hash near-duplicates) -- "
            "NOT confirmed participant metadata. See ml.analysis.external_evaluation.PROVENANCE_NOTES."
        ),
    }
    if total_violations > 0:
        raise SystemExit(f"STOPPING: external dev/held-out split failed leakage verification: {verification}")

    return {"inventory": inventory, "manifest_rows": manifest_rows, "assignment": assignment}


# ---------------------------------------------------------------------------
# Step 1b: representation consistency across four populations
# ---------------------------------------------------------------------------


def _population_stats(images: list[Image.Image], cfg: dict) -> dict:
    import numpy as np

    records = []
    for image in images:
        stats = _image_stats(image)
        bands, _ = detect_line_bands(image, cfg.get("line_band_threshold_fraction", 0.15))
        occupancy = content_occupancy_fraction(image)
        final_occ = final_pipeline_content_occupancy(image, _IMAGE_SIZE, fill_fraction=1.0)
        records.append(
            {
                "aspect_ratio": stats["aspect_ratio"],
                "content_occupancy_fraction": occupancy,
                "estimated_line_count": len(bands),
                "final_224_content_occupancy": final_occ,
            }
        )

    keys = ["aspect_ratio", "content_occupancy_fraction", "estimated_line_count", "final_224_content_occupancy"]
    return {k: {"mean": float(np.mean([r[k] for r in records])), "std": float(np.std([r[k] for r in records]))} for k in keys} | {"n": len(records)}


def build_representation_consistency(dev_external_files: list[tuple[str, str]], cfg: dict) -> dict:
    """dev_external_files: list of (filename, class_label) for the external
    dev subset only (never held-out)."""
    internal_train_dir = _resolve(load_dataset_config()["handwriting_leakage_free"]["processed_root"]) / "train"
    internal_train_images = []
    for class_dir in sorted(internal_train_dir.iterdir()):
        if class_dir.is_dir():
            for file_path in sorted(class_dir.glob("*.jpg"))[:50]:
                internal_train_images.append(Image.open(file_path).convert("RGB"))

    external_root = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
    dev_images = []
    for filename, class_label in dev_external_files:
        folder = "normal" if class_label == "low_potential_dysgraphia" else "potential_dysgraphia"
        path = external_root / folder / filename
        if path.exists():
            dev_images.append(Image.open(path).convert("RGB"))

    crops = []
    for image in dev_images:
        bands, normalized = detect_line_bands(image, cfg.get("line_band_threshold_fraction", 0.15))
        for lines_per_region in cfg["line_group_lines_per_region"]:
            regions = group_bands_into_regions(bands, lines_per_region, pad_frac=0.15, image_height=normalized.height)
            for y0, y1 in regions:
                if y1 > y0:
                    crops.append(normalized.crop((0, y0, normalized.width, y1)))

    result = {
        "population_1_internal_training": _population_stats(internal_train_images, cfg),
        "population_2_external_full_page_dev": _population_stats(dev_images, cfg),
        "population_3_external_line_group_crops": _population_stats(crops, cfg),
        "population_4_actual_production_website_images": {
            "note": (
                "No separate corpus of real production website submissions exists. The external evaluation "
                "set (data/external_eval/) is the only available proxy for real website input used anywhere "
                "in this project (Phases 4-6). Population 4 is therefore identical to Population 2 -- reported "
                "explicitly rather than fabricating a distinct measurement."
            ),
            "same_as": "population_2_external_full_page_dev",
        },
    }
    return result


def main() -> None:
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    cfg = _cfg()

    print("Building external dev/held-out split...")
    result = build_inventory_and_split()
    inventory, manifest_rows, assignment = result["inventory"], result["manifest_rows"], result["assignment"]

    print(f"  {inventory['n_images_total']} images, {inventory['n_groups']} groups")
    print(f"  split summary: {inventory['split_summary']}")
    print(f"  leakage verification: {inventory['leakage_verification']}")

    with open(_RESULTS_DIR / "dataset_inventory.json", "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2)

    import csv

    with open(_RESULTS_DIR / "split_manifest.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["filename", "class_label", "group_id", "split"])
        writer.writeheader()
        writer.writerows(manifest_rows)

    print("Measuring representation consistency (4 populations)...")
    dev_files = [(filename, class_label) for filename, class_label, _ in assignment["dev"]]
    representation = build_representation_consistency(dev_files, cfg)
    with open(_RESULTS_DIR / "representation_consistency.json", "w", encoding="utf-8") as f:
        json.dump(representation, f, indent=2)
    for pop, stats in representation.items():
        if "note" not in stats:
            print(f"  {pop}: aspect_ratio={stats['aspect_ratio']['mean']:.2f} occupancy={stats['content_occupancy_fraction']['mean']:.2f} lines={stats['estimated_line_count']['mean']:.1f} n={stats['n']}")

    print(f"\nSaved to {_RESULTS_DIR}")


if __name__ == "__main__":
    main()
