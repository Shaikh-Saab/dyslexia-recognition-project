"""Phase 8: does Gemini's Phase 7 performance generalize to a larger, more
diverse, real-world image set that was NOT part of Phase 7?

Reuses, never edits: ml.vision.prompt.HANDWRITING_ASSESSMENT_PROMPT,
ml.vision.service.assess_image, ml.vision.gemini_provider.GeminiProvider,
ml.cnn.inference.predict_image. Does not touch
backend/ml/analysis/phase7_llm_evaluation.py or results/phase7_llm_evaluation/
-- Phase 7 stays exactly reproducible as-is.

Structured as separate subcommands so the proven free-tier Gemini quota
(20 requests/day/model, see Phase 7's report) can be spent across multiple
days/invocations instead of one script run:

    python -m ml.analysis.phase8_gemini_generalization primary --all
    python -m ml.analysis.phase8_gemini_generalization consistency
    python -m ml.analysis.phase8_gemini_generalization exploratory
    python -m ml.analysis.phase8_gemini_generalization cnn-comparison   # no API cost
    python -m ml.analysis.phase8_gemini_generalization report          # no API cost

Every image's provisional_label comes from data/phase8_external_eval/metadata.csv
sourcing notes, NEVER independently clinically verified -- reported as
"provisional_external_label" throughout, never "ground_truth".

Eval-integrity (hard requirement, structurally enforced, not just
conventional): the per-image call helper takes only (provider, image_bytes,
mime_type) -- there is no parameter through which a label could reach the
prompt or the API request. The label is looked up and attached to the
record only AFTER the response returns, purely for scoring.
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
from app.services.handwriting_service import resolve_checkpoint_path  # noqa: E402
from ml.cnn.inference import predict_image  # noqa: E402
from ml.vision.base import VisionProviderError, VisionProviderRateLimited, VisionProviderTimeout, VisionProviderUnavailable  # noqa: E402
from ml.vision.gemini_provider import GeminiProvider  # noqa: E402
from ml.vision.schemas import LLMVisionAssessment  # noqa: E402
from ml.vision.service import assess_image  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("phase8_gemini_generalization")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATASET_DIR = _REPO_ROOT / "data" / "phase8_external_eval"
_METADATA_CSV = _DATASET_DIR / "metadata.csv"
_EXPLORATORY_DIR = _DATASET_DIR / "google_exploratory"
_EXPLORATORY_CSV = _EXPLORATORY_DIR / "google_exploratory_metadata.csv"
_OUTPUT_DIR = _REPO_ROOT / "results" / "phase8_gemini_generalization"

_MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
_RETRYABLE = (VisionProviderUnavailable, VisionProviderRateLimited, VisionProviderTimeout)
_RETRY_DELAYS_SECONDS = [5, 15]

_MEMORIZATION_CAVEAT = (
    "Gemini is a pretrained, internet-scale multimodal model. It is possible it has encountered this exact "
    "image, or visually similar publicly-indexed images, during training. A web-sourced image is therefore "
    "NOT an independent test of generalization -- this result is exploratory only, not part of the primary "
    "evaluation, and must not be read as evidence of clinical accuracy."
)


def _mime_type_for(path: Path) -> str:
    return _MIME_TYPES[path.suffix.lower()]


def _load_metadata() -> list[dict]:
    with open(_METADATA_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _included_rows() -> list[dict]:
    return [r for r in _load_metadata() if r["inclusion_status"] == "included"]


def _image_path(row: dict) -> Path:
    return _DATASET_DIR / row["folder"] / row["filename"]


def _build_gemini_provider(temperature: float | None = None) -> GeminiProvider:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set in backend/.env -- cannot run a real evaluation.")
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model_name=settings.vision_model,
        temperature=temperature if temperature is not None else settings.vision_temperature,
        timeout_seconds=settings.vision_request_timeout_seconds,
    )


@dataclass
class PredictionRecord:
    filename: str
    folder: str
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
    """Takes only the raw image + provider -- no label parameter exists here.
    Retries a small, fixed number of times on transient
    unavailable/rate-limit/timeout errors only."""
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
        path = _image_path(row)
        image_bytes = path.read_bytes()
        mime_type = _mime_type_for(path)

        logger.info("[%d/%d] assessing %s ...", i, len(rows), row["filename"])
        assessment, latency, retries, error = _call_llm_with_retry(provider, image_bytes, mime_type)

        records.append(PredictionRecord(
            filename=row["filename"],
            folder=row["folder"],
            provisional_label=row["provisional_label"],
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
    if risk_level in _POSITIVE_LEVELS:
        return 1
    if risk_level in _NEGATIVE_LEVELS:
        return 0
    return None


def _label_to_binary(provisional_label: str) -> int:
    return 1 if provisional_label == "potential_dysgraphia" else 0


def _load_existing_predictions() -> dict[str, dict]:
    path = _OUTPUT_DIR / "phase8_predictions.json"
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["filename"]: r for r in json.load(f)}


def _write_predictions(records_by_filename: dict[str, dict]) -> None:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = _OUTPUT_DIR / "phase8_predictions.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(list(records_by_filename.values()), f, indent=2)
    logger.info("Wrote %s (%d records)", path, len(records_by_filename))


def cmd_primary(args: argparse.Namespace) -> None:
    rows = _included_rows()
    if args.start_index:
        rows = rows[args.start_index:]
    if args.limit:
        rows = rows[: args.limit]
    logger.info("Primary pass: %d/%d included images (start_index=%s, limit=%s, all=%s).",
                len(rows), len(_included_rows()), args.start_index, args.limit, args.all)

    provider = _build_gemini_provider()
    new_records = _run_pass(rows, provider)

    existing = _load_existing_predictions()
    for r in new_records:
        existing[r.filename] = asdict(r)
    _write_predictions(existing)


def cmd_consistency(args: argparse.Namespace) -> None:
    rows = _included_rows()
    normal = [r for r in rows if r["folder"] == "normal"][: args.subset_size // 2]
    dysgraphia = [r for r in rows if r["folder"] == "potential_dysgraphia"][: args.subset_size - len(normal)]
    subset = normal + dysgraphia
    logger.info("Consistency subset: %d images (%d normal, %d potential_dysgraphia), %d runs each = %d calls.",
                len(subset), len(normal), len(dysgraphia), args.runs, len(subset) * args.runs)

    provider = _build_gemini_provider()
    per_image: dict[str, list[dict]] = {row["filename"]: [] for row in subset}
    for run_idx in range(args.runs):
        logger.info("=== consistency run %d/%d ===", run_idx + 1, args.runs)
        pass_records = _run_pass(subset, provider)
        for r in pass_records:
            per_image[r.filename].append({"risk_level": r.risk_level, "risk_score": r.risk_score, "confidence": r.confidence, "error": r.error})

    per_image_summary = {}
    evaluable_agreement_rates = []
    evaluable_score_stdevs = []
    n_insufficient_data = 0
    for filename, runs_data in per_image.items():
        successful = [d for d in runs_data if d["error"] is None]
        levels = [d["risk_level"] for d in successful]
        scores = [d["risk_score"] for d in successful if d["risk_score"] is not None]

        if len(successful) < 2:
            n_insufficient_data += 1
            per_image_summary[filename] = {
                "runs": runs_data, "n_successful": len(successful), "n_total": len(runs_data),
                "status": "insufficient_data_to_assess_consistency",
            }
            continue

        unanimous = len(set(levels)) <= 1
        pairwise_agree = sum(1 for i in range(len(levels)) for j in range(i + 1, len(levels)) if levels[i] == levels[j])
        pairwise_total = len(levels) * (len(levels) - 1) // 2
        pairwise_rate = pairwise_agree / pairwise_total if pairwise_total else None
        stdev = float(np.std(scores)) if len(scores) > 1 else 0.0

        evaluable_agreement_rates.append(1.0 if unanimous else pairwise_rate)
        evaluable_score_stdevs.append(stdev)
        per_image_summary[filename] = {
            "runs": runs_data, "n_successful": len(successful), "n_total": len(runs_data),
            "status": "evaluable", "risk_level_unanimous": unanimous,
            "risk_level_pairwise_agreement_rate": pairwise_rate, "risk_score_stdev": stdev,
        }

    summary = {
        "n_images_in_subset": len(subset),
        "runs_per_image": args.runs,
        "n_images_insufficient_data": n_insufficient_data,
        "n_images_evaluable": len(subset) - n_insufficient_data,
        "mean_risk_level_agreement_rate_among_evaluable_images": float(np.mean(evaluable_agreement_rates)) if evaluable_agreement_rates else None,
        "mean_risk_score_stdev_among_evaluable_images": float(np.mean(evaluable_score_stdevs)) if evaluable_score_stdevs else None,
        "note": (
            "Agreement is computed only among successfully-completed attempts per image (n_successful >= 2). "
            "Images where API errors (e.g. rate limiting) left fewer than 2 successful attempts are reported "
            "separately as insufficient_data_to_assess_consistency, NOT folded into the agreement rate as "
            "disagreement -- this avoids Phase 7's known metric flaw where API failures read as false "
            "inconsistency."
        ),
        "per_image": per_image_summary,
    }
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_DIR / "consistency_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "consistency_results.json")


def cmd_exploratory(args: argparse.Namespace) -> None:
    with open(_EXPLORATORY_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if args.limit:
        rows = rows[: args.limit]
    logger.info("Exploratory (uncurated web-sourced) pass: %d images.", len(rows))

    provider = _build_gemini_provider()
    results = []
    for row in rows:
        path = _EXPLORATORY_DIR / row["filename"]
        image_bytes = path.read_bytes()
        mime_type = _mime_type_for(path)
        assessment, latency, retries, error = _call_llm_with_retry(provider, image_bytes, mime_type)
        results.append({
            "filename": row["filename"],
            "claimed_label": row["claimed_label"],
            "source_url": row["source_url"],
            "curation_note": row["curation_note"],
            "provider": assessment.provider if assessment else None,
            "model_name": assessment.model_name if assessment else None,
            "risk_level": assessment.risk_level.value if assessment else None,
            "risk_score": assessment.risk_score if assessment else None,
            "confidence": assessment.confidence.value if assessment else None,
            "observations": assessment.observations if assessment else [],
            "image_quality": assessment.image_quality.model_dump() if assessment else None,
            "latency_seconds": latency,
            "retries": retries,
            "error": error,
            "memorization_caveat": _MEMORIZATION_CAVEAT,
        })

    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out = {"memorization_caveat": _MEMORIZATION_CAVEAT, "results": results}
    with open(_OUTPUT_DIR / "google_exploratory_results.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "google_exploratory_results.json")


def cmd_cnn_comparison(args: argparse.Namespace) -> None:
    rows = _included_rows()
    checkpoint_path = resolve_checkpoint_path()
    logger.info("CNN comparison: %d images, checkpoint=%s (no API cost).", len(rows), checkpoint_path or "(untrained backbone)")

    results = []
    for row in rows:
        path = _image_path(row)
        try:
            output = predict_image(path.read_bytes(), checkpoint_path=checkpoint_path)
            results.append({
                "filename": row["filename"], "folder": row["folder"], "provisional_label": row["provisional_label"],
                "cnn_predicted_class": output.predicted_class,
                "cnn_positive_class_probability": output.class_probabilities.get("potential_dysgraphia"),
                "cnn_confidence": output.confidence, "cnn_error": None,
            })
        except Exception as exc:  # noqa: BLE001 -- one bad image must not abort the run
            results.append({
                "filename": row["filename"], "folder": row["folder"], "provisional_label": row["provisional_label"],
                "cnn_predicted_class": None, "cnn_positive_class_probability": None, "cnn_confidence": None,
                "cnn_error": str(exc),
            })

    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_DIR / "cnn_predictions.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "cnn_predictions.json")


# ---------------------------------------------------------------------------
# report: pure aggregation, no API calls
# ---------------------------------------------------------------------------


def _compute_primary_metrics(predictions: list[dict]) -> dict:
    classified = [r for r in predictions if r["error"] is None and r["risk_level"] != "insufficient_evidence"]
    insufficient = [r for r in predictions if r["error"] is None and r["risk_level"] == "insufficient_evidence"]
    errored = [r for r in predictions if r["error"] is not None]

    y_true = [_label_to_binary(r["provisional_label"]) for r in classified]
    y_pred = [_binarize_llm(r["risk_level"]) for r in classified]

    metrics: dict = {
        "labels_are_provisional_external_labels_not_ground_truth": True,
        "dataset": "phase8_external_eval",
        "n_total": len(predictions),
        "n_classified": len(classified),
        "n_insufficient_evidence": len(insufficient),
        "n_provider_errors": len(errored),
        "insufficient_evidence_rate": len(insufficient) / len(predictions) if predictions else None,
        "provider_error_rate": len(errored) / len(predictions) if predictions else None,
        "insufficient_evidence_filenames": [r["filename"] for r in insufficient],
        "provider_error_filenames": [r["filename"] for r in errored],
        "binarization_rule": "risk_level in {high, moderate} = positive, {low} = negative (script-defined scoring rule, not an LLM output)",
    }

    if classified:
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
        tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
        metrics["classification_vs_provisional_labels"] = {
            "n": len(classified),
            "accuracy": accuracy_score(y_true, y_pred),
            "precision": precision_score(y_true, y_pred, zero_division=0),
            "recall": recall_score(y_true, y_pred, zero_division=0),
            "f1": f1_score(y_true, y_pred, zero_division=0),
            "false_positive_rate": fp / (fp + tn) if (fp + tn) else None,
            "false_negative_rate": fn / (fn + tp) if (fn + tp) else None,
            "confusion_matrix": cm,
            "confusion_matrix_labels": ["low_potential_dysgraphia(0)", "potential_dysgraphia(1)"],
        }

    for folder in ("normal", "potential_dysgraphia"):
        subset = [r for r in classified if r["folder"] == folder]
        if not subset:
            metrics[f"{folder}_stats"] = {"n": 0}
            continue
        preds = [_binarize_llm(r["risk_level"]) for r in subset]
        scores = [r["risk_score"] for r in subset]
        metrics[f"{folder}_stats"] = {
            "n": len(subset),
            "positive_prediction_rate_percent": float(np.mean(preds)) * 100,
            "mean_risk_score": float(np.mean(scores)),
            "median_risk_score": float(np.median(scores)),
        }

    confidence_counts: dict[str, int] = {}
    for r in classified:
        confidence_counts[r["confidence"]] = confidence_counts.get(r["confidence"], 0) + 1
    metrics["confidence_distribution"] = confidence_counts

    return metrics


def _compute_cnn_comparison(predictions: list[dict], cnn_predictions: list[dict]) -> dict:
    cnn_by_filename = {r["filename"]: r for r in cnn_predictions if r["cnn_error"] is None}
    classified = [r for r in predictions if r["error"] is None and r["risk_level"] != "insufficient_evidence"]

    y_true_cnn, y_pred_cnn = [], []
    for row in cnn_predictions:
        if row["cnn_error"] is not None:
            continue
        y_true_cnn.append(_label_to_binary(row["provisional_label"]))
        y_pred_cnn.append(1 if row["cnn_predicted_class"] == "potential_dysgraphia" else 0)

    cnn_metrics = {}
    if y_true_cnn:
        cm = confusion_matrix(y_true_cnn, y_pred_cnn, labels=[0, 1]).tolist()
        tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
        cnn_metrics = {
            "n": len(y_true_cnn),
            "accuracy": accuracy_score(y_true_cnn, y_pred_cnn),
            "false_positive_rate": fp / (fp + tn) if (fp + tn) else None,
            "false_negative_rate": fn / (fn + tp) if (fn + tp) else None,
            "confusion_matrix": cm,
        }

    overlap = [r for r in classified if r["filename"] in cnn_by_filename]
    agreement = {}
    if overlap:
        cnn_bin = [1 if cnn_by_filename[r["filename"]]["cnn_predicted_class"] == "potential_dysgraphia" else 0 for r in overlap]
        llm_bin = [_binarize_llm(r["risk_level"]) for r in overlap]
        try:
            kappa = float(cohen_kappa_score(cnn_bin, llm_bin))
        except ValueError:
            kappa = None
        agreement = {
            "n_compared": len(overlap),
            "raw_agreement_rate": float(np.mean([a == b for a, b in zip(cnn_bin, llm_bin, strict=True)])),
            "cohen_kappa": kappa,
        }

    return {
        "note": (
            "The CNN's known domain-shift problem (Phases 4-6) means a low CNN score here does not by itself "
            "establish that Gemini is 'better' -- the question this comparison answers is whether Gemini "
            "performs robustly on this broader dataset, not whether it beats a weak baseline."
        ),
        "cnn_metrics_vs_provisional_labels": cnn_metrics,
        "cnn_vs_gemini_agreement": agreement,
    }


def _compute_subgroups(predictions: list[dict], metadata_by_filename: dict[str, dict]) -> list[dict]:
    classified = [r for r in predictions if r["error"] is None and r["risk_level"] != "insufficient_evidence"]
    dimensions = ["photographed_or_scanned", "image_type", "image_quality_flag", "ink_color", "visible_rotation", "background_type", "source_type"]
    rows_out = []
    for dim in dimensions:
        values = sorted({metadata_by_filename.get(r["filename"], {}).get(dim, "") for r in classified} - {""})
        for value in values:
            subset = [r for r in classified if metadata_by_filename.get(r["filename"], {}).get(dim) == value]
            if not subset:
                continue
            preds = [_binarize_llm(r["risk_level"]) for r in subset]
            labels = [_label_to_binary(r["provisional_label"]) for r in subset]
            correct = sum(1 for p, l in zip(preds, labels, strict=True) if p == l)
            rows_out.append({
                "dimension": dim, "value": value, "n": len(subset),
                "accuracy_vs_provisional_label": correct / len(subset),
                "positive_prediction_rate_percent": float(np.mean(preds)) * 100,
            })
    return rows_out


def _write_disagreements(predictions: list[dict], cnn_predictions: list[dict]) -> int:
    cnn_by_filename = {r["filename"]: r for r in cnn_predictions if r["cnn_error"] is None}
    rows = []
    for r in predictions:
        cnn = cnn_by_filename.get(r["filename"])
        if cnn is None:
            continue
        cnn_bin = 1 if cnn["cnn_predicted_class"] == "potential_dysgraphia" else 0

        if r["error"] is not None:
            llm_state, llm_bin = "provider_error", None
        elif r["risk_level"] == "insufficient_evidence":
            llm_state, llm_bin = "abstained", None
        else:
            llm_state, llm_bin = "classified", _binarize_llm(r["risk_level"])

        if llm_state == "classified" and llm_bin == cnn_bin:
            continue

        top_observations = "; ".join(r["observations"][:2]) if r["observations"] else "(none)"
        if llm_state == "classified":
            explanation = f"CNN predicted {cnn['cnn_predicted_class']} (p={cnn['cnn_positive_class_probability']:.2f}); Gemini predicted {r['risk_level']} (score={r['risk_score']:.2f}), citing: {top_observations}"
        elif llm_state == "abstained":
            explanation = f"CNN predicted {cnn['cnn_predicted_class']} (p={cnn['cnn_positive_class_probability']:.2f}); Gemini abstained with insufficient_evidence."
        else:
            explanation = f"CNN predicted {cnn['cnn_predicted_class']} (p={cnn['cnn_positive_class_probability']:.2f}); Gemini call failed: {r['error']['error_type']}."

        rows.append({
            "filename": r["filename"], "provisional_label": r["provisional_label"],
            "cnn_predicted_class": cnn["cnn_predicted_class"], "cnn_positive_class_probability": cnn["cnn_positive_class_probability"],
            "gemini_state": llm_state, "gemini_risk_level": r["risk_level"], "gemini_risk_score": r["risk_score"],
            "gemini_top_observations": top_observations, "concise_explanation": explanation,
        })

    path = _OUTPUT_DIR / "disagreements.csv"
    fieldnames = ["filename", "provisional_label", "cnn_predicted_class", "cnn_positive_class_probability",
                  "gemini_state", "gemini_risk_level", "gemini_risk_score", "gemini_top_observations", "concise_explanation"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def _plot_confusion_matrix(cm: list[list[int]], output_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.imshow(cm, cmap="Blues")
    labels = ["normal", "potential_dysgraphia"]
    ax.set_xticks([0, 1]); ax.set_xticklabels(labels, rotation=20)
    ax.set_yticks([0, 1]); ax.set_yticklabels(labels)
    ax.set_xlabel("Gemini prediction"); ax.set_ylabel("Provisional label")
    ax.set_title("Phase 8 Gemini vs provisional external labels", fontsize=10)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, str(cm[i][j]), ha="center", va="center")
    fig.tight_layout()
    fig.savefig(output_dir / "confusion_matrix.png", dpi=150)
    plt.close(fig)


def _plot_risk_distribution(predictions: list[dict], output_dir: Path) -> None:
    fig, ax = plt.subplots(figsize=(6, 4))
    for folder, color in (("normal", "tab:blue"), ("potential_dysgraphia", "tab:orange")):
        scores = [r["risk_score"] for r in predictions if r["folder"] == folder and r["risk_score"] is not None]
        if scores:
            ax.hist(scores, bins=10, range=(0, 1), alpha=0.6, label=folder, color=color)
    ax.set_xlabel("Gemini risk_score"); ax.set_ylabel("count")
    ax.set_title("Phase 8 Gemini risk_score distribution by provisional label")
    if any(r["risk_score"] is not None for r in predictions):
        ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "risk_distribution.png", dpi=150)
    plt.close(fig)


def _plot_confidence_distribution(predictions: list[dict], output_dir: Path) -> None:
    counts: dict[str, int] = {}
    for r in predictions:
        key = r["confidence"] or "n/a"
        counts[key] = counts.get(key, 0) + 1
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.bar(list(counts.keys()), list(counts.values()), color="tab:green")
    ax.set_xlabel("Gemini confidence"); ax.set_ylabel("count")
    ax.set_title("Phase 8 Gemini confidence distribution")
    fig.tight_layout()
    fig.savefig(output_dir / "confidence_distribution.png", dpi=150)
    plt.close(fig)


def _plot_latency_distribution(predictions: list[dict], output_dir: Path) -> None:
    latencies = [r["latency_seconds"] for r in predictions]
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.hist(latencies, bins=10, color="tab:purple")
    ax.set_xlabel("latency (seconds)"); ax.set_ylabel("count")
    ax.set_title("Phase 8 Gemini call latency distribution")
    fig.tight_layout()
    fig.savefig(output_dir / "latency_distribution.png", dpi=150)
    plt.close(fig)


def cmd_report(args: argparse.Namespace) -> None:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    predictions_path = _OUTPUT_DIR / "phase8_predictions.json"
    predictions = json.load(open(predictions_path, encoding="utf-8")) if predictions_path.exists() else []
    if not predictions:
        logger.warning("No phase8_predictions.json found -- run 'primary' first. Aborting report.")
        return

    metadata_by_filename = {r["filename"]: r for r in _load_metadata()}
    metrics = _compute_primary_metrics(predictions)

    cnn_path = _OUTPUT_DIR / "cnn_predictions.json"
    cnn_predictions = json.load(open(cnn_path, encoding="utf-8")) if cnn_path.exists() else []
    cnn_comparison = _compute_cnn_comparison(predictions, cnn_predictions) if cnn_predictions else {"note": "cnn-comparison not yet run"}
    n_disagreements = _write_disagreements(predictions, cnn_predictions) if cnn_predictions else 0

    subgroups = _compute_subgroups(predictions, metadata_by_filename)
    with open(_OUTPUT_DIR / "subgroup_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["dimension", "value", "n", "accuracy_vs_provisional_label", "positive_prediction_rate_percent"])
        writer.writeheader()
        writer.writerows(subgroups)

    provenance_fields = ["filename", "folder", "provisional_label", "source_url", "source_type", "license", "provenance_notes", "collection_date_utc"]
    with open(_OUTPUT_DIR / "provenance_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=provenance_fields)
        writer.writeheader()
        for r in _load_metadata():
            writer.writerow({k: r.get(k, "") for k in provenance_fields})

    consistency_path = _OUTPUT_DIR / "consistency_results.json"
    consistency = json.load(open(consistency_path, encoding="utf-8")) if consistency_path.exists() else None

    exploratory_path = _OUTPUT_DIR / "google_exploratory_results.json"
    exploratory = json.load(open(exploratory_path, encoding="utf-8")) if exploratory_path.exists() else None

    summary = {
        "run_metadata": {
            "dataset": "phase8_external_eval", "n_dataset_images_included": len(_included_rows()),
            "n_predictions": len(predictions),
        },
        "metrics": metrics,
        "cnn_comparison": cnn_comparison,
        "n_disagreements": n_disagreements,
        "consistency_experiment_run": consistency is not None,
        "exploratory_test_run": exploratory is not None,
        "sections_not_yet_run": [
            name for name, present in [("consistency", consistency is not None), ("cnn_comparison", bool(cnn_predictions)), ("exploratory", exploratory is not None)]
            if not present
        ],
    }
    with open(_OUTPUT_DIR / "phase8_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "phase8_summary.json")

    if "classification_vs_provisional_labels" in metrics:
        _plot_confusion_matrix(metrics["classification_vs_provisional_labels"]["confusion_matrix"], _OUTPUT_DIR)
    _plot_risk_distribution(predictions, _OUTPUT_DIR)
    _plot_confidence_distribution(predictions, _OUTPUT_DIR)
    _plot_latency_distribution(predictions, _OUTPUT_DIR)
    logger.info("Wrote plots to %s", _OUTPUT_DIR)

    print(json.dumps(summary, indent=2))
    print(f"\nsubgroup_results.csv: {len(subgroups)} rows")
    print(f"NOT YET RUN: {summary['sections_not_yet_run']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="phase", required=True)

    p_primary = subparsers.add_parser("primary")
    group = p_primary.add_mutually_exclusive_group(required=True)
    group.add_argument("--limit", type=int)
    group.add_argument("--all", action="store_true")
    p_primary.add_argument("--start-index", type=int, default=0)
    p_primary.set_defaults(func=cmd_primary)

    p_consistency = subparsers.add_parser("consistency")
    p_consistency.add_argument("--subset-size", type=int, default=4)
    p_consistency.add_argument("--runs", type=int, default=3)
    p_consistency.set_defaults(func=cmd_consistency)

    p_exploratory = subparsers.add_parser("exploratory")
    p_exploratory.add_argument("--limit", type=int, default=None)
    p_exploratory.set_defaults(func=cmd_exploratory)

    p_cnn = subparsers.add_parser("cnn-comparison")
    p_cnn.set_defaults(func=cmd_cnn_comparison)

    p_report = subparsers.add_parser("report")
    p_report.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
