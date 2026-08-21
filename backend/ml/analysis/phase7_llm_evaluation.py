"""Phase 7: evaluates the experimental Gemini LLM vision pathway
(backend/ml/vision/) against the SAME external held-out subset used for the
Phase 6 CNN evaluation, and compares it against the already-computed CNN
baseline (Phase 6's "A_baseline") -- no CNN inference is rerun here.

Reuses, never regenerates:
  - results/phase6_domain_adaptation/split_manifest.csv (split == "held_out",
    17 images, seed 42) as the sole primary evaluation set.
  - data/external_eval/white_background_black_ink/{normal,potential_dysgraphia}/
    as the read-only image source.
  - results/phase6_domain_adaptation/external_held_out_results.json["A_baseline"]
    ["held_out_per_image"] as the CNN comparator (Phase 6's rejected B/C/D
    variants are intentionally ignored).
  - results/phase6_domain_adaptation/dataset_inventory.json["per_image_audit"]
    for per-image ink-color metadata (black_or_gray vs blue breakout).

External folder labels are PROVISIONAL, not verified/clinical ground truth
(Phase 4's rule, carried forward here) -- every metric that uses them is
labeled "provisional_external_label", never "ground_truth" or "accuracy"
without that qualifier.

Eval-integrity controls (hard requirements, enforced structurally, not just
by convention): _call_llm() takes only (provider, image_bytes, mime_type) --
there is no parameter through which a dataset label could reach the prompt
or the API call. The label is looked up and attached to the record only
AFTER the response returns, purely for scoring. The prompt is fixed and
zero-shot (backend/ml/vision/prompt.py) -- this script performs no prompt
ablation (a deliberate Phase 7 scope decision, documented in the report, not
an oversight).

Run from backend/ with the venv active and GEMINI_API_KEY set:
    python -m ml.analysis.phase7_llm_evaluation --limit 3      # smoke test
    python -m ml.analysis.phase7_llm_evaluation --all          # full run
"""

import argparse
import csv
import json
import logging
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app.config import get_settings  # noqa: E402
from ml.vision.base import VisionProviderError, VisionProviderRateLimited, VisionProviderTimeout, VisionProviderUnavailable  # noqa: E402
from ml.vision.gemini_provider import GeminiProvider  # noqa: E402
from ml.vision.schemas import LLMVisionAssessment  # noqa: E402
from ml.vision.service import assess_image  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("phase7_llm_evaluation")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PHASE6_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"
_EXTERNAL_ROOT = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
_OUTPUT_DIR = _REPO_ROOT / "results" / "phase7_llm_evaluation"

_MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}

_RETRYABLE = (VisionProviderUnavailable, VisionProviderRateLimited, VisionProviderTimeout)
_RETRY_DELAYS_SECONDS = [5, 15]  # 2 retries: short backoff for transient 503/429/timeout


def _folder_for_class(class_label: str) -> str:
    return "normal" if class_label == "low_potential_dysgraphia" else "potential_dysgraphia"


def _mime_type_for(path: Path) -> str:
    return _MIME_TYPES[path.suffix.lower()]


