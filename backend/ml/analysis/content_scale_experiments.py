"""Phase 5 content-scale-aware preprocessing investigation.

Empirically tests three candidate input-representation approaches --
line/region cropping (Case A), sliding-window inference (Case B), and
multi-scale inference (Case C) -- against the current full-image baseline,
using the FROZEN leakage-controlled checkpoint
(models/cnn/handwriting_cnn_leakage_free_best.pt) and the UNCHANGED
production preprocessing pipeline for every crop/window/scale variant.

This is a measurement script: no retraining, no architecture change, no
production preprocessing change. Reuses ml.analysis.domain_shift_audit
(Phase 3), ml.analysis.external_evaluation (Phase 4), and
ml.analysis.content_scale_utils/perturbation_utils rather than duplicating
logic.

Success is never defined as "more images predicted potential_dysgraphia."
It is defined as: reduced flip rate / probability instability vs. baseline,
internal-test performance preserved, and content-scale measurements moving
closer to the training distribution's profile.

Run from backend/ with the venv active:
    python -m ml.analysis.content_scale_experiments
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image, ImageDraw
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score

from ml.analysis.content_scale_utils import (
    aggregate_predictions,
    content_occupancy_fraction,
    detect_line_bands,
    final_pipeline_content_occupancy,
    group_bands_into_regions,
    scale_variants,
    sliding_windows,
)
from ml.analysis.domain_shift_audit import _CHECKPOINT_PATH, _load_test_images, _run_baseline, _tensor_to_image
from ml.analysis.external_evaluation import EXACT_DUPLICATE_EXCLUSIONS, _collect_external_files
from ml.analysis.perturbation_utils import custom_pipeline, predict_batch
from ml.cnn.model import build_model
from ml.cnn.preprocessing import (
    _autocrop_to_content,
    _letterbox_resize,
    _maybe_invert,
    _normalize_contrast,
    _normalize_polarity,
    build_eval_transform,
)
from ml.config_loader import load_model_config

_REPO_ROOT = Path(__file__).resolve().parents[3]
_RESULTS_DIR = _REPO_ROOT / "results" / "phase5_content_scale"
_IMAGE_SIZE = (224, 224)


def _cfg() -> dict:
    return load_model_config()["content_scale_experiments"]


# ---------------------------------------------------------------------------
# Dataset loading -- normalized to a common item shape for both datasets
# ---------------------------------------------------------------------------


def _load_internal_items() -> list[dict]:
    return [{"filename": filename, "image": image, "label": label, "folder": None} for image, label, filename in _load_test_images()]


def _load_external_items() -> list[dict]:
    excluded = {excluded for excluded, _, _ in EXACT_DUPLICATE_EXCLUSIONS}
    items = []
    for path, folder in _collect_external_files():
        if path.name in excluded:
            continue
        try:
            image = Image.open(path).convert("RGB")
        except Exception:  # noqa: BLE001
            continue
        items.append({"filename": path.name, "image": image, "label": None, "folder": folder})
    return items


# ---------------------------------------------------------------------------
# Baseline
# ---------------------------------------------------------------------------


def _predict_single(model, image: Image.Image) -> tuple[int, float]:
    tensor = build_eval_transform()(image)
    with torch.no_grad():
        probs = torch.softmax(model(tensor.unsqueeze(0)), dim=1).squeeze(0)
    return int(torch.argmax(probs).item()), float(probs[1].item())


def _run_external_baseline(model, items: list[dict]) -> dict:
    per_image = []
    preds, probs = [], []
    for item in items:
        pred, prob = _predict_single(model, item["image"])
        preds.append(pred)
        probs.append(prob)
        per_image.append({"filename": item["filename"], "folder": item["folder"], "predicted_label": pred, "positive_class_probability": prob})
    return {"per_image": per_image, "preds": np.array(preds), "pos_probs": np.array(probs)}


# ---------------------------------------------------------------------------
# Shared stats helpers
# ---------------------------------------------------------------------------


def _flip_and_prob_stats(baseline_preds, variant_preds, baseline_probs, variant_probs) -> dict:
    baseline_preds, variant_preds = np.asarray(baseline_preds), np.asarray(variant_preds)
    baseline_probs, variant_probs = np.asarray(baseline_probs), np.asarray(variant_probs)
    deltas = np.abs(variant_probs - baseline_probs)
    return {
        "flip_rate": float((baseline_preds != variant_preds).mean()),
        "mean_abs_prob_delta": float(deltas.mean()),
        "median_abs_prob_delta": float(np.median(deltas)),
        "max_abs_prob_delta": float(deltas.max()),
        "predicted_positive_percentage": float(variant_preds.mean()),
    }


def _internal_metrics(labels, preds, probs) -> dict:
    return {
        "accuracy": float(accuracy_score(labels, preds)),
        "precision": float(precision_score(labels, preds, zero_division=0)),
        "recall": float(recall_score(labels, preds, zero_division=0)),
        "f1_score": float(f1_score(labels, preds, zero_division=0)),
        "roc_auc": float(roc_auc_score(labels, probs)) if len(set(labels)) == 2 else None,
    }


def _predict_crops(model, crops: list[Image.Image]) -> tuple[list[int], list[float]]:
    tensors = [build_eval_transform()(crop) for crop in crops]
    preds, probs = predict_batch(model, tensors)
    return [int(p) for p in preds], [float(p) for p in probs]


# ---------------------------------------------------------------------------
# Case A: line-group cropping
# ---------------------------------------------------------------------------


def _run_case_a(model, items: list[dict], cfg: dict) -> dict:
    results = {}
    for lines_per_region in cfg["case_a_lines_per_region"]:
        per_image = []
        for item in items:
            bands, normalized = detect_line_bands(item["image"], cfg["line_band_threshold_fraction"])
            regions = group_bands_into_regions(bands, lines_per_region, pad_frac=0.15, image_height=normalized.height)
            regions = regions[: cfg["max_regions_per_image"]]
            crops = [normalized.crop((0, y0, normalized.width, y1)) for y0, y1 in regions if y1 > y0]
            if not crops:
                crops, regions = [normalized], [(0, normalized.height)]

            preds, probs = _predict_crops(model, crops)
            aggregates = {method: aggregate_predictions(probs, preds, method) for method in cfg["aggregation_methods"]}

            per_image.append(
                {
                    "filename": item["filename"],
                    "n_bands_detected": len(bands),
                    "n_regions": len(crops),
                    "regions": [
                        {
                            "y0": y0, "y1": y1, "predicted_label": p, "positive_class_probability": pr,
                            "content_occupancy": content_occupancy_fraction(crop),
                            "aspect_ratio": crop.width / crop.height if crop.height else None,
                        }
                        for (y0, y1), crop, p, pr in zip(regions, crops, preds, probs)
                    ],
                    "aggregates": {method: {"predicted_label": p, "positive_class_probability": pr} for method, (p, pr) in aggregates.items()},
                }
            )
        results[f"{lines_per_region}_lines"] = per_image
    return results


# ---------------------------------------------------------------------------
# Case B: sliding window
# ---------------------------------------------------------------------------


def _run_case_b(model, items: list[dict], cfg: dict) -> dict:
    results = {}
    for window_height_lines in cfg["case_b_window_height_lines"]:
        for overlap in cfg["case_b_overlap_fractions"]:
            key = f"window_{window_height_lines}lines_overlap_{overlap}"
            per_image = []
            for item in items:
                bands, normalized = detect_line_bands(item["image"], cfg["line_band_threshold_fraction"])
                avg_band_height = float(np.mean([y1 - y0 for y0, y1 in bands])) if bands else 0.0
                windows = sliding_windows(
                    normalized.height, avg_band_height, window_height_lines, overlap, max_windows=cfg["max_regions_per_image"]
                )
                crops = [normalized.crop((0, y0, normalized.width, y1)) for y0, y1 in windows if y1 > y0]
                if not crops:
                    crops, windows = [normalized], [(0, normalized.height)]

                preds, probs = _predict_crops(model, crops)
                aggregates = {method: aggregate_predictions(probs, preds, method) for method in cfg["aggregation_methods"]}

                per_image.append(
                    {
                        "filename": item["filename"],
                        "n_windows": len(crops),
                        "windows": [
                            {"y0": y0, "y1": y1, "predicted_label": p, "positive_class_probability": pr}
                            for (y0, y1), p, pr in zip(windows, preds, probs)
                        ],
                        "aggregates": {method: {"predicted_label": p, "positive_class_probability": pr} for method, (p, pr) in aggregates.items()},
                    }
                )
            results[key] = per_image
    return results


# ---------------------------------------------------------------------------
# Case C1: naive whole-image pre-resize (expected to be neutralized -- verify, don't assume)
# ---------------------------------------------------------------------------


def _run_case_c1(model, items: list[dict], cfg: dict) -> dict:
    results = {}
    for factor in cfg["case_c1_naive_scale_factors"]:
        per_image = []
        for item in items:
            variants = scale_variants(item["image"], [factor])
            scaled = variants[factor]
            pred, prob = _predict_single(model, scaled)
            occupancy = final_pipeline_content_occupancy(scaled, _IMAGE_SIZE, fill_fraction=1.0)
            per_image.append({"filename": item["filename"], "predicted_label": pred, "positive_class_probability": prob, "final_content_occupancy": occupancy})
        results[f"scale_{factor}"] = per_image
    return results


# ---------------------------------------------------------------------------
# Case C2: fill_fraction sweep (the lever confirmed effective in Phase 3/4)
# ---------------------------------------------------------------------------


def _run_case_c2(model, items: list[dict], cfg: dict) -> dict:
    results = {}
    for fill_fraction in cfg["case_c2_fill_fractions"]:
        per_image = []
        for item in items:
            steps = [
                _maybe_invert,
                _normalize_polarity,
                _autocrop_to_content,
                _normalize_contrast,
                lambda img, f=fill_fraction: _letterbox_resize(img, _IMAGE_SIZE, fill_fraction=f),
            ]
            tensor = custom_pipeline(item["image"], steps)
            with torch.no_grad():
                probs = torch.softmax(model(tensor.unsqueeze(0)), dim=1).squeeze(0)
            pred, prob = int(torch.argmax(probs).item()), float(probs[1].item())
            occupancy = final_pipeline_content_occupancy(item["image"], _IMAGE_SIZE, fill_fraction=fill_fraction)
            per_image.append({"filename": item["filename"], "predicted_label": pred, "positive_class_probability": prob, "final_content_occupancy": occupancy})
        results[f"fill_fraction_{fill_fraction}"] = per_image
    return results


# ---------------------------------------------------------------------------
# Summaries (dataset-level, comparing every case's aggregation methods to baseline)
# ---------------------------------------------------------------------------


def _summarize_region_case(case_results: dict, baseline_preds, baseline_probs, filenames: list[str], agg_methods: list[str], labels=None) -> dict:
    baseline_by_filename = dict(zip(filenames, zip(baseline_preds, baseline_probs)))
    labels_by_filename = dict(zip(filenames, labels)) if labels is not None else None

    summary = {}
    for config_name, per_image in case_results.items():
        summary[config_name] = {}
        for method in agg_methods:
            variant_preds, variant_probs, ordered_labels, base_preds, base_probs = [], [], [], [], []
            for record in per_image:
                agg = record["aggregates"][method]
                variant_preds.append(agg["predicted_label"])
                variant_probs.append(agg["positive_class_probability"])
                b_pred, b_prob = baseline_by_filename[record["filename"]]
                base_preds.append(b_pred)
                base_probs.append(b_prob)
                if labels_by_filename is not None:
                    ordered_labels.append(labels_by_filename[record["filename"]])

            stats = _flip_and_prob_stats(base_preds, variant_preds, base_probs, variant_probs)
            if labels_by_filename is not None:
                stats["internal_metrics"] = _internal_metrics(ordered_labels, variant_preds, variant_probs)
            summary[config_name][method] = stats
    return summary


def _summarize_single_case(case_results: dict, baseline_preds, baseline_probs, filenames: list[str], labels=None) -> dict:
    baseline_by_filename = dict(zip(filenames, zip(baseline_preds, baseline_probs)))
    labels_by_filename = dict(zip(filenames, labels)) if labels is not None else None

    summary = {}
    for config_name, per_image in case_results.items():
        variant_preds = [r["predicted_label"] for r in per_image]
        variant_probs = [r["positive_class_probability"] for r in per_image]
        base_preds = [baseline_by_filename[r["filename"]][0] for r in per_image]
        base_probs = [baseline_by_filename[r["filename"]][1] for r in per_image]
        occupancies = [r["final_content_occupancy"] for r in per_image]

        stats = _flip_and_prob_stats(base_preds, variant_preds, base_probs, variant_probs)
        stats["mean_final_content_occupancy"] = float(np.mean(occupancies))
        stats["std_final_content_occupancy"] = float(np.std(occupancies))
        if labels_by_filename is not None:
            ordered_labels = [labels_by_filename[r["filename"]] for r in per_image]
            stats["internal_metrics"] = _internal_metrics(ordered_labels, variant_preds, variant_probs)
        summary[config_name] = stats
    return summary


def _check_case_c1_neutralization(c1_summary: dict) -> dict:
    occupancies = [s["mean_final_content_occupancy"] for s in c1_summary.values()]
    spread = max(occupancies) - min(occupancies)
    neutralized = spread < 0.02
    return {
        "occupancy_by_scale_factor": {k: v["mean_final_content_occupancy"] for k, v in c1_summary.items()},
        "occupancy_spread": spread,
        "neutralized_by_pipeline": neutralized,
        "interpretation": (
            "Case C1's naive pre-resize does NOT constitute a meaningful content-scale intervention -- "
            "measured final 224x224 content occupancy is effectively constant across all tested scale "
            "factors (spread < 2 percentage points), confirming the autocrop+letterbox pipeline "
            "neutralizes the pre-resize scale change. Any flip-rate/probability instability reported "
            "for Case C1 reflects resolution/interpolation artifacts, not genuine content-scale sensitivity."
            if neutralized else
            "Measured final content occupancy varies meaningfully across scale factors -- Case C1 DID "
            "produce a genuine content-scale change; its flip-rate/probability results below can be "
            "interpreted as evidence about content-scale sensitivity."
        ),
    }


# ---------------------------------------------------------------------------
# Visual comparison grid
# ---------------------------------------------------------------------------


def _build_visual_grid(model, items: list[dict], cfg: dict, path: Path, n_examples: int = 3) -> None:
    thumb_size, label_h = 200, 60
    cell_w, cell_h = thumb_size, thumb_size + label_h
    n_cols = 6
    examples = items[:n_examples]
    sheet = Image.new("RGB", (cell_w * n_cols, cell_h * len(examples)), (30, 30, 30))
    draw = ImageDraw.Draw(sheet)

    for row, item in enumerate(examples):
        image = item["image"]
        pred_b, prob_b = _predict_single(model, image)
        baseline_tensor = build_eval_transform()(image)

        bands, normalized = detect_line_bands(image, cfg["line_band_threshold_fraction"])
        case_a_regions = group_bands_into_regions(bands, 3, pad_frac=0.15, image_height=normalized.height)
        if case_a_regions:
            y0, y1 = case_a_regions[0]
            case_a_crop = normalized.crop((0, y0, normalized.width, y1))
        else:
            case_a_crop = normalized
        pred_a, prob_a = _predict_single(model, case_a_crop)

        avg_band_height = float(np.mean([y1 - y0 for y0, y1 in bands])) if bands else 0.0
        windows = sliding_windows(normalized.height, avg_band_height, 3, 0.25, max_windows=cfg["max_regions_per_image"])
        if windows:
            wy0, wy1 = windows[0]
            case_b_crop = normalized.crop((0, wy0, normalized.width, wy1))
        else:
            case_b_crop = normalized
        pred_b2, prob_b2 = _predict_single(model, case_b_crop)

        scaled = scale_variants(image, [2.0])[2.0]
        pred_c1, prob_c1 = _predict_single(model, scaled)
        occ_c1 = final_pipeline_content_occupancy(scaled, _IMAGE_SIZE, fill_fraction=1.0)

        occ_c2 = final_pipeline_content_occupancy(image, _IMAGE_SIZE, fill_fraction=0.7)
        steps = [_maybe_invert, _normalize_polarity, _autocrop_to_content, _normalize_contrast, lambda img: _letterbox_resize(img, _IMAGE_SIZE, fill_fraction=0.7)]
        tensor_c2 = custom_pipeline(image, steps)
        with torch.no_grad():
            probs_c2 = torch.softmax(model(tensor_c2.unsqueeze(0)), dim=1).squeeze(0)
        pred_c2, prob_c2 = int(torch.argmax(probs_c2).item()), float(probs_c2[1].item())

        cells = [
            ("original", image, f"{item['filename'][:18]}"),
            ("baseline", _tensor_to_image(baseline_tensor), f"pred={pred_b} p={prob_b:.2f}"),
            ("case_a_3line", _tensor_to_image(build_eval_transform()(case_a_crop)), f"pred={pred_a} p={prob_a:.2f}"),
            ("case_b_window", _tensor_to_image(build_eval_transform()(case_b_crop)), f"pred={pred_b2} p={prob_b2:.2f}"),
            ("case_c1_scale2x", _tensor_to_image(build_eval_transform()(scaled)), f"pred={pred_c1} p={prob_c1:.2f} occ={occ_c1:.2f}"),
            ("case_c2_fill0.7", _tensor_to_image(tensor_c2), f"pred={pred_c2} p={prob_c2:.2f} occ={occ_c2:.2f}"),
        ]
        for col, (name, cell_image, caption) in enumerate(cells):
            thumb = cell_image.copy().convert("RGB")
            thumb.thumbnail((thumb_size, thumb_size))
            x, y = col * cell_w, row * cell_h
            sheet.paste(thumb, (x, y))
            draw.text((x + 2, y + thumb_size + 2), f"{name}\n{caption}", fill=(255, 255, 255))

    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    _RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    cfg = _cfg()

    print("Loading frozen leakage-controlled model...")
    model = build_model(str(_CHECKPOINT_PATH))
    model.eval()

    print("Loading internal test set + external evaluation set...")
    internal_raw = _load_test_images()
    internal_items = _load_internal_items()
    external_items = _load_external_items()
    print(f"  internal: {len(internal_items)}  external: {len(external_items)}")

    print("=== Baseline ===")
    internal_baseline = _run_baseline(model, internal_raw)
    if internal_baseline["reproduces_phase2_reported_metrics"] is False:
        raise SystemExit("STOPPING: internal baseline does not reproduce prior reported metrics.")
    external_baseline = _run_external_baseline(model, external_items)
    print(f"  internal accuracy={internal_baseline['metrics']['accuracy']:.4f} (reproduces prior: {internal_baseline['reproduces_phase2_reported_metrics']})")

    baseline_predictions = {
        "internal": {"metrics": internal_baseline["metrics"], "per_image": internal_baseline["per_image"]},
        "external": {"per_image": external_baseline["per_image"]},
    }
    with open(_RESULTS_DIR / "baseline_predictions.json", "w", encoding="utf-8") as f:
        json.dump(baseline_predictions, f, indent=2)

    internal_filenames = [r["filename"] for r in internal_baseline["per_image"]]
    internal_labels = [item["label"] for item in internal_items]
    external_filenames = [r["filename"] for r in external_baseline["per_image"]]

    print("=== Case A: line-group cropping ===")
    case_a_internal = _run_case_a(model, internal_items, cfg)
    case_a_external = _run_case_a(model, external_items, cfg)
    with open(_RESULTS_DIR / "line_group_predictions.json", "w", encoding="utf-8") as f:
        json.dump({"internal": case_a_internal, "external": case_a_external}, f, indent=2)
    case_a_internal_summary = _summarize_region_case(case_a_internal, internal_baseline["preds"], internal_baseline["pos_probs"], internal_filenames, cfg["aggregation_methods"], internal_labels)
    case_a_external_summary = _summarize_region_case(case_a_external, external_baseline["preds"], external_baseline["pos_probs"], external_filenames, cfg["aggregation_methods"])

    print("=== Case B: sliding window ===")
    case_b_internal = _run_case_b(model, internal_items, cfg)
    case_b_external = _run_case_b(model, external_items, cfg)
    with open(_RESULTS_DIR / "sliding_window_predictions.json", "w", encoding="utf-8") as f:
        json.dump({"internal": case_b_internal, "external": case_b_external}, f, indent=2)
    case_b_internal_summary = _summarize_region_case(case_b_internal, internal_baseline["preds"], internal_baseline["pos_probs"], internal_filenames, cfg["aggregation_methods"], internal_labels)
    case_b_external_summary = _summarize_region_case(case_b_external, external_baseline["preds"], external_baseline["pos_probs"], external_filenames, cfg["aggregation_methods"])

    print("=== Case C1: naive pre-resize (verifying neutralization, not assuming) ===")
    case_c1_internal = _run_case_c1(model, internal_items, cfg)
    case_c1_external = _run_case_c1(model, external_items, cfg)
    case_c1_internal_summary = _summarize_single_case(case_c1_internal, internal_baseline["preds"], internal_baseline["pos_probs"], internal_filenames, internal_labels)
    case_c1_external_summary = _summarize_single_case(case_c1_external, external_baseline["preds"], external_baseline["pos_probs"], external_filenames)
    c1_neutralization_internal = _check_case_c1_neutralization(case_c1_internal_summary)
    c1_neutralization_external = _check_case_c1_neutralization(case_c1_external_summary)
    print(f"  Case C1 neutralized by pipeline (internal): {c1_neutralization_internal['neutralized_by_pipeline']}")
    print(f"  Case C1 neutralized by pipeline (external): {c1_neutralization_external['neutralized_by_pipeline']}")

    print("=== Case C2: fill_fraction sweep (genuine content-scale control) ===")
    case_c2_internal = _run_case_c2(model, internal_items, cfg)
    case_c2_external = _run_case_c2(model, external_items, cfg)
    case_c2_internal_summary = _summarize_single_case(case_c2_internal, internal_baseline["preds"], internal_baseline["pos_probs"], internal_filenames, internal_labels)
    case_c2_external_summary = _summarize_single_case(case_c2_external, external_baseline["preds"], external_baseline["pos_probs"], external_filenames)

    with open(_RESULTS_DIR / "multiscale_predictions.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "case_c1_naive_prescale": {"internal": case_c1_internal, "external": case_c1_external},
                "case_c2_fill_fraction": {"internal": case_c2_internal, "external": case_c2_external},
            },
            f, indent=2,
        )

    print("=== Visual comparison grid ===")
    _build_visual_grid(model, external_items, cfg, _RESULTS_DIR / "visual_comparison_grid.png")

    print("=== Comparison summary CSV ===")
    csv_rows = []
    for case_name, internal_summary, external_summary in (
        ("case_a_line_group", case_a_internal_summary, case_a_external_summary),
        ("case_b_sliding_window", case_b_internal_summary, case_b_external_summary),
    ):
        for config_name, methods in internal_summary.items():
            for method, stats in methods.items():
                csv_rows.append({"case": case_name, "config": config_name, "aggregation": method, "dataset": "internal", "flip_rate": stats["flip_rate"], "mean_abs_prob_delta": stats["mean_abs_prob_delta"], "accuracy": stats.get("internal_metrics", {}).get("accuracy")})
        for config_name, methods in external_summary.items():
            for method, stats in methods.items():
                csv_rows.append({"case": case_name, "config": config_name, "aggregation": method, "dataset": "external", "flip_rate": stats["flip_rate"], "mean_abs_prob_delta": stats["mean_abs_prob_delta"], "accuracy": None})
    for case_name, internal_summary, external_summary in (
        ("case_c1_naive_prescale", case_c1_internal_summary, case_c1_external_summary),
        ("case_c2_fill_fraction", case_c2_internal_summary, case_c2_external_summary),
    ):
        for config_name, stats in internal_summary.items():
            csv_rows.append({"case": case_name, "config": config_name, "aggregation": "n/a", "dataset": "internal", "flip_rate": stats["flip_rate"], "mean_abs_prob_delta": stats["mean_abs_prob_delta"], "accuracy": stats.get("internal_metrics", {}).get("accuracy")})
        for config_name, stats in external_summary.items():
            csv_rows.append({"case": case_name, "config": config_name, "aggregation": "n/a", "dataset": "external", "flip_rate": stats["flip_rate"], "mean_abs_prob_delta": stats["mean_abs_prob_delta"], "accuracy": None})

    import csv as csv_module

    with open(_RESULTS_DIR / "comparison_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv_module.DictWriter(f, fieldnames=["case", "config", "aggregation", "dataset", "flip_rate", "mean_abs_prob_delta", "accuracy"])
        writer.writeheader()
        writer.writerows(csv_rows)

    fig, ax = plt.subplots(figsize=(10, max(5, len(csv_rows) * 0.12)))
    labels_plot = [f"{r['case']}/{r['config']}/{r['aggregation']}/{r['dataset']}" for r in csv_rows]
    flip_rates_plot = [r["flip_rate"] for r in csv_rows]
    ax.barh(labels_plot, flip_rates_plot, color="#4C72B0")
    ax.set_xlabel("Flip rate vs. baseline")
    ax.set_title("Phase 5: flip rate by case/config/aggregation/dataset")
    fig.tight_layout()
    fig.savefig(_RESULTS_DIR / "flip_rate_comparison.png", dpi=110)
    plt.close(fig)

    report = {
        "checkpoint_used": str(_CHECKPOINT_PATH.relative_to(_REPO_ROOT)),
        "internal_baseline_metrics": internal_baseline["metrics"],
        "case_a_line_group_cropping": {"internal": case_a_internal_summary, "external": case_a_external_summary},
        "case_b_sliding_window": {"internal": case_b_internal_summary, "external": case_b_external_summary},
        "case_c1_naive_prescale": {
            "internal": case_c1_internal_summary, "external": case_c1_external_summary,
            "neutralization_check": {"internal": c1_neutralization_internal, "external": c1_neutralization_external},
        },
        "case_c2_fill_fraction": {"internal": case_c2_internal_summary, "external": case_c2_external_summary},
    }
    with open(_RESULTS_DIR / "experiment_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)

    print(f"\nFull report saved to {_RESULTS_DIR / 'experiment_report.json'}")
    print(f"All artifacts saved under {_RESULTS_DIR}")


if __name__ == "__main__":
    main()
