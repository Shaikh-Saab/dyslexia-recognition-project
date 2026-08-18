"""Group-aware stratified train/val/test split: whole duplicate groups are
assigned atomically to a single split, never divided across splits.

Pure functions, no I/O -- kept separate from split_dataset_leakage_free.py so
the algorithm itself is directly unit-testable.
"""

import random
from collections import defaultdict


def group_stratified_split(
    items: list[tuple[str, str, str]],
    ratios: dict[str, float],
    seed: int,
) -> dict[str, list[tuple[str, str, str]]]:
    """items: list of (identifier, class_slug, group_id). Every item sharing a
    group_id is assigned to the same split.

    Algorithm: seed-shuffle groups for deterministic tie-breaking, sort by
    descending group size (so the least-flexible groups are placed first),
    then greedily assign each whole group to whichever split has the largest
    remaining per-class deficit against its target ratio -- a standard greedy
    bin-packing heuristic for group-stratified splitting (conceptually what
    sklearn.model_selection.StratifiedGroupKFold solves; implemented directly
    here since a single 3-way split with explicit deviation reporting is
    needed, not k folds). Deterministic: identical seed -> identical result.
    """
    assert abs(sum(ratios.values()) - 1.0) < 1e-6, "split ratios must sum to 1.0"
    split_names = list(ratios.keys())

    groups: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for item in items:
        groups[item[2]].append(item)

    class_totals: dict[str, int] = defaultdict(int)
    for _, class_slug, _ in items:
        class_totals[class_slug] += 1
    targets = {
        split: {cls: ratios[split] * total for cls, total in class_totals.items()} for split in split_names
    }

    group_ids = list(groups.keys())
    random.Random(seed).shuffle(group_ids)
    group_ids.sort(key=lambda gid: -len(groups[gid]))

    current: dict[str, dict[str, int]] = {split: defaultdict(int) for split in split_names}
    assignment: dict[str, list[tuple[str, str, str]]] = {split: [] for split in split_names}

    for gid in group_ids:
        members = groups[gid]
        group_class_counts: dict[str, int] = defaultdict(int)
        for _, class_slug, _ in members:
            group_class_counts[class_slug] += 1

        best_split, best_deficit = None, None
        for split in split_names:
            deficit = sum(
                targets[split].get(cls, 0.0) - current[split][cls] for cls in group_class_counts
            )
            if best_deficit is None or deficit > best_deficit:
                best_split, best_deficit = split, deficit

        assignment[best_split].extend(members)
        for cls, n in group_class_counts.items():
            current[best_split][cls] += n

    return assignment


def summarize_split(assignment: dict[str, list[tuple[str, str, str]]]) -> dict:
    total = sum(len(v) for v in assignment.values())
    summary = {}
    for split, members in assignment.items():
        class_counts: dict[str, int] = defaultdict(int)
        for _, class_slug, _ in members:
            class_counts[class_slug] += 1
        summary[split] = {
            "count": len(members),
            "percentage": (len(members) / total * 100) if total else 0.0,
            "class_counts": dict(class_counts),
        }
    return summary


def verify_no_cross_split_leakage(
    manifest_rows: list[dict],
    groups: dict[str, dict],
) -> dict:
    """Independent re-check, decoupled from the split algorithm: for every
    group in `groups` (group_id -> {"members": [...], "category": ...}),
    confirm all of its members ended up in the same split according to
    `manifest_rows` (list of {"filename", "split", ...}).

    Returns violation counts by category plus the offending group IDs, so a
    caller can print/stop before training if anything is non-zero.
    """
    split_by_filename = {row["filename"]: row["split"] for row in manifest_rows}

    exact_duplicate_violations = []
    confirmed_group_violations = []
    near_duplicate_violations = []

    for group_id, group in groups.items():
        members = group["members"]
        if len(members) < 2:
            continue
        splits_seen = {split_by_filename[m] for m in members if m in split_by_filename}
        if len(splits_seen) <= 1:
            continue

        category = group.get("category", "")
        if category == "confirmed_visual_duplicate":
            confirmed_group_violations.append(group_id)
            if group.get("size") and all(m in split_by_filename for m in members):
                exact_duplicate_violations.append(group_id)
        else:
            near_duplicate_violations.append(group_id)

    return {
        "exact_duplicate_violations": len(exact_duplicate_violations),
        "confirmed_duplicate_group_violations": len(confirmed_group_violations),
        "near_duplicate_group_violations": len(near_duplicate_violations),
        "offending_groups": {
            "exact_duplicate": exact_duplicate_violations,
            "confirmed_group": confirmed_group_violations,
            "near_duplicate_group": near_duplicate_violations,
        },
    }
