"""Phase 6, Step 2: builds the four Phase 6 training-set variants
(data/processed_phase6_{b,c,d,d_aug}/) from the leakage-controlled internal
split plus the external DEV subset only (never held-out).

val/ and test/ are copied unchanged from data/processed_leakage_free/ in
every variant -- the protected internal benchmark never changes across
configurations. Every crop/augmented file added to train/ is tracked back to
its parent external source image (crop provenance), so training-set
composition can be reported as true independent source-group counts, not
just inflated raw file counts.

Run from backend/ with the venv active (after build_phase6_external_split.py):
    python -m ml.data_prep.build_phase6_training_sets
"""

import csv
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

from ml.analysis.content_scale_utils import detect_line_bands, group_bands_into_regions
from ml.config_loader import load_dataset_config, load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RESULTS_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"
_EXTERNAL_ROOT = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
_LEAKAGE_FREE_PROCESSED = _REPO_ROOT / "data" / "processed_leakage_free"


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _cfg() -> dict:
    return load_model_config()["phase6_domain_adaptation"]


def _load_dev_manifest() -> list[dict]:
    with open(_RESULTS_DIR / "split_manifest.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r["split"] == "dev"]


def _folder_for_class(class_label: str) -> str:
    return "normal" if class_label == "low_potential_dysgraphia" else "potential_dysgraphia"


def _copy_protected_val_test(processed_root: Path, class_names: list[str]) -> None:
    for split_name in ("val", "test"):
        dest_split = processed_root / split_name
        src_split = _LEAKAGE_FREE_PROCESSED / split_name
        for class_name in class_names:
            dest_dir = dest_split / class_name
            dest_dir.mkdir(parents=True, exist_ok=True)
            for src_file in (src_split / class_name).glob("*.jpg"):
                shutil.copy2(src_file, dest_dir / src_file.name)


def _copy_original_train(processed_root: Path, class_names: list[str]) -> None:
    dest_train = processed_root / "train"
    for class_name in class_names:
        dest_dir = dest_train / class_name
        dest_dir.mkdir(parents=True, exist_ok=True)
        for src_file in (_LEAKAGE_FREE_PROCESSED / "train" / class_name).glob("*.jpg"):
            shutil.copy2(src_file, dest_dir / src_file.name)


def _offline_augment(image: Image.Image, seed: int, cfg: dict) -> Image.Image:
    """Conservative offline augmentation -- mild rotation/translation/
    brightness/contrast jitter only. No polarity inversion, no color-space
    change. Entirely separate from ml/cnn/preprocessing.py; never touches
    the production/training transform code."""
    rng = np.random.default_rng(seed)
    max_rot = cfg["offline_augmentation_max_rotation_deg"]
    max_translate = cfg["offline_augmentation_max_translate_frac"]

    angle = float(rng.uniform(-max_rot, max_rot))
    w, h = image.size
    tx = int(rng.uniform(-max_translate, max_translate) * w)
    ty = int(rng.uniform(-max_translate, max_translate) * h)

    rotated = image.rotate(angle, resample=Image.BILINEAR, fillcolor=(255, 255, 255), expand=False)
    translated = Image.new("RGB", (w, h), (255, 255, 255))
    translated.paste(rotated, (tx, ty))

    brightness_factor = float(rng.uniform(0.9, 1.1))
    contrast_factor = float(rng.uniform(0.9, 1.1))
    jittered = ImageEnhance.Brightness(translated).enhance(brightness_factor)
    jittered = ImageEnhance.Contrast(jittered).enhance(contrast_factor)
    return jittered


def _generate_line_group_crops(image: Image.Image, cfg: dict) -> list[Image.Image]:
    bands, normalized = detect_line_bands(image, cfg["line_band_threshold_fraction"])
    crops = []
    for lines_per_region in cfg["line_group_lines_per_region"]:
        regions = group_bands_into_regions(bands, lines_per_region, pad_frac=0.15, image_height=normalized.height)
        for y0, y1 in regions:
            if y1 > y0:
                crops.append(normalized.crop((0, y0, normalized.width, y1)))
    return crops


def _build_variant(
    variant_name: str,
    dataset_key: str,
    include_full_pages: bool,
    include_line_group_crops: bool,
    include_offline_augmentation: bool,
    cfg: dict,
) -> dict:
    dataset_cfg = load_dataset_config()[dataset_key]
    processed_root = _resolve(dataset_cfg["processed_root"])
    class_names = dataset_cfg["class_names"]

    if processed_root.exists():
        shutil.rmtree(processed_root)
    processed_root.mkdir(parents=True)

    _copy_protected_val_test(processed_root, class_names)
    _copy_original_train(processed_root, class_names)

    dev_rows = _load_dev_manifest()
    dest_train = processed_root / "train"

    source_groups: dict[str, dict] = {}  # group_id (== source filename) -> {class_label, n_files_added}
    n_full_pages, n_crops, n_augmented = 0, 0, 0

    for row in dev_rows:
        filename, class_label, group_id = row["filename"], row["class_label"], row["group_id"]
        folder = _folder_for_class(class_label)
        src_path = _EXTERNAL_ROOT / folder / filename
        image = Image.open(src_path).convert("RGB")
        dest_class_dir = dest_train / class_label
        stem = Path(filename).stem

        added_this_source = 0

        if include_full_pages:
            dest_name = f"ext_{stem}_fullpage.jpg"
            image.convert("RGB").save(dest_class_dir / dest_name, quality=95)
            n_full_pages += 1
            added_this_source += 1

        if include_line_group_crops:
            crops = _generate_line_group_crops(image, cfg)
            for i, crop in enumerate(crops):
                dest_name = f"ext_{stem}_crop{i:02d}.jpg"
                crop.convert("RGB").save(dest_class_dir / dest_name, quality=95)
            n_crops += len(crops)
            added_this_source += len(crops)

        if include_offline_augmentation:
            copies = cfg["offline_augmentation_copies_per_image"]
            for i in range(copies):
                aug = _offline_augment(image, seed=cfg["offline_augmentation_seed"] + hash(filename) % 10000 + i, cfg=cfg)
                dest_name = f"ext_{stem}_aug{i:02d}.jpg"
                aug.save(dest_class_dir / dest_name, quality=95)
            n_augmented += copies
            added_this_source += copies

        source_groups.setdefault(group_id, {"class_label": class_label, "member_filenames": [], "n_files_added": 0})
        source_groups[group_id]["member_filenames"].append(filename)
        source_groups[group_id]["n_files_added"] += added_this_source

    class_counts_by_source_group: dict[str, int] = {}
    for g in source_groups.values():
        class_counts_by_source_group[g["class_label"]] = class_counts_by_source_group.get(g["class_label"], 0) + 1

    n_original_train_files = sum(len(list((_LEAKAGE_FREE_PROCESSED / "train" / c).glob("*.jpg"))) for c in class_names)
    n_external_raw_files = n_full_pages + n_crops + n_augmented

    composition = {
        "variant": variant_name,
        "dataset_key": dataset_key,
        "n_original_internal_train_files": n_original_train_files,
        "n_external_dev_source_groups": len(source_groups),
        "n_external_dev_source_images": sum(len(g["member_filenames"]) for g in source_groups.values()),
        "class_counts_by_external_source_group": class_counts_by_source_group,
        "n_external_full_page_files_added": n_full_pages,
        "n_external_line_group_crop_files_added": n_crops,
        "n_external_offline_augmented_files_added": n_augmented,
        "n_external_raw_files_added_total": n_external_raw_files,
        "note": (
            "n_external_raw_files_added_total counts individual training files (crops/augmented copies "
            "inflate this). n_external_dev_source_groups / n_external_dev_source_images are the true "
            "count of independent external samples these files derive from -- crops sharing a parent "
            "image are NOT independent handwriting samples and must not be read as such."
        ),
    }

    results_dir = _resolve(dataset_cfg.get("training_results_dir", f"../results/phase6_domain_adaptation/{variant_name}"))
    results_dir.mkdir(parents=True, exist_ok=True)
    with open(results_dir / "training_set_composition.json", "w", encoding="utf-8") as f:
        json.dump(composition, f, indent=2)

    return composition


def main() -> None:
    cfg = _cfg()

    variants = [
        ("model_b_external_adapted", "handwriting_phase6_b", True, False, False),
        ("model_c_linegroup", "handwriting_phase6_c", False, True, False),
        ("model_d_mixed", "handwriting_phase6_d", True, True, False),
        ("model_d_augmented", "handwriting_phase6_d_augmented", True, True, True),
    ]

    all_compositions = {}
    for variant_name, dataset_key, full_pages, crops, aug in variants:
        print(f"=== Building {variant_name} ({dataset_key}) ===")
        composition = _build_variant(variant_name, dataset_key, full_pages, crops, aug, cfg)
        print(f"  original train files: {composition['n_original_internal_train_files']}")
        print(f"  external source groups: {composition['n_external_dev_source_groups']} (images: {composition['n_external_dev_source_images']})")
        print(f"  external raw files added: {composition['n_external_raw_files_added_total']} "
              f"(full_page={composition['n_external_full_page_files_added']}, "
              f"crops={composition['n_external_line_group_crop_files_added']}, "
              f"aug={composition['n_external_offline_augmented_files_added']})")
        all_compositions[variant_name] = composition

    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(_RESULTS_DIR / "all_training_set_compositions.json", "w", encoding="utf-8") as f:
        json.dump(all_compositions, f, indent=2)

    print(f"\nSaved composition summaries under {_RESULTS_DIR}")


if __name__ == "__main__":
    main()
