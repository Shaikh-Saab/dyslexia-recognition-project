"""Phase 8 follow-up: does Gemini's blur/rotation/clutter failure pattern
(found in Phase 8, n=3 errors) replicate on a targeted robustness dataset,
and can a structured prompt improve robustness?

Reuses, never edits: ml.vision.prompt.HANDWRITING_ASSESSMENT_PROMPT (imported
as the Prompt A control condition), ml.vision.service.assess_image,
ml.cnn.inference.predict_image. Does NOT touch backend/ml/analysis/phase7_llm_evaluation.py,
backend/ml/analysis/phase8_gemini_generalization.py, or either phase's
results//data/ directories -- both remain exactly reproducible.

CRITICAL: the Phase 8 primary 12-image evaluation set is NEVER read or
re-scored by this script. All new prompt experimentation runs only against
data/phase8_followup/, a freshly-sourced, non-overlapping dataset (verified
by build_phase8_followup_inventory.py). This is what prevents evaluation
leakage -- a new prompt tuned/selected against Phase 8's images and then
reported as if independent would be scientifically invalid.

Per this project's own sourcing effort, the follow-up dataset ended up
100% normal-labeled (zero new openly-licensed dysgraphia images were found
despite a bounded search pass) -- see data/phase8_followup/README.md. This
means the pre-registered "lowest FNR" prompt-selection criterion is
inapplicable (FNR is undefined with zero positive-class examples); this
script falls back explicitly to "lowest false-positive rate, tie-break by
fewest insufficient_evidence outcomes" and documents that substitution in
its own output rather than silently using a different criterion.

Subcommands (separate invocations for the proven free-tier Gemini budget,
20 requests/day/model):

    python -m ml.analysis.phase8_followup ablation --all
    python -m ml.analysis.phase8_followup freeze-winner       # no API calls
    python -m ml.analysis.phase8_followup consistency          # frozen prompt only
    python -m ml.analysis.phase8_followup cnn-comparison        # no API calls
    python -m ml.analysis.phase8_followup report                # no API calls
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
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.services.handwriting_service import resolve_checkpoint_path  # noqa: E402
from ml.analysis.phase8_followup_prompts import PROMPTS, PromptableGeminiProvider  # noqa: E402
from ml.cnn.inference import predict_image  # noqa: E402
from ml.vision.base import VisionProviderError, VisionProviderRateLimited, VisionProviderTimeout, VisionProviderUnavailable  # noqa: E402
from ml.vision.schemas import LLMVisionAssessment  # noqa: E402
from ml.vision.service import assess_image  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("phase8_followup")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DATASET_DIR = _REPO_ROOT / "data" / "phase8_followup"
_METADATA_CSV = _DATASET_DIR / "metadata.csv"
_OUTPUT_DIR = _REPO_ROOT / "results" / "phase8_followup"

_MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
_RETRYABLE = (VisionProviderUnavailable, VisionProviderRateLimited, VisionProviderTimeout)
_RETRY_DELAYS_SECONDS = [5, 15]
_POSITIVE_LEVELS = {"high", "moderate"}
_NEGATIVE_LEVELS = {"low"}


def _mime_type_for(path: Path) -> str:
    return _MIME_TYPES[path.suffix.lower()]


def _load_metadata() -> list[dict]:
    with open(_METADATA_CSV, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _included_rows() -> list[dict]:
    return [r for r in _load_metadata() if r["inclusion_status"] == "included"]


def _image_path(row: dict) -> Path:
    return _DATASET_DIR / row["folder"] / row["filename"]


def _binarize(risk_level: str | None) -> int | None:
    if risk_level in _POSITIVE_LEVELS:
        return 1
    if risk_level in _NEGATIVE_LEVELS:
        return 0
    return None


def _label_to_binary(provisional_label: str) -> int:
    return 1 if provisional_label == "potential_dysgraphia" else 0


def _build_provider(prompt_variant: str) -> PromptableGeminiProvider:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set in backend/.env -- cannot run a real evaluation.")
    return PromptableGeminiProvider(
        api_key=settings.gemini_api_key, model_name=settings.vision_model, temperature=settings.vision_temperature,
        prompt_text=PROMPTS[prompt_variant], prompt_variant_name=prompt_variant,
        timeout_seconds=settings.vision_request_timeout_seconds,
    )


@dataclass
class PredictionRecord:
    filename: str
    folder: str
    provisional_label: str
    prompt_variant: str
    condition_category: str
    provider: str | None
    model_name: str | None
    risk_level: str | None
    risk_score: float | None
    confidence: str | None
    observations: list[str]
    image_quality: dict | None
    limitations: list[str]
    timestamp_utc: str
    latency_seconds: float
    retries: int
    error: dict | None


def _call_with_retry(provider: PromptableGeminiProvider, image_bytes: bytes, mime_type: str) -> tuple[LLMVisionAssessment | None, float, int, dict | None]:
    """No label parameter exists in this call chain -- structurally identical
    guarantee to Phase 7/8's assess_image(provider, image_bytes, mime_type)."""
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


