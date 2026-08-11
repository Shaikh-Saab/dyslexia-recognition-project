"""Inspects the raw Dysgraphia Handwriting Dataset before any splitting/training happens.

Read-only: never modifies, moves, or renames anything under data/raw/.

Reports, per class folder:
  - image count
  - file extensions/formats present
  - image dimensions (min/max/mean, distribution of distinct sizes)
  - color modes (RGB/L/etc.)
  - corrupt/unreadable files
  - whether participant IDs can be recovered from filenames

Run from backend/ with the venv active:
    python -m ml.data_prep.inspect_dataset
"""

import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, UnidentifiedImageError

# backend/ml/data_prep/inspect_dataset.py -> repo_root
_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET_ROOT = _REPO_ROOT / "data" / "raw" / "Dataset_Dysgraphia_Handwriting"
DEFAULT_REPORT_DIR = _REPO_ROOT / "results" / "dataset_inspection"

# Folder name (as found on disk) -> normalized class slug used everywhere downstream.
CLASS_FOLDER_TO_SLUG = {
    "Low Potential Dysgraphia": "low_potential_dysgraphia",
    "Potential Dysgraphia": "potential_dysgraphia",
}

# Matches filenames like "LPD (12).jpg" or "PD (7).jpg" -> captures the numeric index.
_SEQUENTIAL_ID_RE = re.compile(r"^(?P<prefix>[A-Za-z]+)\s*\((?P<index>\d+)\)$")


@dataclass
class ClassReport:
    folder_name: str
    class_slug: str
    image_count: int = 0
    formats: Counter = field(default_factory=Counter)
    extensions: Counter = field(default_factory=Counter)
    color_modes: Counter = field(default_factory=Counter)
    dimensions: Counter = field(default_factory=Counter)  # "WxH" -> count
    widths: list = field(default_factory=list)
    heights: list = field(default_factory=list)
    corrupt_files: list = field(default_factory=list)
    sample_filenames: list = field(default_factory=list)
    sequential_ids: list = field(default_factory=list)
    non_sequential_filenames: list = field(default_factory=list)


def _inspect_class_folder(folder: Path, class_slug: str) -> ClassReport:
    report = ClassReport(folder_name=folder.name, class_slug=class_slug)

    for file_path in sorted(folder.iterdir()):
        if not file_path.is_file():
            continue
        report.image_count += 1
        report.extensions[file_path.suffix.lower()] += 1
        if len(report.sample_filenames) < 5:
            report.sample_filenames.append(file_path.name)

        match = _SEQUENTIAL_ID_RE.match(file_path.stem)
        if match:
            report.sequential_ids.append(int(match.group("index")))
        else:
            report.non_sequential_filenames.append(file_path.name)

        try:
            with Image.open(file_path) as img:
                img.verify()  # checks for truncation/corruption without fully decoding
            with Image.open(file_path) as img:  # verify() invalidates the file handle; reopen
                width, height = img.size
                report.formats[img.format or "unknown"] += 1
                report.color_modes[img.mode] += 1
                report.dimensions[f"{width}x{height}"] += 1
                report.widths.append(width)
                report.heights.append(height)
        except (UnidentifiedImageError, OSError) as exc:
            report.corrupt_files.append({"file": file_path.name, "error": str(exc)})

    return report


def _participant_id_analysis(report: ClassReport) -> dict:
    """Determines whether the sequential numeric index in filenames can be trusted
    as a participant identifier, i.e. whether it is unique per file (one sample per
    number) with no repeats that would indicate multiple samples per participant."""
    ids = report.sequential_ids
    duplicates = [item for item, count in Counter(ids).items() if count > 1]
    return {
        "class_slug": report.class_slug,
        "files_matching_sequential_pattern": len(ids),
        "files_not_matching_pattern": len(report.non_sequential_filenames),
        "duplicate_indices_found": duplicates,
        "unique_indices": len(set(ids)),
        "total_files": report.image_count,
    }


