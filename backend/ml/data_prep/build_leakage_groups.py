"""Builds duplicate/near-duplicate image groups used by
split_dataset_leakage_free.py so that near-identical handwriting samples
never cross a train/val/test boundary.

## Method (see results/leakage_free_evaluation/LEAKAGE_AUDIT_AND_REBASELINE.md
## for the full writeup)

The robustness audit (ml/analysis/robustness_audit.py -> results/robustness_audit/
audit_report.json) flagged 138 cross-split image pairs at perceptual-hash Hamming
distance <=5 (out of 64 bits). This dataset has no participant/session metadata
(see DATASET.md), so groups cannot be built from a real participant ID -- they were
built instead from direct visual inspection of the raw images.

Every same-class pair at Hamming distance <=2 (26 pairs -- the highest-confidence
tier) was individually opened and compared by eye, cross-referencing the legible
sentence text. This dataset turns out to contain (at least) three standard
handwriting-copying prompts that recur across many files:
  - "Baju itu baru dibeli oleh emak."
  - "Burung itu berada di dalam sangkar. Sangkar baru itu milik bapa."
  - "Saya suka bermain basikal pada waktu lapang. Basikal itu dibeli oleh ayah
     saya. Roda basikal saya berwarna hijau dan putih."

Result of that inspection: 22 of 26 pairs (85%) were genuine duplicates -- the
same prompt sentence in visually near-identical handwriting. 4 of 26 (15%) were
hash false positives: low Hamming distance despite genuinely different sentence
content. One of those false positives, LPD (122).jpg [Burung content] vs
LPD (87).jpg [Basikal content] at distance 0, is almost certainly "the one
flagged exact-hash pair...manually inspected and appeared unrelated" noted in
the audit. Separately, one genuine duplicate -- LPD (122).jpg vs LPD (131).jpg,
both "Burung..." -- sits at Hamming distance 7, ABOVE the audit's own <=5
threshold, and was confirmed instead via direct visual/content comparison.

Given a ~15% measured false-positive rate even in the closest, most-trustworthy
distance tier, automatically extending the raw <=5 threshold to the much larger
and weaker distance 3-5 tier (the bulk of the 138 flagged pairs) was judged
unreliable and is deliberately NOT done here -- doing so risks building "groups
from obviously unrelated false positives," which the project spec explicitly
warns against. Groups below are therefore built ONLY from pairs individually
visually confirmed as the same sentence content with matching handwriting (plus
the one task-provided confirmed example that exceeds the hash threshold), not
from raw hash-distance closure. This is a conservative, methodologically honest
choice: some probable duplicates are left ungrouped rather than risking
incorrect grouping. Every other hash-flagged pair remains visible in
results/leakage_audit/suspicious_pairs_review.csv for future manual follow-up,
but does not constrain the split produced by split_dataset_leakage_free.py.

Run from backend/ with the venv active:
    python -m ml.data_prep.build_leakage_groups
"""

import json
from pathlib import Path

from ml.config_loader import load_dataset_config

_REPO_ROOT = Path(__file__).resolve().parents[3]


def _resolve(relative_to_configs: str) -> Path:
    return (_REPO_ROOT / "configs" / relative_to_configs).resolve()


# Visually-confirmed duplicate/near-duplicate groups (see module docstring for
# method). All members share both sentence content and visually matching
# handwriting. Filenames only -- every filename is unique across both classes
# in this dataset, and no group mixes classes (asserted in main()).
CONFIRMED_GROUPS: dict[str, list[str]] = {
    "group_baju_01": [
        "LPD (100).jpg", "LPD (112).jpg", "LPD (103).jpg", "LPD (118).jpg",
        "LPD (130).jpg", "LPD (91).jpg", "LPD (94).jpg", "LPD (19).jpg",
        "LPD (7).jpg", "LPD (67).jpg",
    ],
    "group_burung_01": [
        "LPD (131).jpg", "LPD (41).jpg", "LPD (110).jpg", "LPD (68).jpg",
        "LPD (122).jpg",  # distance 7 to LPD (131) -- see docstring
    ],
    "group_basikal_01": [
        "LPD (12).jpg", "LPD (42).jpg", "LPD (30).jpg", "LPD (87).jpg", "LPD (54).jpg",
    ],
    "group_basikal_02": ["LPD (111).jpg", "LPD (33).jpg"],
    "group_basikal_03": ["LPD (132).jpg", "LPD (36).jpg"],
}

# Hash-flagged pairs individually inspected and confirmed to be false positives
# (different sentence content despite low Hamming distance) -- excluded from
# grouping. Documented here for traceability; also written into
# suspicious_pairs_review.csv by leakage_pair_review.py.
CONFIRMED_FALSE_POSITIVES: list[tuple[str, str, str]] = [
    ("LPD (122).jpg", "LPD (87).jpg", "distance 0; Burung content vs Basikal content"),
    ("LPD (100).jpg", "LPD (113).jpg", "distance 1; Baju content vs Burung content"),
    ("LPD (46).jpg", "LPD (59).jpg", "distance 2; Baju content vs Burung content"),
    ("LPD (55).jpg", "LPD (59).jpg", "distance 2; Baju content vs Burung content"),
]