def _predictions_path() -> Path:
    return _OUTPUT_DIR / "phase8_followup_ablation_predictions.json"


def _load_existing_predictions() -> dict[str, dict]:
    """Keyed by 'filename::prompt_variant' for the upsert-cache."""
    path = _predictions_path()
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {f"{r['filename']}::{r['prompt_variant']}": r for r in json.load(f)}


def cmd_ablation(args: argparse.Namespace) -> None:
    rows = _included_rows()
    if args.limit:
        rows = rows[: args.limit]
    prompt_variants = list(PROMPTS.keys())

    existing = _load_existing_predictions()
    pending = [(row, variant) for row in rows for variant in prompt_variants if f"{row['filename']}::{variant}" not in existing]

    print(f"Planned API budget: {len(rows)} images x {len(prompt_variants)} prompts = {len(rows) * len(prompt_variants)} total pairs.")
    print(f"Already cached: {len(rows) * len(prompt_variants) - len(pending)}. New calls needed: {len(pending)}.")
    if not pending:
        print("Nothing new to call -- all (image, prompt) pairs already cached.")
        return

    providers = {variant: _build_provider(variant) for variant in prompt_variants}
    for i, (row, variant) in enumerate(pending, 1):
        path = _image_path(row)
        image_bytes = path.read_bytes()
        mime_type = _mime_type_for(path)
        logger.info("[%d/%d] assessing %s with prompt=%s ...", i, len(pending), row["filename"], variant)
        assessment, latency, retries, error = _call_with_retry(providers[variant], image_bytes, mime_type)

        record = PredictionRecord(
            filename=row["filename"], folder=row["folder"], provisional_label=row["provisional_label"],
            prompt_variant=variant, condition_category=row.get("condition_category", ""),
            provider=assessment.provider if assessment else None, model_name=assessment.model_name if assessment else None,
            risk_level=assessment.risk_level.value if assessment else None, risk_score=assessment.risk_score if assessment else None,
            confidence=assessment.confidence.value if assessment else None, observations=assessment.observations if assessment else [],
            image_quality=assessment.image_quality.model_dump() if assessment else None, limitations=assessment.limitations if assessment else [],
            timestamp_utc=datetime.now(timezone.utc).isoformat(), latency_seconds=latency, retries=retries, error=error,
        )
        existing[f"{row['filename']}::{variant}"] = asdict(record)

    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_predictions_path(), "w", encoding="utf-8") as f:
        json.dump(list(existing.values()), f, indent=2)
    logger.info("Wrote %s (%d cached records)", _predictions_path(), len(existing))