def _load_held_out_manifest() -> list[dict]:
    with open(_PHASE6_DIR / "split_manifest.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    held_out = [r for r in rows if r["split"] == "held_out"]
    return held_out


def _load_cnn_baseline() -> dict[str, dict]:
    with open(_PHASE6_DIR / "external_held_out_results.json", encoding="utf-8") as f:
        data = json.load(f)
    per_image = data["A_baseline"]["held_out_per_image"]
    return {r["filename"]: r for r in per_image}


def _load_ink_color_lookup() -> dict[str, str]:
    with open(_PHASE6_DIR / "dataset_inventory.json", encoding="utf-8") as f:
        data = json.load(f)
    return {
        r["filename"]: r.get("ink_color", {}).get("classified_ink_color", "unknown")
        for r in data["per_image_audit"]
    }


@dataclass
class PredictionRecord:
    filename: str
    source_folder: str
    provisional_label: str
    provider: str | None
    model_name: str | None
    risk_level: str | None
    risk_score: float | None
    confidence: str | None
    observations: list[str]
    possible_indicators: list[str]
    image_quality: dict | None
    limitations: list[str]
    timestamp_utc: str
    latency_seconds: float
    retries: int
    error: dict | None


def _call_llm_with_retry(provider: GeminiProvider, image_bytes: bytes, mime_type: str) -> tuple[LLMVisionAssessment | None, float, int, dict | None]:
    """Takes only the raw image + provider -- no label parameter exists here,
    so a dataset label physically cannot reach the API call. Retries a small,
    fixed number of times on transient provider-unavailable/rate-limit/timeout
    errors only; any other VisionProviderError is recorded immediately."""
    retries = 0
    started = time.perf_counter()
    last_error: Exception | None = None
    delays = [0, *_RETRY_DELAYS_SECONDS]
    for attempt, delay in enumerate(delays):
        if delay:
            time.sleep(delay)
        try:
            result = assess_image(provider, image_bytes, mime_type)
            return result, time.perf_counter() - started, retries, None
        except _RETRYABLE as exc:
            last_error = exc
            retries = attempt
            logger.warning("transient vision provider error (attempt %d): %s", attempt + 1, exc)
            continue
        except VisionProviderError as exc:
            last_error = exc
            break
    latency = time.perf_counter() - started
    error_info = {"error_type": type(last_error).__name__, "error_message": str(last_error)} if last_error else None
    return None, latency, retries, error_info


def _run_pass(rows: list[dict], provider: GeminiProvider) -> list[PredictionRecord]:
    records = []
    for i, row in enumerate(rows, 1):
        filename, class_label = row["filename"], row["class_label"]
        folder = _folder_for_class(class_label)
        path = _EXTERNAL_ROOT / folder / filename
        image_bytes = path.read_bytes()
        mime_type = _mime_type_for(path)

        logger.info("[%d/%d] assessing %s ...", i, len(rows), filename)
        assessment, latency, retries, error = _call_llm_with_retry(provider, image_bytes, mime_type)

        records.append(PredictionRecord(
            filename=filename,
            source_folder=folder,
            provisional_label=class_label,
            provider=assessment.provider if assessment else None,
            model_name=assessment.model_name if assessment else None,
            risk_level=assessment.risk_level.value if assessment else None,
            risk_score=assessment.risk_score if assessment else None,
            confidence=assessment.confidence.value if assessment else None,
            observations=assessment.observations if assessment else [],
            possible_indicators=assessment.possible_indicators if assessment else [],
            image_quality=assessment.image_quality.model_dump() if assessment else None,
            limitations=assessment.limitations if assessment else [],
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            latency_seconds=latency,
            retries=retries,
            error=error,
        ))
    return records


_POSITIVE_LEVELS = {"high", "moderate"}
_NEGATIVE_LEVELS = {"low"}


def _binarize_llm(risk_level: str | None) -> int | None:
    """Documented scoring-only threshold rule, NOT an LLM output: risk_level
    in {high, moderate} counts as positive, {low} as negative. insufficient_evidence
    and provider errors return None (excluded from classification metrics,
    reported separately -- never coerced into a class)."""
    if risk_level in _POSITIVE_LEVELS:
        return 1
    if risk_level in _NEGATIVE_LEVELS:
        return 0
    return None


def _label_to_binary(provisional_label: str) -> int:
    return 1 if provisional_label == "potential_dysgraphia" else 0


def _compute_metrics(records: list[PredictionRecord], cnn_baseline: dict[str, dict], ink_lookup: dict[str, str]) -> dict:
    classified = [r for r in records if r.error is None and r.risk_level != "insufficient_evidence"]
    insufficient = [r for r in records if r.error is None and r.risk_level == "insufficient_evidence"]
    errored = [r for r in records if r.error is not None]

    y_true = [_label_to_binary(r.provisional_label) for r in classified]
    y_pred = [_binarize_llm(r.risk_level) for r in classified]

    metrics: dict = {
        "labels_are_provisional_external_labels_not_ground_truth": True,
        "n_total": len(records),
        "n_classified": len(classified),
        "n_insufficient_evidence": len(insufficient),
        "n_provider_errors": len(errored),
        "insufficient_evidence_filenames": [r.filename for r in insufficient],
        "provider_error_filenames": [r.filename for r in errored],
        "binarization_rule": "risk_level in {high, moderate} = positive, {low} = negative (script-defined scoring rule, not an LLM output)",
    }

    if classified:
        metrics["classification_vs_provisional_labels"] = {
            "accuracy": accuracy_score(y_true, y_pred),
            "precision": precision_score(y_true, y_pred, zero_division=0),
            "recall": recall_score(y_true, y_pred, zero_division=0),
            "f1": f1_score(y_true, y_pred, zero_division=0),
            "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
            "confusion_matrix_labels": ["low_potential_dysgraphia(0)", "potential_dysgraphia(1)"],
        }

    for folder in ("normal", "potential_dysgraphia"):
        subset = [r for r in classified if r.source_folder == folder]
        if not subset:
            metrics[f"{folder}_stats"] = {"n": 0}
            continue
        preds = [_binarize_llm(r.risk_level) for r in subset]
        scores = [r.risk_score for r in subset]
        metrics[f"{folder}_stats"] = {
            "n": len(subset),
            "positive_prediction_rate_percent": float(np.mean(preds)) * 100,
            "mean_risk_score": float(np.mean(scores)),
            "median_risk_score": float(np.median(scores)),
        }

    confidence_counts: dict[str, int] = {}
    for r in classified:
        confidence_counts[r.confidence] = confidence_counts.get(r.confidence, 0) + 1
    metrics["confidence_distribution"] = confidence_counts

    ink_breakout = {}
    for ink_group in ("black_or_gray", "blue"):
        subset = [r for r in classified if ink_lookup.get(r.filename) == ink_group]
        if not subset:
            ink_breakout[ink_group] = {"n": 0}
            continue
        preds = [_binarize_llm(r.risk_level) for r in subset]
        ink_breakout[ink_group] = {
            "n": len(subset),
            "positive_prediction_rate_percent": float(np.mean(preds)) * 100,
        }
    metrics["ink_color_breakout"] = ink_breakout

    overlap = [r for r in classified if r.filename in cnn_baseline]
    if overlap:
        cnn_pred = [1 if cnn_baseline[r.filename]["predicted_class"] == "potential_dysgraphia" else 0 for r in overlap]
        llm_pred = [_binarize_llm(r.risk_level) for r in overlap]
        agreement = float(np.mean([a == b for a, b in zip(cnn_pred, llm_pred, strict=True)]))
        try:
            kappa = float(cohen_kappa_score(cnn_pred, llm_pred))
        except ValueError:
            kappa = None
        metrics["cnn_vs_llm_agreement"] = {
            "n_compared": len(overlap),
            "raw_agreement_rate": agreement,
            "cohen_kappa": kappa,
        }

    return metrics


def _write_disagreements(records: list[PredictionRecord], cnn_baseline: dict[str, dict], output_dir: Path) -> int:
    rows = []
    for r in records:
        cnn = cnn_baseline.get(r.filename)
        if cnn is None:
            continue
        cnn_bin = 1 if cnn["predicted_class"] == "potential_dysgraphia" else 0

        if r.error is not None:
            llm_state = "provider_error"
            llm_bin = None
        elif r.risk_level == "insufficient_evidence":
            llm_state = "abstained"
            llm_bin = None
        else:
            llm_state = "classified"
            llm_bin = _binarize_llm(r.risk_level)

        is_disagreement = (llm_state != "classified") or (llm_bin != cnn_bin)
        if not is_disagreement:
            continue

        top_observations = "; ".join(r.observations[:2]) if r.observations else "(none)"
        if llm_state == "classified":
            explanation = (
                f"CNN predicted {cnn['predicted_class']} (p={cnn['positive_class_probability']:.2f}); "
                f"LLM predicted {r.risk_level} (score={r.risk_score:.2f}), citing: {top_observations}"
            )
        elif llm_state == "abstained":
            explanation = (
                f"CNN predicted {cnn['predicted_class']} (p={cnn['positive_class_probability']:.2f}); "
                f"LLM abstained with insufficient_evidence. image_quality_issues={r.image_quality.get('issues') if r.image_quality else []}"
            )
        else:
            explanation = (
                f"CNN predicted {cnn['predicted_class']} (p={cnn['positive_class_probability']:.2f}); "
                f"LLM call failed: {r.error['error_type']}: {r.error['error_message']}"
            )

        rows.append({
            "filename": r.filename,
            "provisional_label": r.provisional_label,
            "cnn_predicted_class": cnn["predicted_class"],
            "cnn_positive_class_probability": cnn["positive_class_probability"],
            "llm_state": llm_state,
            "llm_risk_level": r.risk_level,
            "llm_risk_score": r.risk_score,
            "llm_confidence": r.confidence,
            "llm_top_observations": top_observations,
            "concise_explanation": explanation,
        })

    path = output_dir / "disagreements.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else [
            "filename", "provisional_label", "cnn_predicted_class", "cnn_positive_class_probability",
            "llm_state", "llm_risk_level", "llm_risk_score", "llm_confidence", "llm_top_observations", "concise_explanation",
        ])
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def _run_consistency_experiment(rows: list[dict], provider: GeminiProvider, runs: int, output_dir: Path) -> dict:
    per_image: dict[str, list[dict]] = {row["filename"]: [] for row in rows}
    for run_idx in range(runs):
        logger.info("=== consistency run %d/%d ===", run_idx + 1, runs)
        pass_records = _run_pass(rows, provider)
        for r in pass_records:
            per_image[r.filename].append({
                "risk_level": r.risk_level,
                "risk_score": r.risk_score,
                "confidence": r.confidence,
                "error": r.error,
            })

    per_image_summary = {}
    unanimous_count = 0
    score_stds = []
    for filename, runs_data in per_image.items():
        levels = [d["risk_level"] for d in runs_data if d["error"] is None]
        scores = [d["risk_score"] for d in runs_data if d["error"] is None and d["risk_score"] is not None]
        unanimous = len(set(levels)) <= 1 and len(levels) == runs
        if unanimous:
            unanimous_count += 1
        std = float(np.std(scores)) if len(scores) > 1 else 0.0
        if scores:
            score_stds.append(std)
        per_image_summary[filename] = {
            "runs": runs_data,
            "risk_level_unanimous": unanimous,
            "risk_score_stdev": std,
        }

    n_images = len(per_image)
    summary = {
        "n_images": n_images,
        "runs_per_image": runs,
        "risk_level_unanimous_agreement_rate": unanimous_count / n_images if n_images else None,
        "mean_risk_score_stdev": float(np.mean(score_stds)) if score_stds else None,
        "per_image": per_image_summary,
    }
    with open(output_dir / "consistency_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


def _plot_confusion_matrix(cm: list[list[int]], output_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.imshow(cm, cmap="Blues")
    labels = ["normal", "potential_dysgraphia"]
    ax.set_xticks([0, 1]); ax.set_xticklabels(labels, rotation=20)
    ax.set_yticks([0, 1]); ax.set_yticklabels(labels)
    ax.set_xlabel("LLM prediction"); ax.set_ylabel("Provisional label")
    ax.set_title("Phase 7 LLM vs provisional external labels", fontsize=10)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i][j]), ha="center", va="center")
    fig.tight_layout()
    fig.savefig(output_dir / "confusion_matrix.png", dpi=150)
    plt.close(fig)


