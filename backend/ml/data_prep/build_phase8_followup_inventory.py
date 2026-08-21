"""Phase 8 follow-up: read-only integrity audit of data/phase8_followup/.

Mirrors build_phase8_dataset_inventory.py exactly (same perceptual-hashing
tooling: ml.analysis.hashing.perceptual_hash/hamming_distance, same
exact/near-duplicate thresholds), extended to hard-stop on overlap against
THREE protected sets instead of one:
  - data/external_eval/ (Phase 7)
  - data/phase8_external_eval/ (Phase 8 primary -- the protected evaluation
    reference this follow-up must never contaminate)
  - its own excluded/ folder, for completeness

Run from backend/ with the venv active:
    python -m ml.data_prep.build_phase8_followup_inventory
"""

import csv
import json
from pathlib import Path

from PIL import Image

from ml.analysis.content_scale_utils import content_occupancy_fraction, detect_line_bands
from ml.analysis.hashing import hamming_distance, hash_to_hex, perceptual_hash

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATASET_DIR = _REPO_ROOT / "data" / "phase8_followup"
_PHASE7_DIR = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
_PHASE8_DIR = _REPO_ROOT / "data" / "phase8_external_eval"
_RESULTS_DIR = _REPO_ROOT / "results" / "phase8_followup"
_METADATA_CSV = _DATASET_DIR / "metadata.csv"

_EXACT_DUPLICATE_THRESHOLD = 0
_NEAR_DUPLICATE_THRESHOLD = 10


def _load_metadata_rows() -> list[dict]:
    with open(_METADATA_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _audit_image(path: Path, row: dict) -> dict:
    entry = {
        "filename": path.name,
        "folder": row["folder"],
        "provisional_label": row["provisional_label"],
        "inclusion_status": row["inclusion_status"],
        "condition_category": row.get("condition_category", ""),
        "file_size_bytes": path.stat().st_size,
    }
    try:
        with Image.open(path) as img:
            img.load()
            entry["format"] = img.format
            entry["width"], entry["height"] = img.size
            entry["aspect_ratio"] = img.width / img.height if img.height else None
            rgb = img.convert("RGB")
            entry["perceptual_hash_hex"] = hash_to_hex(perceptual_hash(rgb))
            entry["content_occupancy_fraction"] = content_occupancy_fraction(rgb)
            bands, _ = detect_line_bands(rgb, 0.15)
            entry["computed_estimated_line_count"] = len(bands)
            entry["corrupt"] = False
    except Exception as exc:  # noqa: BLE001
        entry["corrupt"] = True
        entry["corrupt_reason"] = str(exc)
    return entry


def _hash_directory(root: Path) -> dict[str, tuple]:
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
        gid = f"phase8_followup_dup_group_{idx:03d}"
        for m in members:
            group_id_for[m] = gid

    return group_id_for, near_duplicate_pairs


def _cross_set_violations(followup_hashes: dict[str, tuple], other_hashes: dict[str, tuple], other_label: str) -> list[dict]:
    violations = []
    for f_name, (f_hash, _) in followup_hashes.items():
        for o_name, (o_hash, _) in other_hashes.items():
            d = hamming_distance(f_hash, o_hash)
            if d <= _EXACT_DUPLICATE_THRESHOLD:
                violations.append({"followup_filename": f_name, f"{other_label}_filename": o_name, "hamming_distance": d})
    return violations


def main() -> None:
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    rows_by_filename = {r["filename"]: r for r in _load_metadata_rows()}

    print("Auditing Phase 8 follow-up images...")
    per_image = []
    for folder in ("normal", "potential_dysgraphia", "excluded"):
        folder_path = _DATASET_DIR / folder
        if not folder_path.exists():
            continue
        for path in sorted(folder_path.glob("*")):
            if not path.is_file():
                continue
            row = rows_by_filename.get(path.name, {"folder": folder, "provisional_label": "", "inclusion_status": "unknown"})
            per_image.append(_audit_image(path, row))
    print(f"  audited {len(per_image)} files")

    print("Checking for within-set duplicates...")
    followup_hashes = _hash_directory(_DATASET_DIR)
    group_id_for, near_duplicates = _within_set_duplicate_groups(followup_hashes)

    cross_class_violations = []
    for gid in set(group_id_for.values()):
        members = [n for n, g in group_id_for.items() if g == gid]
        classes = {followup_hashes[m][1] for m in members}
        if len(classes) > 1:
            cross_class_violations.append({"group_id": gid, "members": members, "classes": sorted(classes)})
    if cross_class_violations:
        raise SystemExit(f"STOPPING: duplicate group(s) span both normal/ and potential_dysgraphia/. Violations: {cross_class_violations}")

    print("Checking for overlap with Phase 7 (data/external_eval/)...")
    phase7_hashes = _hash_directory(_PHASE7_DIR)
    phase7_violations = _cross_set_violations(followup_hashes, phase7_hashes, "phase7")
    if phase7_violations:
        raise SystemExit(f"STOPPING: {len(phase7_violations)} follow-up image(s) duplicate Phase 7 images. Violations: {phase7_violations}")
    print(f"  {len(phase7_hashes)} Phase 7 images compared, no overlap")

    print("Checking for overlap with Phase 8 primary (data/phase8_external_eval/) -- the PROTECTED evaluation set...")
    phase8_hashes = _hash_directory(_PHASE8_DIR)
    phase8_violations = _cross_set_violations(followup_hashes, phase8_hashes, "phase8_primary")
    if phase8_violations:
        raise SystemExit(
            f"STOPPING: {len(phase8_violations)} follow-up image(s) duplicate Phase 8's PROTECTED primary "
            f"evaluation set -- this would leak the protected set into prompt ablation. Violations: {phase8_violations}"
        )
    print(f"  {len(phase8_hashes)} Phase 8 primary images compared, no overlap")

    inventory = {
        "n_images_total": len(per_image),
        "n_included": sum(1 for e in per_image if e["inclusion_status"] == "included"),
        "n_excluded": sum(1 for e in per_image if e["inclusion_status"] == "excluded"),
        "per_image_audit": per_image,
        "within_set_duplicate_groups": {gid: [n for n, g in group_id_for.items() if g == gid] for gid in set(group_id_for.values())},
        "within_set_near_duplicate_pairs_for_review": near_duplicates,
        "cross_class_duplicate_violations": cross_class_violations,
        "cross_phase7_duplicate_check": {"n_phase7_images_compared": len(phase7_hashes), "violations": phase7_violations},
        "cross_phase8_primary_duplicate_check": {"n_phase8_primary_images_compared": len(phase8_hashes), "violations": phase8_violations},
        "hashing_method": "64-bit average hash (ml.analysis.hashing.perceptual_hash), same method as Phase 4/6/8.",
    }
    with open(_RESULTS_DIR / "dataset_inventory.json", "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2)
    print(f"Wrote {_RESULTS_DIR / 'dataset_inventory.json'}")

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
