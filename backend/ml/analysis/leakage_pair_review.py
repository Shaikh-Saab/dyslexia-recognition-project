"""Produces the human-readable leakage review artifacts requested alongside
the leakage-controlled split: a sorted CSV of every hash-flagged cross-split
pair, a contact sheet image of the most suspicious pairs, and a per-pair
classification file.

Classification categories (see ml/data_prep/build_leakage_groups.py for the
full method writeup):
    A/B  confirmed visual duplicate/near-duplicate -- both files are members
         of the same confirmed group in duplicate_groups.json
    D    possible false positive -- either individually visually confirmed
         as unrelated content despite low Hamming distance, or cross-class
         (two different class labels can never be the same physical sample)
    C    likely near-duplicate, unverified -- same-class, hash-flagged, but
         NOT individually visually inspected; documented for future manual
         review, not used to constrain the split

Run from backend/ with the venv active:
    python -m ml.analysis.leakage_pair_review

Outputs (results/leakage_audit/):
    suspicious_pairs_review.csv   all 138 flagged pairs, enriched + sorted
    pair_classification.json      category + rationale per pair
    contact_sheet.png             thumbnail grid of the most suspicious pairs
"""

import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw

from ml.analysis.hashing import hash_to_hex, perceptual_hash
from ml.cnn.preprocessing import _autocrop_to_content, _normalize_polarity
from ml.data_prep.build_leakage_groups import CONFIRMED_FALSE_POSITIVES, CROSS_CLASS_CONTENT_MATCHES, build_groups
from ml.config_loader import load_dataset_config

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


def _class_of(filename: str) -> str:
    return "potential_dysgraphia" if filename.startswith("PD") else "low_potential_dysgraphia"