def _per_prompt_metrics(predictions: list[dict], prompt_variant: str) -> dict:
    subset = [r for r in predictions if r["prompt_variant"] == prompt_variant]
    classified = [r for r in subset if r["error"] is None and r["risk_level"] != "insufficient_evidence"]
    insufficient = [r for r in subset if r["error"] is None and r["risk_level"] == "insufficient_evidence"]
    errored = [r for r in subset if r["error"] is not None]

    y_true = [_label_to_binary(r["provisional_label"]) for r in classified]
    y_pred = [_binarize(r["risk_level"]) for r in classified]
    n_positive = sum(y_true)
    n_negative = len(y_true) - n_positive

    metrics = {
        "prompt_variant": prompt_variant, "n": len(subset), "n_classified": len(classified),
        "n_insufficient_evidence": len(insufficient), "n_provider_errors": len(errored),
        "n_positive_class_examples": n_positive, "n_negative_class_examples": n_negative,
    }
    if classified and n_positive > 0 and n_negative > 0:
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
        tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
        metrics.update({
            "accuracy": accuracy_score(y_true, y_pred), "precision": precision_score(y_true, y_pred, zero_division=0),
            "recall": recall_score(y_true, y_pred, zero_division=0), "f1": f1_score(y_true, y_pred, zero_division=0),
            "false_positive_rate": fp / (fp + tn) if (fp + tn) else None, "false_negative_rate": fn / (fn + tp) if (fn + tp) else None,
        })
    elif classified and n_negative > 0:
        fp = sum(1 for p in y_pred if p == 1)
        metrics.update({
            "accuracy": (len(y_pred) - fp) / len(y_pred), "false_positive_rate": fp / len(y_pred),
            "recall": None, "false_negative_rate": None,
            "note": "No positive-class (potential_dysgraphia) examples in this dataset -- recall/FNR/precision are undefined (0/0), not computed.",
        })
    else:
        metrics["note"] = "No classified examples to compute metrics from."
    return metrics