# Same-class-eligible files whose only hash-flagged partner turned out to be a
# false positive (see above). Visual inspection confirmed these DO show the
# same standard sentence as one of the confirmed groups above, but no directly
# confirmed low-distance edge links them to that group's members, so -- per
# the conservative policy in the module docstring -- they are left as
# singletons rather than merged on content-match alone.
LIKELY_BUT_UNCONFIRMED = {
    "LPD (46).jpg": "Baju content, resembles group_baju_01, no confirmed edge",
    "LPD (55).jpg": "Baju content, resembles group_baju_01, no confirmed edge",
    "LPD (113).jpg": "Burung content, resembles group_burung_01, no confirmed edge",
    "LPD (59).jpg": "Burung content, resembles group_burung_01, no confirmed edge",
    "LPD (53).jpg": "Burung content, resembles group_burung_01; also cross-class match with PD (97).jpg",
}

# LPD (53).jpg [low_potential_dysgraphia] and PD (97).jpg [potential_dysgraphia]
# both contain the "Burung..." sentence (same standard prompt used in both
# class folders) but carry different class labels -- not a valid grouping
# candidate regardless of visual similarity, since a group cannot span classes.
CROSS_CLASS_CONTENT_MATCHES: list[tuple[str, str, str]] = [
    ("LPD (53).jpg", "PD (97).jpg", "both 'Burung...' content, but different class labels"),
]


def _collect_raw_files(raw_root: Path, class_folders: dict[str, str]) -> list[tuple[str, str]]:
    """Returns (filename, class_slug) for every raw image."""
    items = []
    for class_slug, folder_name in class_folders.items():
        folder = raw_root / folder_name
        for file_path in sorted(folder.iterdir()):
            if file_path.is_file():
                items.append((file_path.name, class_slug))
    return items


def build_groups() -> dict:
    cfg = load_dataset_config()["handwriting"]
    raw_root = _resolve(cfg["raw_dataset_root"])
    items = _collect_raw_files(raw_root, cfg["raw_class_folders"])
    class_by_filename = dict(items)

    filename_to_group: dict[str, str] = {}
    groups: dict[str, dict] = {}

    for group_id, members in CONFIRMED_GROUPS.items():
        classes = {class_by_filename[m] for m in members}
        assert len(classes) == 1, f"{group_id} mixes classes: {classes}"
        for m in members:
            assert m not in filename_to_group, f"{m} assigned to two groups"
            filename_to_group[m] = group_id
        groups[group_id] = {
            "members": members,
            "class_label": next(iter(classes)),
            "size": len(members),
            "category": "confirmed_visual_duplicate",
        }

    singleton_idx = 0
    for filename, class_slug in items:
        if filename in filename_to_group:
            continue
        singleton_idx += 1
        group_id = f"singleton_{singleton_idx:03d}"
        filename_to_group[filename] = group_id
        groups[group_id] = {
            "members": [filename],
            "class_label": class_slug,
            "size": 1,
            "category": "singleton",
        }

    return {
        "n_images": len(items),
        "n_groups": len(groups),
        "n_confirmed_duplicate_groups": len(CONFIRMED_GROUPS),
        "n_images_in_confirmed_groups": sum(g["size"] for g in groups.values() if g["category"] == "confirmed_visual_duplicate"),
        "n_singletons": singleton_idx,
        "confirmed_false_positives_excluded": [
            {"file_a": a, "file_b": b, "reason": reason} for a, b, reason in CONFIRMED_FALSE_POSITIVES
        ],
        "cross_class_content_matches_excluded": [
            {"file_a": a, "file_b": b, "reason": reason} for a, b, reason in CROSS_CLASS_CONTENT_MATCHES
        ],
        "likely_but_unconfirmed": LIKELY_BUT_UNCONFIRMED,
        "groups": groups,
        "filename_to_group": filename_to_group,
    }


def main() -> None:
    report = build_groups()

    out_path = _REPO_ROOT / "results" / "leakage_audit" / "duplicate_groups.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"Images: {report['n_images']}")
    print(f"Groups: {report['n_groups']} ({report['n_confirmed_duplicate_groups']} confirmed duplicate groups "
          f"covering {report['n_images_in_confirmed_groups']} images, {report['n_singletons']} singletons)")
    for group_id, g in report["groups"].items():
        if g["category"] == "confirmed_visual_duplicate":
            print(f"  {group_id} ({g['class_label']}, {g['size']} images): {g['members']}")
    print(f"\nSaved to {out_path}")


if __name__ == "__main__":
    main()