def _load_manifest_paths() -> dict[str, dict]:
    dataset_cfg = load_dataset_config()["handwriting"]
    manifest_path = _resolve(dataset_cfg["split_manifest_path"])
    rows = {}
    with open(manifest_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows[row["filename"]] = row
    return rows


def _raw_path(filename: str, class_slug: str) -> Path:
    dataset_cfg = load_dataset_config()["handwriting"]
    raw_root = _resolve(dataset_cfg["raw_dataset_root"])
    folder = dataset_cfg["raw_class_folders"][class_slug]
    return raw_root / folder / filename


def _classify(file_a: str, file_b: str, group_of: dict[str, str]) -> tuple[str, str]:
    class_a, class_b = _class_of(file_a), _class_of(file_b)
    for a, b, reason in CONFIRMED_FALSE_POSITIVES:
        if {a, b} == {file_a, file_b}:
            return "D_possible_false_positive", f"visually inspected -- {reason}"
    for a, b, reason in CROSS_CLASS_CONTENT_MATCHES:
        if {a, b} == {file_a, file_b}:
            return "D_possible_false_positive", reason
    if class_a != class_b:
        return "D_possible_false_positive", "cross-class pair -- cannot be the same physical sample"
    if group_of.get(file_a) == group_of.get(file_b) and not group_of.get(file_a, "").startswith("singleton"):
        return "A_confirmed_duplicate", "both files are members of a visually-confirmed duplicate group"
    return "C_likely_unverified", "same-class, hash-flagged, not individually visually inspected"


def build_review() -> dict:
    audit_path = _REPO_ROOT / "results" / "robustness_audit" / "audit_report.json"
    with open(audit_path, encoding="utf-8") as f:
        audit = json.load(f)
    pairs = audit["leakage_audit"]["suspected_cross_split_duplicates"]

    manifest = _load_manifest_paths()
    groups_report = build_groups()
    group_of = groups_report["filename_to_group"]

    enriched = []
    for p in pairs:
        file_a, file_b, d = p["file_a"], p["file_b"], p["hamming_distance"]
        class_a, class_b = _class_of(file_a), _class_of(file_b)

        img_a = Image.open(_raw_path(file_a, class_a)).convert("RGB")
        img_b = Image.open(_raw_path(file_b, class_b)).convert("RGB")
        hash_a = perceptual_hash(_autocrop_to_content(_normalize_polarity(img_a)))
        hash_b = perceptual_hash(_autocrop_to_content(_normalize_polarity(img_b)))

        category, rationale = _classify(file_a, file_b, group_of)

        row_a, row_b = manifest.get(file_a, {}), manifest.get(file_b, {})
        enriched.append(
            {
                "hamming_distance": d,
                "file_a": file_a,
                "class_a": class_a,
                "split_a": p["split_a"],
                "path_a": row_a.get("original_path", ""),
                "hash_a_hex": hash_to_hex(hash_a),
                "file_b": file_b,
                "class_b": class_b,
                "split_b": p["split_b"],
                "path_b": row_b.get("original_path", ""),
                "hash_b_hex": hash_to_hex(hash_b),
                "cross_class": class_a != class_b,
                "category": category,
                "rationale": rationale,
            }
        )

    enriched.sort(key=lambda r: r["hamming_distance"])
    return {"pairs": enriched}


def _write_csv(rows: list[dict], out_path: Path) -> None:
    fieldnames = [
        "hamming_distance", "file_a", "class_a", "split_a", "path_a", "hash_a_hex",
        "file_b", "class_b", "split_b", "path_b", "hash_b_hex", "cross_class", "category", "rationale",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_classification(rows: list[dict], out_path: Path) -> None:
    classification = [
        {
            "file_a": r["file_a"],
            "file_b": r["file_b"],
            "hamming_distance": r["hamming_distance"],
            "category": r["category"],
            "rationale": r["rationale"],
        }
        for r in rows
    ]
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(classification, f, indent=2)


def _build_contact_sheet(rows: list[dict], out_path: Path, thumb_size: int = 160) -> None:
    """All exact matches, all distance<=2 pairs, plus every 8th pair from
    distance 3-5 as a representative sample (~40 pairs total)."""
    selected = [r for r in rows if r["hamming_distance"] <= 2]
    remaining = [r for r in rows if r["hamming_distance"] > 2]
    selected += remaining[::8]

    cols = 2
    label_h = 18
    cell_w, cell_h = thumb_size * 2 + 10, thumb_size + label_h
    grid_w = cell_w
    grid_h = cell_h * len(selected)
    sheet = Image.new("RGB", (grid_w, max(grid_h, 1)), (30, 30, 30))
    draw = ImageDraw.Draw(sheet)

    for i, r in enumerate(selected):
        class_a, class_b = r["class_a"], r["class_b"]
        img_a = Image.open(_raw_path(r["file_a"], class_a)).convert("RGB")
        img_b = Image.open(_raw_path(r["file_b"], class_b)).convert("RGB")
        img_a.thumbnail((thumb_size, thumb_size))
        img_b.thumbnail((thumb_size, thumb_size))

        y = i * cell_h
        sheet.paste(img_a, (0, y))
        sheet.paste(img_b, (thumb_size + 10, y))
        label = f"d={r['hamming_distance']} {r['file_a']}({r['split_a']}) | {r['file_b']}({r['split_b']}) [{r['category']}]"
        draw.text((2, y + thumb_size + 2), label, fill=(255, 255, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def main() -> None:
    review = build_review()
    rows = review["pairs"]

    results_dir = _REPO_ROOT / "results" / "leakage_audit"
    _write_csv(rows, results_dir / "suspicious_pairs_review.csv")
    _write_classification(rows, results_dir / "pair_classification.json")
    _build_contact_sheet(rows, results_dir / "contact_sheet.png")

    from collections import Counter

    counts = Counter(r["category"] for r in rows)
    print(f"Reviewed {len(rows)} hash-flagged cross-split pairs:")
    for category, n in sorted(counts.items()):
        print(f"  {category}: {n}")
    print(f"\nSaved suspicious_pairs_review.csv, pair_classification.json, contact_sheet.png to {results_dir}")


if __name__ == "__main__":
    main()
