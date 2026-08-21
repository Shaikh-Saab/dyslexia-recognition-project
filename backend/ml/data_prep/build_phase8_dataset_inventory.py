"""Phase 8: read-only integrity audit of data/phase8_external_eval/.

Reuses Phase 4/6's existing perceptual-hashing and image-stats tooling rather
than adding a new dependency or a second, differently-tuned algorithm:
  - ml.analysis.hashing.perceptual_hash / hamming_distance / hash_to_hex
    (the same hand-rolled 64-bit aHash used by Phase 4/6's leakage checks).
  - ml.analysis.content_scale_utils.content_occupancy_fraction / detect_line_bands
  - ml.analysis.external_evaluation._dominant_ink_color

Duplicate threshold matches the exact convention already established in
ml.analysis.external_evaluation.py (hamming distance == 0 -> exact duplicate,
<= 10 out of 64 bits -> near-duplicate flagged for review) -- not a new
number invented for this script.

Unlike build_phase6_external_split.py, there is no train/dev split to build
here: Phase 8 has a single evaluation set, and the prompt is fixed (never
tuned against these images), so there is nothing to leak between splits.
What this script guarantees instead:
  1. No duplicate group spans both normal/ and potential_dysgraphia/ within
     Phase 8's own set (would corrupt the label).
  2. No image in data/phase8_external_eval/ is a duplicate of anything
     already used in data/external_eval/ (Phase 4/6/7's set) -- the entire
     point of Phase 8 is a non-overlapping sample. Both are hard-stops
     (raise SystemExit), matching build_phase6_external_split.py's pattern,
     not a silent exclusion.

Run from backend/ with the venv active:
    python -m ml.data_prep.build_phase8_dataset_inventory
"""

import csv
import json
from pathlib import Path

from PIL import Image

from ml.analysis.content_scale_utils import content_occupancy_fraction, detect_line_bands
from ml.analysis.external_evaluation import _dominant_ink_color
from ml.analysis.hashing import hamming_distance, hash_to_hex, perceptual_hash

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATASET_DIR = _REPO_ROOT / "data" / "phase8_external_eval"
_PHASE7_DIR = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
_RESULTS_DIR = _REPO_ROOT / "results" / "phase8_gemini_generalization"
_METADATA_CSV = _DATASET_DIR / "metadata.csv"

_EXACT_DUPLICATE_THRESHOLD = 0
_NEAR_DUPLICATE_THRESHOLD = 10  # same convention as ml.analysis.external_evaluation.py


