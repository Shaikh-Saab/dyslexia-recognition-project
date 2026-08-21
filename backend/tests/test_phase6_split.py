import csv
import hashlib
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_RESULTS_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"
_SPLIT_MANIFEST = _RESULTS_DIR / "split_manifest.csv"

_PROXY_GROUPS = {
    "group_tutorial_account": ["Normal_20.jpg", "Normal_22.jpg", "Normal_23.jpg"],
    "group_near_dup_shark": ["dysgraphia_9.png", "dysgraphia_17.png"],
}


def _read_manifest() -> list[dict]:
    with open(_SPLIT_MANIFEST, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_split_manifest_exists():
    assert _SPLIT_MANIFEST.exists(), "run ml.data_prep.build_phase6_external_split first"


def test_proxy_groups_stay_together():
    rows = _read_manifest()
    split_by_filename = {r["filename"]: r["split"] for r in rows}
    for group_id, members in _PROXY_GROUPS.items():
        splits = {split_by_filename[m] for m in members if m in split_by_filename}
        assert len(splits) <= 1, f"{group_id} members split across dev/held_out: {splits}"


def test_no_cross_split_group_leakage():
    from ml.data_prep.group_split import verify_no_cross_split_leakage

    rows = _read_manifest()
    manifest_rows = [{"filename": r["filename"], "split": r["split"]} for r in rows]
    groups: dict[str, dict] = {}
    for r in rows:
        gid = r["group_id"]
        groups.setdefault(gid, {"members": [], "category": "proxy_source_group" if gid in _PROXY_GROUPS else "singleton"})
        groups[gid]["members"].append(r["filename"])

    result = verify_no_cross_split_leakage(manifest_rows, groups)
    assert result["exact_duplicate_violations"] == 0
    assert result["confirmed_duplicate_group_violations"] == 0
    assert result["near_duplicate_group_violations"] == 0


def test_split_is_deterministic():
    from ml.data_prep.build_phase6_external_split import build_inventory_and_split

    result_1 = build_inventory_and_split()
    result_2 = build_inventory_and_split()

    split_1 = {(f, c, g): split for split, members in result_1["assignment"].items() for f, c, g in members for split in [split]}
    split_2 = {(f, c, g): split for split, members in result_2["assignment"].items() for f, c, g in members for split in [split]}
    assert split_1 == split_2


def test_held_out_filenames_never_appear_in_any_phase6_train_directory():
    rows = _read_manifest()
    held_out_stems = {Path(r["filename"]).stem for r in rows if r["split"] == "held_out"}
    assert held_out_stems, "expected at least one held-out image"

    for variant in ("b", "c", "d", "d_aug"):
        train_dir = _REPO_ROOT / "data" / f"processed_phase6_{variant}" / "train"
        if not train_dir.exists():
            continue
        for class_dir in train_dir.iterdir():
            if not class_dir.is_dir():
                continue
            for file_path in class_dir.glob("ext_*"):
                for stem in held_out_stems:
                    assert not file_path.name.startswith(f"ext_{stem}_"), (
                        f"held-out source {stem} leaked into training file {file_path}"
                    )


def test_raw_data_and_baseline_checkpoint_unchanged():
    def sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    checkpoint = _REPO_ROOT / "models" / "cnn" / "handwriting_cnn_leakage_free_best.pt"
    lpd_sample = _REPO_ROOT / "data" / "raw" / "Dataset_Dysgraphia_Handwriting" / "Low Potential Dysgraphia" / "LPD (1).jpg"
    pd_sample = _REPO_ROOT / "data" / "raw" / "Dataset_Dysgraphia_Handwriting" / "Potential Dysgraphia" / "PD (1).jpg"

    assert sha256(checkpoint) == "d0a47646d233d00ec044ac4c09d4430c488094a96cc7233701c181f72bc5901d"
    assert sha256(lpd_sample) == "9f03f138d15a25235036565da503abf81611c3e049308da2a8dba0ced05b142f"
    assert sha256(pd_sample) == "0fad1e9f19a96db70762f0b9291aa5433e493cea10becd1620afc35cc3c18492"


def test_phase6_checkpoint_filenames_are_distinct():
    with open(_REPO_ROOT / "configs" / "dataset_config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    keys = ["handwriting", "handwriting_leakage_free", "handwriting_phase6_b", "handwriting_phase6_c", "handwriting_phase6_d", "handwriting_phase6_d_augmented"]
    checkpoint_filenames = [cfg[k]["checkpoint_filename"] for k in keys]
    assert len(checkpoint_filenames) == len(set(checkpoint_filenames)), f"duplicate checkpoint filenames: {checkpoint_filenames}"


def test_deterministic_inference_on_baseline_checkpoint():
    from ml.cnn.inference import predict_image

    checkpoint = str(_REPO_ROOT / "models" / "cnn" / "handwriting_cnn_leakage_free_best.pt")
    sample = _REPO_ROOT / "data" / "processed_leakage_free" / "test"
    first_class_dir = next(d for d in sorted(sample.iterdir()) if d.is_dir())
    image_path = next(first_class_dir.glob("*.jpg"))
    image_bytes = image_path.read_bytes()

    result_1 = predict_image(image_bytes, checkpoint_path=checkpoint)
    result_2 = predict_image(image_bytes, checkpoint_path=checkpoint)

    assert result_1.predicted_class == result_2.predicted_class
    assert result_1.confidence == result_2.confidence
