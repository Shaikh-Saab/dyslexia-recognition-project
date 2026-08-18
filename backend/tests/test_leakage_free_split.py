from ml.data_prep.group_split import group_stratified_split, summarize_split, verify_no_cross_split_leakage

_RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}


def _make_items(n_a: int, n_b: int, group_of=None) -> list[tuple[str, str, str]]:
    """n_a images of class 'a', n_b of class 'b', each its own singleton group
    unless overridden by `group_of` (identifier -> group_id)."""
    group_of = group_of or {}
    items = []
    for i in range(n_a):
        ident = f"a{i}"
        items.append((ident, "a", group_of.get(ident, ident)))
    for i in range(n_b):
        ident = f"b{i}"
        items.append((ident, "b", group_of.get(ident, ident)))
    return items


def test_duplicate_pair_cannot_cross_splits():
    items = _make_items(20, 20, group_of={"a0": "dup_group", "a1": "dup_group"})
    assignment = group_stratified_split(items, _RATIOS, seed=42)

    split_of = {ident: split for split, members in assignment.items() for ident, _, _ in members}
    assert split_of["a0"] == split_of["a1"]


def test_duplicate_group_of_three_stays_together():
    items = _make_items(20, 20, group_of={"a0": "trio", "a1": "trio", "a2": "trio"})
    assignment = group_stratified_split(items, _RATIOS, seed=42)

    split_of = {ident: split for split, members in assignment.items() for ident, _, _ in members}
    assert split_of["a0"] == split_of["a1"] == split_of["a2"]


def test_split_is_deterministic():
    items = _make_items(30, 25)
    assignment_1 = group_stratified_split(items, _RATIOS, seed=7)
    assignment_2 = group_stratified_split(items, _RATIOS, seed=7)

    for split in _RATIOS:
        idents_1 = sorted(ident for ident, _, _ in assignment_1[split])
        idents_2 = sorted(ident for ident, _, _ in assignment_2[split])
        assert idents_1 == idents_2


def test_class_counts_reported_correctly():
    items = _make_items(20, 10)
    assignment = group_stratified_split(items, _RATIOS, seed=42)
    summary = summarize_split(assignment)

    total_a = sum(s["class_counts"].get("a", 0) for s in summary.values())
    total_b = sum(s["class_counts"].get("b", 0) for s in summary.values())
    assert total_a == 20
    assert total_b == 10
    assert sum(s["count"] for s in summary.values()) == 30


def test_verification_catches_deliberate_violation():
    manifest_rows = [
        {"filename": "x1", "split": "train"},
        {"filename": "x2", "split": "test"},  # same group as x1, but placed in a different split
    ]
    groups = {
        "bad_group": {"members": ["x1", "x2"], "category": "confirmed_visual_duplicate", "size": 2},
    }
    result = verify_no_cross_split_leakage(manifest_rows, groups)
    assert result["confirmed_duplicate_group_violations"] == 1
    assert "bad_group" in result["offending_groups"]["confirmed_group"]


def test_valid_split_passes_verification():
    items = _make_items(20, 20, group_of={"a0": "dup_group", "a1": "dup_group"})
    assignment = group_stratified_split(items, _RATIOS, seed=42)

    manifest_rows = [
        {"filename": ident, "split": split}
        for split, members in assignment.items()
        for ident, _, _ in members
    ]
    groups = {"dup_group": {"members": ["a0", "a1"], "category": "confirmed_visual_duplicate", "size": 2}}

    result = verify_no_cross_split_leakage(manifest_rows, groups)
    assert result["exact_duplicate_violations"] == 0
    assert result["confirmed_duplicate_group_violations"] == 0
    assert result["near_duplicate_group_violations"] == 0