def cmd_freeze_winner(args: argparse.Namespace) -> None:
    if not _predictions_path().exists():
        logger.warning("No ablation predictions found -- run 'ablation' first.")
        return
    predictions = json.load(open(_predictions_path(), encoding="utf-8"))
    per_prompt = {variant: _per_prompt_metrics(predictions, variant) for variant in PROMPTS}

    has_positive_examples = any(m.get("n_positive_class_examples", 0) > 0 for m in per_prompt.values())
    if has_positive_examples:
        criterion = "lowest false-negative rate on the ablation set, tie-broken by F1 (pre-registered criterion)"
        ranked = sorted(PROMPTS.keys(), key=lambda v: (per_prompt[v].get("false_negative_rate") if per_prompt[v].get("false_negative_rate") is not None else 1.0, -(per_prompt[v].get("f1") or 0)))
    else:
        criterion = (
            "PRE-REGISTERED CRITERION (lowest FNR) WAS INAPPLICABLE: the follow-up dataset contains zero "
            "potential_dysgraphia examples (see README.md), so false-negative rate is undefined (0/0) for "
            "every prompt. Falling back, explicitly and documented here rather than silently: lowest "
            "false-positive rate on the ablation set, tie-broken by fewest insufficient_evidence outcomes."
        )
        ranked = sorted(
            PROMPTS.keys(),
            key=lambda v: (per_prompt[v].get("false_positive_rate") if per_prompt[v].get("false_positive_rate") is not None else 1.0, per_prompt[v]["n_insufficient_evidence"]),
        )
    winner = ranked[0]

    choice = {
        "criterion_used": criterion, "ranked_prompts_best_to_worst": ranked, "frozen_winner": winner,
        "per_prompt_metrics_that_drove_the_decision": per_prompt,
        "decided_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_DIR / "frozen_prompt_choice.json", "w", encoding="utf-8") as f:
        json.dump(choice, f, indent=2)
    logger.info("Frozen winner: %s (criterion: %s)", winner, criterion)

    with open(_OUTPUT_DIR / "prompt_comparison.csv", "w", newline="", encoding="utf-8") as f:
        fieldnames = ["prompt_variant", "n", "accuracy", "precision", "recall", "f1", "false_positive_rate", "false_negative_rate", "n_insufficient_evidence", "n_provider_errors"]
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for variant in PROMPTS:
            writer.writerow(per_prompt[variant])
    logger.info("Wrote %s and frozen_prompt_choice.json", _OUTPUT_DIR / "prompt_comparison.csv")


def cmd_consistency(args: argparse.Namespace) -> None:
    choice_path = _OUTPUT_DIR / "frozen_prompt_choice.json"
    if not choice_path.exists():
        logger.warning("No frozen_prompt_choice.json found -- run 'freeze-winner' first.")
        return
    winner = json.load(open(choice_path, encoding="utf-8"))["frozen_winner"]

    rows = _included_rows()[: args.subset_size]
    print(f"Planned API budget: {len(rows)} images x {args.runs} runs, prompt={winner} = {len(rows) * args.runs} calls.")

    provider = _build_provider(winner)
    per_image: dict[str, list[dict]] = {row["filename"]: [] for row in rows}
    for run_idx in range(args.runs):
        logger.info("=== consistency run %d/%d (prompt=%s) ===", run_idx + 1, args.runs, winner)
        for row in rows:
            path = _image_path(row)
            assessment, latency, retries, error = _call_with_retry(provider, path.read_bytes(), _mime_type_for(path))
            per_image[row["filename"]].append({
                "risk_level": assessment.risk_level.value if assessment else None,
                "risk_score": assessment.risk_score if assessment else None,
                "error": error,
            })

    per_image_summary = {}
    evaluable_binary_agreement = []
    evaluable_level_agreement = []
    evaluable_score_stdevs = []
    n_insufficient_data = 0
    for filename, runs_data in per_image.items():
        successful = [d for d in runs_data if d["error"] is None]
        levels = [d["risk_level"] for d in successful]
        binary = [_binarize(lvl) for lvl in levels]
        scores = [d["risk_score"] for d in successful if d["risk_score"] is not None]

        if len(successful) < 2:
            n_insufficient_data += 1
            per_image_summary[filename] = {"runs": runs_data, "status": "insufficient_data_to_assess_consistency"}
            continue

        level_unanimous = len(set(levels)) <= 1
        binary_unanimous = len(set(binary)) <= 1
        stdev = float(np.std(scores)) if len(scores) > 1 else 0.0
        evaluable_level_agreement.append(1.0 if level_unanimous else 0.0)
        evaluable_binary_agreement.append(1.0 if binary_unanimous else 0.0)
        evaluable_score_stdevs.append(stdev)
        per_image_summary[filename] = {
            "runs": runs_data, "status": "evaluable",
            "risk_level_unanimous": level_unanimous, "binary_classification_unanimous": binary_unanimous,
            "risk_score_stdev": stdev,
        }

    summary = {
        "frozen_prompt_used": winner, "n_images": len(rows), "runs_per_image": args.runs,
        "n_images_insufficient_data": n_insufficient_data, "n_images_evaluable": len(rows) - n_insufficient_data,
        "mean_risk_level_agreement_rate": float(np.mean(evaluable_level_agreement)) if evaluable_level_agreement else None,
        "mean_binary_classification_agreement_rate": float(np.mean(evaluable_binary_agreement)) if evaluable_binary_agreement else None,
        "mean_risk_score_stdev": float(np.mean(evaluable_score_stdevs)) if evaluable_score_stdevs else None,
        "note": "risk_level agreement and binary_classification agreement are reported separately -- Phase 8 showed these can differ (e.g. moderate<->high fluctuation is not a classification failure).",
        "per_image": per_image_summary,
    }
    with open(_OUTPUT_DIR / "consistency_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "consistency_results.json")


def cmd_cnn_comparison(args: argparse.Namespace) -> None:
    rows = _included_rows()
    checkpoint_path = resolve_checkpoint_path()
    logger.info("CNN comparison: %d images, checkpoint=%s (no API cost).", len(rows), checkpoint_path or "(untrained backbone)")
    results = []
    for row in rows:
        path = _image_path(row)
        try:
            output = predict_image(path.read_bytes(), checkpoint_path=checkpoint_path)
            results.append({"filename": row["filename"], "provisional_label": row["provisional_label"],
                             "cnn_predicted_class": output.predicted_class,
                             "cnn_positive_class_probability": output.class_probabilities.get("potential_dysgraphia"), "cnn_error": None})
        except Exception as exc:  # noqa: BLE001
            results.append({"filename": row["filename"], "provisional_label": row["provisional_label"],
                             "cnn_predicted_class": None, "cnn_positive_class_probability": None, "cnn_error": str(exc)})
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_DIR / "cnn_predictions.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "cnn_predictions.json")


def _write_robustness_and_error_analysis(predictions: list[dict], metadata_by_filename: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    conditions = sorted({r["condition_category"] for r in predictions} - {""})
    robustness_rows = []
    for variant in PROMPTS:
        for condition in conditions:
            subset = [r for r in predictions if r["prompt_variant"] == variant and r["condition_category"] == condition
                      and r["error"] is None and r["risk_level"] != "insufficient_evidence"]
            if len(subset) < 3:
                robustness_rows.append({"prompt_variant": variant, "condition": condition, "n": len(subset), "positive_prediction_rate_percent": "insufficient sample"})
                continue
            preds = [_binarize(r["risk_level"]) for r in subset]
            robustness_rows.append({"prompt_variant": variant, "condition": condition, "n": len(subset), "positive_prediction_rate_percent": float(np.mean(preds)) * 100})

    error_rows = []
    for r in predictions:
        if r["error"] is not None:
            is_error = True
        elif r["risk_level"] == "insufficient_evidence":
            is_error = False  # not an error; a valid abstention, but still worth recording context for
        else:
            predicted = _binarize(r["risk_level"])
            actual = _label_to_binary(r["provisional_label"])
            is_error = predicted != actual

        if not is_error and r["risk_level"] != "insufficient_evidence":
            continue

        meta = metadata_by_filename.get(r["filename"], {})
        error_rows.append({
            "filename": r["filename"], "provisional_label": r["provisional_label"], "predicted_risk_level": r["risk_level"],
            "risk_score": r["risk_score"], "prompt_variant": r["prompt_variant"], "condition_category": r["condition_category"],
            "blur_flag": meta.get("blur_flag", ""), "rotation_bucket": meta.get("rotation_bucket", ""), "clutter_flag": meta.get("clutter_flag", ""),
            "photographed_or_scanned": meta.get("photographed_or_scanned", ""), "observations": "; ".join(r["observations"][:2]) if r["observations"] else "",
            "error_type": r["error"]["error_type"] if r["error"] else ("insufficient_evidence" if r["risk_level"] == "insufficient_evidence" else "misclassification"),
        })
    return robustness_rows, error_rows


def cmd_report(args: argparse.Namespace) -> None:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if not _predictions_path().exists():
        logger.warning("No ablation predictions found -- run 'ablation' first. Aborting report.")
        return
    predictions = json.load(open(_predictions_path(), encoding="utf-8"))
    metadata_by_filename = {r["filename"]: r for r in _load_metadata()}

    choice_path = _OUTPUT_DIR / "frozen_prompt_choice.json"
    frozen_choice = json.load(open(choice_path, encoding="utf-8")) if choice_path.exists() else None

    robustness_rows, error_rows = _write_robustness_and_error_analysis(predictions, metadata_by_filename)
    with open(_OUTPUT_DIR / "robustness_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["prompt_variant", "condition", "n", "positive_prediction_rate_percent"])
        writer.writeheader()
        writer.writerows(robustness_rows)
    with open(_OUTPUT_DIR / "error_analysis.csv", "w", newline="", encoding="utf-8") as f:
        fieldnames = ["filename", "provisional_label", "predicted_risk_level", "risk_score", "prompt_variant", "condition_category",
                      "blur_flag", "rotation_bucket", "clutter_flag", "photographed_or_scanned", "observations", "error_type"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(error_rows)

    consistency_path = _OUTPUT_DIR / "consistency_results.json"
    consistency = json.load(open(consistency_path, encoding="utf-8")) if consistency_path.exists() else None
    cnn_path = _OUTPUT_DIR / "cnn_predictions.json"
    cnn_predictions = json.load(open(cnn_path, encoding="utf-8")) if cnn_path.exists() else None

    if frozen_choice:
        winner = frozen_choice["frozen_winner"]
        winner_preds = [r for r in predictions if r["prompt_variant"] == winner and r["error"] is None and r["risk_level"] != "insufficient_evidence"]
        y_true = [_label_to_binary(r["provisional_label"]) for r in winner_preds]
        y_pred = [_binarize(r["risk_level"]) for r in winner_preds]
        if y_true and len(set(y_true)) > 1:
            cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
            fig, ax = plt.subplots(figsize=(5.5, 5))
            ax.imshow(cm, cmap="Blues")
            labels = ["normal", "potential_dysgraphia"]
            ax.set_xticks([0, 1]); ax.set_xticklabels(labels, rotation=20)
            ax.set_yticks([0, 1]); ax.set_yticklabels(labels)
            ax.set_title(f"Phase 8 follow-up: {winner} confusion matrix", fontsize=10)
            for i in range(2):
                for j in range(2):
                    ax.text(j, i, str(cm[i][j]), ha="center", va="center")
            fig.tight_layout(); fig.savefig(_OUTPUT_DIR / "confusion_matrix.png", dpi=150); plt.close(fig)
        else:
            fig, ax = plt.subplots(figsize=(5.5, 3))
            ax.text(0.5, 0.5, "No confusion matrix: dataset has only one class\n(zero potential_dysgraphia examples)", ha="center", va="center")
            ax.axis("off")
            fig.savefig(_OUTPUT_DIR / "confusion_matrix.png", dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4))
    variants = list(PROMPTS.keys())
    fp_rates = [_per_prompt_metrics(predictions, v).get("false_positive_rate") or 0 for v in variants]
    ax.bar(variants, fp_rates, color="tab:red")
    ax.set_ylabel("false_positive_rate"); ax.set_title("Phase 8 follow-up: prompt comparison (false-positive rate)")
    plt.setp(ax.get_xticklabels(), rotation=15, ha="right")
    fig.tight_layout(); fig.savefig(_OUTPUT_DIR / "prompt_comparison.png", dpi=150); plt.close(fig)

    conditions = sorted({r["condition"] for r in robustness_rows})
    has_any_numeric_cell = any(isinstance(r["positive_prediction_rate_percent"], (int, float)) for r in robustness_rows)
    fig, ax = plt.subplots(figsize=(8, 4))
    if not has_any_numeric_cell:
        ax.text(0.5, 0.5, "No chart: every (prompt, condition) cell has n<3 (\"insufficient sample\")\n"
                           "-- see robustness_results.csv for exact per-cell n.", ha="center", va="center", wrap=True)
        ax.axis("off")
    else:
        width = 0.25
        x = np.arange(len(conditions))
        for i, variant in enumerate(variants):
            vals = []
            for c in conditions:
                row = next((r for r in robustness_rows if r["prompt_variant"] == variant and r["condition"] == c), None)
                vals.append(row["positive_prediction_rate_percent"] if row and isinstance(row["positive_prediction_rate_percent"], (int, float)) else None)
            # Only plot bars for cells with real numeric data; leave insufficient-sample cells visibly absent.
            xs = [x[j] + i * width for j, v in enumerate(vals) if v is not None]
            ys = [v for v in vals if v is not None]
            ax.bar(xs, ys, width, label=variant)
        ax.set_xticks(x + width); ax.set_xticklabels(conditions, rotation=15, ha="right")
        ax.set_ylabel("positive_prediction_rate_percent"); ax.set_title("Phase 8 follow-up: robustness by condition\n(bars shown only where n>=3; see robustness_results.csv for cells omitted as insufficient sample)")
        ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(_OUTPUT_DIR / "robustness_by_condition.png", dpi=150); plt.close(fig)

    summary = {
        "dataset": "phase8_followup", "n_dataset_images_included": len(_included_rows()),
        "frozen_prompt_choice": frozen_choice, "n_ablation_predictions": len(predictions),
        "consistency_run": consistency is not None, "cnn_comparison_run": cnn_predictions is not None,
        "n_error_rows": len(error_rows),
        "sections_not_yet_run": [name for name, present in [("consistency", consistency is not None), ("cnn_comparison", cnn_predictions is not None)] if not present],
    }
    with open(_OUTPUT_DIR / "phase8_followup_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps(summary, indent=2))
    print(f"\nrobustness_results.csv: {len(robustness_rows)} rows; error_analysis.csv: {len(error_rows)} rows")
    print(f"NOT YET RUN: {summary['sections_not_yet_run']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="phase", required=True)

    p_ablation = subparsers.add_parser("ablation")
    p_ablation.add_argument("--limit", type=int, default=None)
    p_ablation.add_argument("--all", action="store_true")
    p_ablation.set_defaults(func=cmd_ablation)

    p_freeze = subparsers.add_parser("freeze-winner")
    p_freeze.set_defaults(func=cmd_freeze_winner)

    p_consistency = subparsers.add_parser("consistency")
    p_consistency.add_argument("--subset-size", type=int, default=6)
    p_consistency.add_argument("--runs", type=int, default=3)
    p_consistency.set_defaults(func=cmd_consistency)

    p_cnn = subparsers.add_parser("cnn-comparison")
    p_cnn.set_defaults(func=cmd_cnn_comparison)

    p_report = subparsers.add_parser("report")
    p_report.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