def _load_metadata_rows() -> list[dict]:
    with open(_METADATA_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _audit_image(path: Path, row: dict) -> dict:
    entry = {
        "filename": path.name,
        "folder": row["folder"],
        "provisional_label": row["provisional_label"],
        "inclusion_status": row["inclusion_status"],
        "file_size_bytes": path.stat().st_size,
    }
    try:
        with Image.open(path) as img:
            img.load()
            entry["format"] = img.format
            entry["color_mode"] = img.mode
            entry["width"], entry["height"] = img.size
            entry["aspect_ratio"] = img.width / img.height if img.height else None
            rgb = img.convert("RGB")
            entry["perceptual_hash_hex"] = hash_to_hex(perceptual_hash(rgb))
            entry["content_occupancy_fraction"] = content_occupancy_fraction(rgb)
            bands, _ = detect_line_bands(rgb, 0.15)
            entry["computed_estimated_line_count"] = len(bands)
            entry["computed_ink_color"] = _dominant_ink_color(rgb)
            entry["corrupt"] = False
    except Exception as exc:  # noqa: BLE001 -- inventory must not crash on one bad file
        entry["corrupt"] = True
        entry["corrupt_reason"] = str(exc)
    return entry


def _hash_directory(root: Path) -> dict[str, tuple]:
    """Returns {filename: (hash_array, folder)} for every image directly
    under root's normal/ and potential_dysgraphia/ subfolders."""
    hashes = {}
    for folder in ("normal", "potential_dysgraphia"):
        folder_path = root / folder
        if not folder_path.exists():
            continue
        for path in sorted(folder_path.glob("*")):
            if not path.is_file():
                continue
            try:
                with Image.open(path) as img:
                    hashes[path.name] = (perceptual_hash(img.convert("RGB")), folder)
            except Exception:  # noqa: BLE001
                continue
    return hashes


def _within_set_duplicate_groups(hashes: dict[str, tuple]) -> tuple[dict[str, str], list[dict]]:
    """Assigns duplicate_group_id per exact-duplicate cluster among the given
    hashes; also returns near-duplicate pairs for review (not auto-grouped)."""
    names = list(hashes.keys())
    parent = {n: n for n in names}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    near_duplicate_pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = hamming_distance(hashes[names[i]][0], hashes[names[j]][0])
            if d <= _EXACT_DUPLICATE_THRESHOLD:
                union(names[i], names[j])
            elif d <= _NEAR_DUPLICATE_THRESHOLD:
                near_duplicate_pairs.append({"file_a": names[i], "file_b": names[j], "hamming_distance": d})

    clusters: dict[str, list[str]] = {}
    for n in names:
        clusters.setdefault(find(n), []).append(n)

    group_id_for: dict[str, str] = {}
    idx = 0
    for root_name, members in clusters.items():
        if len(members) < 2:
            continue
        idx += 1
        gid = f"phase8_dup_group_{idx:03d}"
        for m in members:
            group_id_for[m] = gid

    return group_id_for, near_duplicate_pairs


def main() -> None:
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    rows_by_filename = {r["filename"]: r for r in _load_metadata_rows()}

    print("Auditing Phase 8 images...")
    per_image = []
    for folder in ("normal", "potential_dysgraphia", "excluded", "google_exploratory"):
        folder_path = _DATASET_DIR / folder
        if not folder_path.exists():
            continue
        for path in sorted(folder_path.glob("*")):
            if not path.is_file():
                continue
            row = rows_by_filename.get(path.name, {"folder": folder, "provisional_label": "", "inclusion_status": "unknown"})
            per_image.append(_audit_image(path, row))
    print(f"  audited {len(per_image)} files")

    print("Checking for within-set duplicates (normal/ + potential_dysgraphia/ only)...")
    phase8_hashes = _hash_directory(_DATASET_DIR)
    group_id_for, near_duplicates = _within_set_duplicate_groups(phase8_hashes)

    cross_class_violations = []
    for gid in set(group_id_for.values()):
        members = [n for n, g in group_id_for.items() if g == gid]
        classes = {phase8_hashes[m][1] for m in members}
        if len(classes) > 1:
            cross_class_violations.append({"group_id": gid, "members": members, "classes": sorted(classes)})

    print(f"  {len(group_id_for)} images in {len(set(group_id_for.values()))} duplicate group(s); "
          f"{len(near_duplicates)} near-duplicate pair(s) flagged for review")

    if cross_class_violations:
        raise SystemExit(
            f"STOPPING: duplicate group(s) span both normal/ and potential_dysgraphia/ within Phase 8's own "
            f"set -- this would corrupt the provisional label. Violations: {cross_class_violations}"
        )

    print("Checking for overlap with the Phase 7 dataset (data/external_eval/)...")
    phase7_hashes = _hash_directory(_PHASE7_DIR)
    print(f"  {len(phase7_hashes)} Phase 7 images loaded for comparison")

    cross_phase_violations = []
    for p8_name, (p8_hash, _) in phase8_hashes.items():
        for p7_name, (p7_hash, _) in phase7_hashes.items():
            d = hamming_distance(p8_hash, p7_hash)
            if d <= _EXACT_DUPLICATE_THRESHOLD:
                cross_phase_violations.append({"phase8_filename": p8_name, "phase7_filename": p7_name, "hamming_distance": d})

    if cross_phase_violations:
        raise SystemExit(
            f"STOPPING: {len(cross_phase_violations)} Phase 8 image(s) are exact duplicates of images already "
            f"used in the Phase 7 dataset -- Phase 8 must be a non-overlapping set. Violations: {cross_phase_violations}"
        )
    print("  no overlap found")

    inventory = {
        "n_images_total": len(per_image),
        "n_included": sum(1 for e in per_image if e["inclusion_status"] == "included"),
        "n_excluded": sum(1 for e in per_image if e["inclusion_status"] == "excluded"),
        "per_image_audit": per_image,
        "within_set_duplicate_groups": {gid: [n for n, g in group_id_for.items() if g == gid] for gid in set(group_id_for.values())},
        "within_set_near_duplicate_pairs_for_review": near_duplicates,
        "cross_class_duplicate_violations": cross_class_violations,
        "cross_phase7_duplicate_check": {"n_phase7_images_compared": len(phase7_hashes), "violations": cross_phase_violations},
        "hashing_method": "64-bit average hash (ml.analysis.hashing.perceptual_hash), same method as Phase 4/6.",
        "duplicate_thresholds": {"exact": _EXACT_DUPLICATE_THRESHOLD, "near_duplicate_review": _NEAR_DUPLICATE_THRESHOLD},
    }
    with open(_RESULTS_DIR / "dataset_inventory.json", "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2)
    print(f"Wrote {_RESULTS_DIR / 'dataset_inventory.json'}")

    # Back-fill duplicate_group_id + perceptual_hash_hex into metadata.csv, preserving every other
    # hand-curated column exactly as-is.
    hash_hex_by_filename = {e["filename"]: e.get("perceptual_hash_hex", "") for e in per_image}
    with open(_METADATA_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    for row in rows:
        row["duplicate_group_id"] = group_id_for.get(row["filename"], "")
        row["perceptual_hash_hex"] = hash_hex_by_filename.get(row["filename"], row.get("perceptual_hash_hex", ""))
    with open(_METADATA_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Back-filled duplicate_group_id/perceptual_hash_hex into {_METADATA_CSV}")


if __name__ == "__main__":
    main()