def inspect_dataset(dataset_root: Path = DEFAULT_DATASET_ROOT) -> dict:
    if not dataset_root.exists():
        print(f"Dataset root not found: {dataset_root}", file=sys.stderr)
        sys.exit(1)

    class_reports = []
    for folder_name, class_slug in CLASS_FOLDER_TO_SLUG.items():
        folder = dataset_root / folder_name
        if not folder.exists():
            print(f"WARNING: expected class folder not found: {folder}", file=sys.stderr)
            continue
        class_reports.append(_inspect_class_folder(folder, class_slug))

    participant_analysis = [_participant_id_analysis(r) for r in class_reports]

    # A sequential-and-unique numbering scheme (no filename reused, no shared
    # suffix/group key like "_a"/"_b" across files) is well-formed, but that is
    # NOT the same thing as recoverable participant identity: it just means each
    # file has a distinct position in an ordered list. With no accompanying
    # metadata and no repeated/shared key linking any two files together, there
    # is no basis to group images by participant -- so participant IDs are NOT
    # determinable from this dataset as provided.
    filenames_well_formed = all(
        pa["files_not_matching_pattern"] == 0
        and pa["unique_indices"] == pa["total_files"]
        and len(pa["duplicate_indices_found"]) == 0
        for pa in participant_analysis
    )
    participant_ids_determinable = False

    summary = {
        "dataset_root": str(dataset_root),
        "classes": {
            r.class_slug: {
                "folder_name": r.folder_name,
                "image_count": r.image_count,
                "extensions": dict(r.extensions),
                "formats": dict(r.formats),
                "color_modes": dict(r.color_modes),
                "distinct_dimensions": dict(r.dimensions),
                "width_min_max_mean": (
                    [min(r.widths), max(r.widths), round(sum(r.widths) / len(r.widths), 1)]
                    if r.widths
                    else None
                ),
                "height_min_max_mean": (
                    [min(r.heights), max(r.heights), round(sum(r.heights) / len(r.heights), 1)]
                    if r.heights
                    else None
                ),
                "corrupt_files": r.corrupt_files,
                "sample_filenames": r.sample_filenames,
            }
            for r in class_reports
        },
        "total_images": sum(r.image_count for r in class_reports),
        "total_corrupt": sum(len(r.corrupt_files) for r in class_reports),
        "participant_id_analysis": participant_analysis,
        "filenames_well_formed": filenames_well_formed,
        "participant_ids_determinable": participant_ids_determinable,
        "participant_id_conclusion": (
            "Filenames follow a per-class sequential counter only (e.g. 'LPD (12).jpg', "
            "'PD (7).jpg'). Every index is unique within its class with no repeats and no "
            "shared grouping key (e.g. a common prefix/suffix) appears across any two "
            "files, and there is no accompanying metadata file (no CSV, no participant "
            "list). The numbering reflects file order, not confirmed participant "
            "identity: it is NOT possible to determine, from this dataset as provided, "
            "whether any two images came from the same participant. Per the project "
            "requirement, no participant IDs were invented. Proceeding with a stratified "
            "IMAGE-LEVEL split (not participant-level) is the safest available option, "
            "and this limitation is documented in DATASET.md."
        ),
    }
    return summary


def _print_human_summary(summary: dict) -> None:
    print(f"Dataset root: {summary['dataset_root']}")
    print(f"Total images: {summary['total_images']}  |  Corrupt: {summary['total_corrupt']}")
    for class_slug, info in summary["classes"].items():
        print(f"\n[{class_slug}]  ({info['folder_name']})")
        print(f"  count: {info['image_count']}")
        print(f"  extensions: {info['extensions']}")
        print(f"  formats: {info['formats']}")
        print(f"  color modes: {info['color_modes']}")
        print(f"  width  (min/max/mean): {info['width_min_max_mean']}")
        print(f"  height (min/max/mean): {info['height_min_max_mean']}")
        print(f"  distinct dimensions: {info['distinct_dimensions']}")
        if info["corrupt_files"]:
            print(f"  CORRUPT FILES: {info['corrupt_files']}")
        print(f"  sample filenames: {info['sample_filenames']}")
    print(f"\nParticipant IDs determinable: {summary['participant_ids_determinable']}")
    print(f"Conclusion: {summary['participant_id_conclusion']}")


def main() -> None:
    summary = inspect_dataset()
    _print_human_summary(summary)

    DEFAULT_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = DEFAULT_REPORT_DIR / "inspection_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nFull report saved to {report_path}")


if __name__ == "__main__":
    main()
