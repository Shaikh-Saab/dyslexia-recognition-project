"""Pre-flight step (required before any Gemini API call, per the pre-registered
research plan): build and hard-verify the mapping from the CNN's leakage-free
test split to the original raw Mendeley dataset files.

data/processed_leakage_free/test/{class}/*.jpg is used for CNN evaluation;
this script maps each of those 37 filenames to its counterpart in
data/raw/Dataset_Dysgraphia_Handwriting/{Raw Class}/, and hard-stops (raises,
writes nothing further) on any filename that is missing, ambiguous,
duplicated, class-mismatched, or byte-different from its processed copy.

Read-only against both directories. Modifies nothing in data/raw/ or
data/processed_leakage_free/ (protected, per project convention).

Run from backend/ with the venv active:
    python -m ml.data_prep.build_mendeley_test_mapping
"""

import hashlib
import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PROCESSED_TEST_DIR = _REPO_ROOT / "data" / "processed_leakage_free" / "test"
_RAW_DIR = _REPO_ROOT / "data" / "raw" / "Dataset_Dysgraphia_Handwriting"
_OUTPUT_DIR = _REPO_ROOT / "results" / "gemini_mendeley_evaluation"

_CLASS_TO_RAW_FOLDER = {
    "low_potential_dysgraphia": "Low Potential Dysgraphia",
    "potential_dysgraphia": "Potential Dysgraphia",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_mapping() -> list[dict]:
    rows = []
    seen_raw_paths: dict[str, str] = {}  # raw_path -> processed filename that claimed it, to catch duplicates

    for class_name, raw_folder in _CLASS_TO_RAW_FOLDER.items():
        processed_class_dir = _PROCESSED_TEST_DIR / class_name
        if not processed_class_dir.exists():
            raise SystemExit(f"STOPPING: expected processed test class directory does not exist: {processed_class_dir}")

        for processed_path in sorted(processed_class_dir.glob("*.jpg")):
            filename = processed_path.name
            raw_class_dir = _RAW_DIR / raw_folder
            candidates = list(raw_class_dir.glob(filename))  # exact-name match within the correct raw class folder

            if len(candidates) == 0:
                # Check whether it exists under the WRONG raw class folder -- that would indicate a
                # class-label mismatch between the processed split and the raw source, not just a missing file.
                other_raw_folder = [f for f in _CLASS_TO_RAW_FOLDER.values() if f != raw_folder][0]
                wrong_class_candidates = list((_RAW_DIR / other_raw_folder).glob(filename))
                if wrong_class_candidates:
                    raise SystemExit(
                        f"STOPPING: class mismatch -- '{filename}' is labeled '{class_name}' in the processed "
                        f"test split but only found under raw class '{other_raw_folder}'."
                    )
                raise SystemExit(f"STOPPING: missing mapping -- no raw file found for '{filename}' under '{raw_class_dir}'.")

            if len(candidates) > 1:
                raise SystemExit(f"STOPPING: ambiguous mapping -- multiple raw files match '{filename}' under '{raw_class_dir}': {candidates}")

            raw_path = candidates[0]
            raw_path_str = str(raw_path)
            if raw_path_str in seen_raw_paths:
                raise SystemExit(
                    f"STOPPING: duplicate mapping -- raw file '{raw_path}' is already claimed by "
                    f"'{seen_raw_paths[raw_path_str]}', now also claimed by '{filename}'."
                )
            seen_raw_paths[raw_path_str] = filename

            processed_hash = _sha256(processed_path)
            raw_hash = _sha256(raw_path)
            if processed_hash != raw_hash:
                raise SystemExit(
                    f"STOPPING: byte mismatch -- '{filename}' differs between the processed test split and the "
                    f"raw source ({processed_hash} vs {raw_hash}). Refusing to proceed with a file that may "
                    f"have been altered."
                )

            rows.append({
                "filename": filename,
                "class_name": class_name,
                "processed_test_path": str(processed_path.relative_to(_REPO_ROOT)),
                "raw_path": str(raw_path.relative_to(_REPO_ROOT)),
                "sha256": processed_hash,
            })

    return rows


def main() -> None:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = build_mapping()

    n_potential = sum(1 for r in rows if r["class_name"] == "potential_dysgraphia")
    n_low = sum(1 for r in rows if r["class_name"] == "low_potential_dysgraphia")
    print(f"Verified {len(rows)} filename mappings ({n_potential} potential_dysgraphia, {n_low} low_potential_dysgraphia).")
    print("All raw<->processed pairs are byte-identical; no missing, ambiguous, duplicated, or class-mismatched files.")

    inventory = {
        "n_total": len(rows),
        "n_potential_dysgraphia": n_potential,
        "n_low_potential_dysgraphia": n_low,
        "all_byte_identical_to_raw": True,
        "mappings": rows,
    }
    with open(_OUTPUT_DIR / "filename_mapping.json", "w", encoding="utf-8") as f:
        json.dump(inventory, f, indent=2)
    print(f"Wrote {_OUTPUT_DIR / 'filename_mapping.json'}")


if __name__ == "__main__":
    main()