def _plot_risk_distribution(records: list[PredictionRecord], output_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(6, 4))
    for folder, color in (("normal", "tab:blue"), ("potential_dysgraphia", "tab:orange")):
        scores = [r.risk_score for r in records if r.source_folder == folder and r.risk_score is not None]
        if scores:
            ax.hist(scores, bins=10, range=(0, 1), alpha=0.6, label=folder, color=color)
    ax.set_xlabel("LLM risk_score"); ax.set_ylabel("count")
    ax.set_title("Phase 7 LLM risk_score distribution by provisional label")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "risk_distribution.png", dpi=150)
    plt.close(fig)


def _plot_confidence_distribution(records: list[PredictionRecord], output_dir: Path) -> None:
    counts: dict[str, int] = {}
    for r in records:
        key = r.confidence or "n/a"
        counts[key] = counts.get(key, 0) + 1
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.bar(list(counts.keys()), list(counts.values()), color="tab:green")
    ax.set_xlabel("LLM confidence"); ax.set_ylabel("count")
    ax.set_title("Phase 7 LLM confidence distribution")
    fig.tight_layout()
    fig.savefig(output_dir / "confidence_distribution.png", dpi=150)
    plt.close(fig)


def _plot_latency_distribution(records: list[PredictionRecord], output_dir: Path) -> None:
    latencies = [r.latency_seconds for r in records]
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.hist(latencies, bins=10, color="tab:purple")
    ax.set_xlabel("latency (seconds)"); ax.set_ylabel("count")
    ax.set_title("Phase 7 LLM call latency distribution")
    fig.tight_layout()
    fig.savefig(output_dir / "latency_distribution.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--limit", type=int, help="Smoke test: only process the first N held-out rows (deterministic manifest order).")
    group.add_argument("--all", action="store_true", help="Process all held-out rows (the primary controlled evaluation).")
    parser.add_argument("--consistency-runs", type=int, default=3, help="Number of repeat passes for the consistency experiment.")
    parser.add_argument("--consistency-subset", choices=["all", "10"], default="10", help="Which held-out images to repeat for the consistency experiment.")
    parser.add_argument("--skip-consistency", action="store_true", help="Skip the consistency experiment entirely.")
    parser.add_argument("--output-dir", type=Path, default=_OUTPUT_DIR, help="Where to write results (default: results/phase7_llm_evaluation).")
    args = parser.parse_args()

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    held_out = _load_held_out_manifest()
    cnn_baseline = _load_cnn_baseline()
    assert len(cnn_baseline) == len(held_out), (
        f"CNN baseline has {len(cnn_baseline)} per-image records but the held-out manifest has {len(held_out)} rows -- "
        "Phase 6 artifacts appear to have drifted from the split manifest. Aborting rather than scoring against a mismatched set."
    )
    ink_lookup = _load_ink_color_lookup()

    rows = held_out[: args.limit] if args.limit else held_out
    logger.info("Evaluating %d/%d held-out images (limit=%s, all=%s).", len(rows), len(held_out), args.limit, args.all)

    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set in backend/.env -- cannot run a real evaluation.")
    provider = GeminiProvider(
        api_key=settings.gemini_api_key,
        model_name=settings.vision_model,
        temperature=settings.vision_temperature,
        timeout_seconds=settings.vision_request_timeout_seconds,
    )

    run_started = datetime.now(timezone.utc).isoformat()
    predictions = _run_pass(rows, provider)

    predictions_path = output_dir / "phase7_predictions.json"
    with open(predictions_path, "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in predictions], f, indent=2)
    logger.info("Wrote %s", predictions_path)

    metrics = _compute_metrics(predictions, cnn_baseline, ink_lookup)
    n_disagreements = _write_disagreements(predictions, cnn_baseline, output_dir)
    logger.info("Wrote disagreements.csv (%d rows)", n_disagreements)

    consistency_summary = None
    if not args.skip_consistency:
        subset_rows = rows if args.consistency_subset == "all" else rows[:10]
        consistency_summary = _run_consistency_experiment(subset_rows, provider, args.consistency_runs, output_dir)
        logger.info("Wrote consistency_results.json")

    summary = {
        "run_metadata": {
            "provider": provider.provider_name,
            "model_name": settings.vision_model,
            "temperature": settings.vision_temperature,
            "run_started_utc": run_started,
            "n_held_out_total": len(held_out),
            "n_evaluated": len(rows),
            "is_full_held_out_run": bool(args.all) and len(rows) == len(held_out),
            "prompt_ablation_performed": False,
            "prompt_ablation_skip_reason": "Skipped per Phase 7 scope decision (API cost/time); single fixed prompt used throughout.",
        },
        "metrics": metrics,
        "n_disagreements": n_disagreements,
        "consistency_experiment_run": consistency_summary is not None,
    }
    summary_path = output_dir / "phase7_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Wrote %s", summary_path)

    if "classification_vs_provisional_labels" in metrics:
        _plot_confusion_matrix(metrics["classification_vs_provisional_labels"]["confusion_matrix"], output_dir)
    _plot_risk_distribution(predictions, output_dir)
    _plot_confidence_distribution(predictions, output_dir)
    _plot_latency_distribution(predictions, output_dir)
    logger.info("Wrote plots to %s", output_dir)

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
