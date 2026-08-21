"""Pre-registered, leakage-controlled evaluation of Gemini (Prompt A =
historical baseline, Prompt B = frozen Phase 8 Follow-up winner) against the
CNN's own leakage-free test split (37 images: 17 potential_dysgraphia, 20
low_potential_dysgraphia; data/processed_leakage_free/test/, mapped 1:1 and
byte-verified against data/raw/Dataset_Dysgraphia_Handwriting/ by
ml.data_prep.build_mendeley_test_mapping).

IMPORTANT FRAMING (do not weaken when reporting): this split is
leakage-controlled for Gemini (no Gemini decision -- prompt selection,
threshold, provider choice -- was ever influenced by these images) but is
NOT an independent, out-of-distribution generalization test the way Phase
8's separately-sourced web images were. It is the same dataset family and
controlled visual style (black background, white ink, narrow crops) as the
CNN's own training data -- just a held-out split. Results here speak to
Gemini's sensitivity ON THIS DATASET'S VISUAL STYLE, not to realistic-photo
robustness (blur/rotation/clutter), which remains exactly as data-starved
(n=4-5 positive examples project-wide) as after the Phase 8 Follow-up.

PRE-REGISTERED INTERPRETATION FRAMEWORK (written before any API call; do not
revise after seeing results):
  - If Prompt B shows materially higher recall than Prompt A (non-overlapping
    or clearly favorable 95% CIs): report as evidence of improved sensitivity
    ON THIS DATASET'S VISUAL STYLE. Do NOT claim realistic-photo robustness
    improved.
  - If Prompt B's recall is statistically indistinguishable from Prompt A's:
    report that the Follow-up's normal-image false-positive improvement did
    NOT translate into a measurable sensitivity change here.
  - If Prompt B's recall is materially lower than Prompt A's: report the
    sensitivity trade-off honestly.
  - Under NO outcome does this script or its results change
    unified_vision_provider away from "cnn", or modify any Phase 7/8/
    Follow-up artifact.

Both prompts are imported, never redefined, from their existing homes
(ml.vision.prompt / ml.analysis.phase8_followup_prompts) -- byte-identity to
the historical baseline and the frozen Follow-up winner is guaranteed by
direct import, not re-typed text.

Subcommands (separate invocations for the proven free-tier Gemini budget):
    python -m ml.analysis.gemini_mendeley_evaluation preflight            # no API calls
    python -m ml.analysis.gemini_mendeley_evaluation cnn-predictions       # no API calls
    python -m ml.analysis.gemini_mendeley_evaluation gemini-eval --all
    python -m ml.analysis.gemini_mendeley_evaluation consistency           # frozen Prompt B only
    python -m ml.analysis.gemini_mendeley_evaluation report                # no API calls
"""

import argparse
import csv
import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
import numpy as np
from scipy import stats
from sklearn.metrics import confusion_matrix

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.services.handwriting_service import resolve_checkpoint_path  # noqa: E402
from ml.analysis.phase8_followup_prompts import PROMPT_B_STRUCTURED, PromptableGeminiProvider  # noqa: E402
from ml.cnn.inference import predict_image  # noqa: E402
from ml.vision.base import VisionProviderError, VisionProviderRateLimited, VisionProviderTimeout, VisionProviderUnavailable  # noqa: E402
from ml.vision.prompt import HANDWRITING_ASSESSMENT_PROMPT as PROMPT_A_BASELINE  # noqa: E402
from ml.vision.schemas import LLMVisionAssessment  # noqa: E402
from ml.vision.service import assess_image  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("gemini_mendeley_evaluation")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_MAPPING_PATH = _REPO_ROOT / "results" / "gemini_mendeley_evaluation" / "filename_mapping.json"
_OUTPUT_DIR = _REPO_ROOT / "results" / "gemini_mendeley_evaluation"

_MIME_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
_RETRYABLE = (VisionProviderUnavailable, VisionProviderRateLimited, VisionProviderTimeout)
_RETRY_DELAYS_SECONDS = [5, 15]
_POSITIVE_LEVELS = {"high", "moderate"}
_NEGATIVE_LEVELS = {"low"}

PROMPTS = {"A_baseline": PROMPT_A_BASELINE, "B_structured": PROMPT_B_STRUCTURED}


def cmd_preflight(args: argparse.Namespace) -> None:
    """Step 2 of the pre-registered plan: prompt byte-identity check. Step 1
    (filename mapping) is a separate script -- ml.data_prep.build_mendeley_test_mapping
    -- re-verified here for presence, not re-derived."""
    if not _MAPPING_PATH.exists():
        raise SystemExit("STOPPING: filename_mapping.json not found -- run ml.data_prep.build_mendeley_test_mapping first.")
    mapping = json.load(open(_MAPPING_PATH, encoding="utf-8"))
    assert mapping["n_total"] == 37, f"Expected 37 mapped images, found {mapping['n_total']}."
    assert mapping["all_byte_identical_to_raw"] is True

    from ml.vision.prompt import HANDWRITING_ASSESSMENT_PROMPT as _live_prompt_a
    assert PROMPT_A_BASELINE is _live_prompt_a, "PROMPT_A_BASELINE is not the live ml.vision.prompt object -- import identity broken."
    from ml.analysis.phase8_followup_prompts import PROMPT_B_STRUCTURED as _live_prompt_b
    assert PROMPT_B_STRUCTURED is _live_prompt_b, "PROMPT_B_STRUCTURED is not the live phase8_followup_prompts object -- import identity broken."

    hash_a = hashlib.sha256(PROMPT_A_BASELINE.encode()).hexdigest()
    hash_b = hashlib.sha256(PROMPT_B_STRUCTURED.encode()).hexdigest()
    print("Pre-flight checks passed:")
    print(f"  filename mapping: {mapping['n_total']} images (17 potential_dysgraphia, 20 low_potential_dysgraphia), all byte-identical to raw")
    print(f"  Prompt A (baseline) sha256: {hash_a}  -- imported directly from ml.vision.prompt, never redefined")
    print(f"  Prompt B (frozen Follow-up winner) sha256: {hash_b}  -- imported directly from ml.analysis.phase8_followup_prompts, never redefined")
    print("No prompt text is edited after this check. Ready to proceed.")


def cmd_cnn_predictions(args: argparse.Namespace) -> None:
    """No per-image CNN predictions file exists for this test split prior to
    this script (test_metrics.json has only aggregate metrics). This runs the
    frozen checkpoint once per image via the existing predict_image() --
    a deterministic, read-only forward pass, not retraining/tuning -- to
    produce the missing per-image file needed for the paired comparison."""
    mapping = json.load(open(_MAPPING_PATH, encoding="utf-8"))["mappings"]
    checkpoint_path = resolve_checkpoint_path()
    logger.info("CNN predictions: %d images, checkpoint=%s (no API cost, no retraining).", len(mapping), checkpoint_path)

    results = []
    for row in mapping:
        path = _REPO_ROOT / row["raw_path"]
        try:
            output = predict_image(path.read_bytes(), checkpoint_path=checkpoint_path)
            results.append({
                "filename": row["filename"], "class_name": row["class_name"],
                "cnn_predicted_class": output.predicted_class,
                "cnn_positive_class_probability": output.class_probabilities.get("potential_dysgraphia"),
                "cnn_confidence": output.confidence, "cnn_error": None,
            })
        except Exception as exc:  # noqa: BLE001
            results.append({"filename": row["filename"], "class_name": row["class_name"],
                             "cnn_predicted_class": None, "cnn_positive_class_probability": None, "cnn_confidence": None, "cnn_error": str(exc)})

    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_DIR / "cnn_predictions.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    correct = sum(1 for r in results if r["cnn_predicted_class"] == r["class_name"])
    logger.info("Wrote %s (%d/%d match the aggregate metrics' implied accuracy of ~86.5%%)", _OUTPUT_DIR / "cnn_predictions.json", correct, len(results))


@dataclass
class PredictionRecord:
    filename: str
    class_name: str
    prompt_variant: str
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


def _mime_type_for(path: Path) -> str:
    return _MIME_TYPES[path.suffix.lower()]


def _binarize(risk_level: str | None) -> int | None:
    if risk_level in _POSITIVE_LEVELS:
        return 1
    if risk_level in _NEGATIVE_LEVELS:
        return 0
    return None


def _label_to_binary(class_name: str) -> int:
    return 1 if class_name == "potential_dysgraphia" else 0


def _build_provider(prompt_variant: str) -> PromptableGeminiProvider:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set in backend/.env -- cannot run a real evaluation.")
    return PromptableGeminiProvider(
        api_key=settings.gemini_api_key, model_name=settings.vision_model, temperature=settings.vision_temperature,
        prompt_text=PROMPTS[prompt_variant], prompt_variant_name=prompt_variant, timeout_seconds=settings.vision_request_timeout_seconds,
    )


def _call_with_retry(provider: PromptableGeminiProvider, image_bytes: bytes, mime_type: str) -> tuple[LLMVisionAssessment | None, float, int, dict | None]:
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
    return _OUTPUT_DIR / "gemini_predictions.json"


def _load_existing_predictions() -> dict[str, dict]:
    path = _predictions_path()
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {f"{r['filename']}::{r['prompt_variant']}": r for r in json.load(f)}


def cmd_gemini_eval(args: argparse.Namespace) -> None:
    mapping = json.load(open(_MAPPING_PATH, encoding="utf-8"))["mappings"]
    if args.limit:
        mapping = mapping[: args.limit]
    prompt_variants = list(PROMPTS.keys())

    existing = _load_existing_predictions()
    pending = [(row, variant) for row in mapping for variant in prompt_variants if f"{row['filename']}::{variant}" not in existing]

    print(f"Planned API budget: {len(mapping)} images x {len(prompt_variants)} prompts = {len(mapping) * len(prompt_variants)} total pairs.")
    print(f"Already cached: {len(mapping) * len(prompt_variants) - len(pending)}. New calls needed: {len(pending)}.")
    if not pending:
        print("Nothing new to call.")
        return

    providers = {variant: _build_provider(variant) for variant in prompt_variants}
    for i, (row, variant) in enumerate(pending, 1):
        path = _REPO_ROOT / row["raw_path"]
        image_bytes = path.read_bytes()
        mime_type = _mime_type_for(path)
        logger.info("[%d/%d] assessing %s with prompt=%s ...", i, len(pending), row["filename"], variant)
        assessment, latency, retries, error = _call_with_retry(providers[variant], image_bytes, mime_type)

        record = PredictionRecord(
            filename=row["filename"], class_name=row["class_name"], prompt_variant=variant,
            provider=assessment.provider if assessment else None, model_name=assessment.model_name if assessment else None,
            risk_level=assessment.risk_level.value if assessment else None, risk_score=assessment.risk_score if assessment else None,
            confidence=assessment.confidence.value if assessment else None, observations=assessment.observations if assessment else [],
            image_quality=assessment.image_quality.model_dump() if assessment else None, limitations=assessment.limitations if assessment else [],
            timestamp_utc=datetime.now(timezone.utc).isoformat(), latency_seconds=latency, retries=retries, error=error,
        )
        existing[f"{row['filename']}::{variant}"] = asdict(record)
        # Save incrementally so a multi-day run never loses progress.
        _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with open(_predictions_path(), "w", encoding="utf-8") as f:
            json.dump(list(existing.values()), f, indent=2)

    logger.info("Wrote %s (%d cached records)", _predictions_path(), len(existing))


def cmd_consistency(args: argparse.Namespace) -> None:
    mapping = json.load(open(_MAPPING_PATH, encoding="utf-8"))["mappings"]
    positive = [r for r in mapping if r["class_name"] == "potential_dysgraphia"][: args.subset_size // 2]
    negative = [r for r in mapping if r["class_name"] == "low_potential_dysgraphia"][: args.subset_size - len(positive)]
    subset = positive + negative
    print(f"Planned API budget: {len(subset)} images x {args.runs} runs, prompt=B_structured = {len(subset) * args.runs} calls.")

    provider = _build_provider("B_structured")
    per_image: dict[str, list[dict]] = {row["filename"]: [] for row in subset}
    for run_idx in range(args.runs):
        logger.info("=== consistency run %d/%d (prompt=B_structured) ===", run_idx + 1, args.runs)
        for row in subset:
            path = _REPO_ROOT / row["raw_path"]
            assessment, latency, retries, error = _call_with_retry(provider, path.read_bytes(), _mime_type_for(path))
            per_image[row["filename"]].append({"risk_level": assessment.risk_level.value if assessment else None,
                                                "risk_score": assessment.risk_score if assessment else None, "error": error})

    per_image_summary = {}
    level_agree, binary_agree, score_stdevs = [], [], []
    n_insufficient = 0
    for filename, runs_data in per_image.items():
        successful = [d for d in runs_data if d["error"] is None]
        levels = [d["risk_level"] for d in successful]
        binary = [_binarize(lvl) for lvl in levels]
        scores = [d["risk_score"] for d in successful if d["risk_score"] is not None]
        if len(successful) < 2:
            n_insufficient += 1
            per_image_summary[filename] = {"runs": runs_data, "status": "insufficient_data_to_assess_consistency"}
            continue
        level_unanimous = len(set(levels)) <= 1
        binary_unanimous = len(set(binary)) <= 1
        stdev = float(np.std(scores)) if len(scores) > 1 else 0.0
        level_agree.append(1.0 if level_unanimous else 0.0)
        binary_agree.append(1.0 if binary_unanimous else 0.0)
        score_stdevs.append(stdev)
        per_image_summary[filename] = {"runs": runs_data, "status": "evaluable", "risk_level_unanimous": level_unanimous,
                                        "binary_classification_unanimous": binary_unanimous, "risk_score_stdev": stdev}

    summary = {
        "frozen_prompt_used": "B_structured", "n_images": len(subset), "runs_per_image": args.runs,
        "n_images_insufficient_data": n_insufficient, "n_images_evaluable": len(subset) - n_insufficient,
        "mean_risk_level_agreement_rate": float(np.mean(level_agree)) if level_agree else None,
        "mean_binary_classification_agreement_rate": float(np.mean(binary_agree)) if binary_agree else None,
        "mean_risk_score_stdev": float(np.mean(score_stdevs)) if score_stdevs else None,
        "per_image": per_image_summary,
    }
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_OUTPUT_DIR / "consistency_results.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "consistency_results.json")


# ---------------------------------------------------------------------------
# report: statistics (Clopper-Pearson CIs, McNemar's exact test), no API calls
# ---------------------------------------------------------------------------


def _clopper_pearson_ci(successes: int, n: int, confidence: float = 0.95) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    result = stats.binomtest(successes, n, p=0.5)
    ci = result.proportion_ci(confidence_level=confidence, method="exact")
    return ci.low, ci.high


def _proportion_with_ci(successes: int, n: int) -> dict:
    if n == 0:
        return {"point_estimate": None, "n": 0, "ci_95_low": None, "ci_95_high": None}
    lo, hi = _clopper_pearson_ci(successes, n)
    return {"point_estimate": successes / n, "n": n, "ci_95_low": lo, "ci_95_high": hi, "ci_method": "Clopper-Pearson exact binomial"}


def _prompt_metrics_with_ci(predictions: list[dict], cnn_by_filename: dict[str, dict], prompt_variant: str) -> dict:
    subset = [r for r in predictions if r["prompt_variant"] == prompt_variant]
    classified = [r for r in subset if r["error"] is None and r["risk_level"] != "insufficient_evidence"]
    insufficient = [r for r in subset if r["error"] is None and r["risk_level"] == "insufficient_evidence"]
    errored = [r for r in subset if r["error"] is not None]

    y_true = [_label_to_binary(r["class_name"]) for r in classified]
    y_pred = [_binarize(r["risk_level"]) for r in classified]

    metrics = {"prompt_variant": prompt_variant, "n_total": len(subset), "n_classified": len(classified),
               "n_insufficient_evidence": len(insufficient), "n_provider_errors": len(errored)}

    if classified and len(set(y_true)) > 1:
        cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
        tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
        metrics["confusion_matrix"] = cm
        metrics["confusion_matrix_labels"] = ["low_potential_dysgraphia(0)", "potential_dysgraphia(1)"]
        metrics["accuracy"] = _proportion_with_ci(tp + tn, len(y_true))
        metrics["recall_sensitivity"] = _proportion_with_ci(tp, tp + fn) if (tp + fn) else None
        metrics["specificity"] = _proportion_with_ci(tn, tn + fp) if (tn + fp) else None
        metrics["false_positive_rate"] = _proportion_with_ci(fp, fp + tn) if (fp + tn) else None
        metrics["false_negative_rate"] = _proportion_with_ci(fn, fn + tp) if (fn + tp) else None
        metrics["precision"] = _proportion_with_ci(tp, tp + fp) if (tp + fp) else None
        # F1 is a ratio of correlated counts (harmonic mean of precision/recall) -- report the point
        # estimate directly; do not apply a binomial CI to it (documented in the plan as a known caveat).
        precision_pt = tp / (tp + fp) if (tp + fp) else 0.0
        recall_pt = tp / (tp + fn) if (tp + fn) else 0.0
        metrics["f1_point_estimate"] = (2 * precision_pt * recall_pt / (precision_pt + recall_pt)) if (precision_pt + recall_pt) else 0.0
        metrics["f1_ci_note"] = "F1 is a ratio of correlated counts; no binomial CI is reported for it (bootstrap CI would be needed for a rigorous interval, not computed here)."

    paired = [(r, cnn_by_filename.get(r["filename"])) for r in classified if cnn_by_filename.get(r["filename"], {}).get("cnn_error") is None]
    if paired:
        gemini_correct = [_binarize(g["risk_level"]) == _label_to_binary(g["class_name"]) for g, c in paired]
        cnn_correct = [(c["cnn_predicted_class"] == g["class_name"]) for g, c in paired]
        both_correct = sum(1 for gc, cc in zip(gemini_correct, cnn_correct, strict=True) if gc and cc)
        both_incorrect = sum(1 for gc, cc in zip(gemini_correct, cnn_correct, strict=True) if not gc and not cc)
        gemini_only = sum(1 for gc, cc in zip(gemini_correct, cnn_correct, strict=True) if gc and not cc)
        cnn_only = sum(1 for gc, cc in zip(gemini_correct, cnn_correct, strict=True) if not gc and cc)
        discordant = gemini_only + cnn_only
        if discordant > 0:
            mcnemar_p = stats.binomtest(min(gemini_only, cnn_only), discordant, p=0.5).pvalue
        else:
            mcnemar_p = 1.0
        metrics["paired_cnn_vs_gemini"] = {
            "n_paired": len(paired), "both_correct": both_correct, "both_incorrect": both_incorrect,
            "gemini_only_correct": gemini_only, "cnn_only_correct": cnn_only,
            "mcnemar_exact_p_value": mcnemar_p,
            "interpretation": "p < 0.05 indicates the two models' error patterns differ significantly (exact binomial test on discordant pairs).",
        }

    return metrics


def _write_error_analysis(predictions: list[dict], cnn_by_filename: dict[str, dict]) -> int:
    rows = []
    for r in predictions:
        cnn = cnn_by_filename.get(r["filename"])
        if r["error"] is not None:
            error_type = "provider_error"
        elif r["risk_level"] == "insufficient_evidence":
            error_type = "insufficient_evidence"
        else:
            predicted = _binarize(r["risk_level"])
            actual = _label_to_binary(r["class_name"])
            error_type = "misclassification" if predicted != actual else None
        if error_type is None:
            continue
        rows.append({
            "filename": r["filename"], "class_name": r["class_name"], "prompt_variant": r["prompt_variant"],
            "predicted_risk_level": r["risk_level"], "risk_score": r["risk_score"],
            "cnn_predicted_class": cnn["cnn_predicted_class"] if cnn else None,
            "observations": "; ".join(r["observations"][:2]) if r["observations"] else "",
            "error_type": error_type,
        })
    path = _OUTPUT_DIR / "error_analysis.csv"
    fieldnames = ["filename", "class_name", "prompt_variant", "predicted_risk_level", "risk_score", "cnn_predicted_class", "observations", "error_type"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def cmd_report(args: argparse.Namespace) -> None:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if not _predictions_path().exists():
        logger.warning("No gemini_predictions.json found -- run 'gemini-eval' first. Aborting report.")
        return
    predictions = json.load(open(_predictions_path(), encoding="utf-8"))
    cnn_path = _OUTPUT_DIR / "cnn_predictions.json"
    cnn_predictions = json.load(open(cnn_path, encoding="utf-8")) if cnn_path.exists() else []
    cnn_by_filename = {r["filename"]: r for r in cnn_predictions}

    per_prompt = {variant: _prompt_metrics_with_ci(predictions, cnn_by_filename, variant) for variant in PROMPTS}
    n_errors = _write_error_analysis(predictions, cnn_by_filename)

    cnn_classified = [r for r in cnn_predictions if r["cnn_error"] is None]
    cnn_y_true = [_label_to_binary(r["class_name"]) for r in cnn_classified]
    cnn_y_pred = [1 if r["cnn_predicted_class"] == "potential_dysgraphia" else 0 for r in cnn_classified]
    cnn_metrics = {}
    if cnn_classified and len(set(cnn_y_true)) > 1:
        cm = confusion_matrix(cnn_y_true, cnn_y_pred, labels=[0, 1]).tolist()
        tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
        cnn_metrics = {
            "n": len(cnn_classified), "confusion_matrix": cm,
            "accuracy": _proportion_with_ci(tp + tn, len(cnn_y_true)),
            "recall_sensitivity": _proportion_with_ci(tp, tp + fn) if (tp + fn) else None,
            "specificity": _proportion_with_ci(tn, tn + fp) if (tn + fp) else None,
        }

    consistency_path = _OUTPUT_DIR / "consistency_results.json"
    consistency = json.load(open(consistency_path, encoding="utf-8")) if consistency_path.exists() else None

    summary = {
        "framing_reminder": (
            "Leakage-controlled for Gemini (never touched by any Gemini decision), NOT an independent "
            "out-of-distribution generalization test -- same dataset family/visual style as the CNN's own "
            "training data. Results speak to sensitivity on this dataset's visual style, not realistic-photo "
            "robustness."
        ),
        "labels_are_dataset_provided_labels_not_independently_clinically_verified": True,
        "cnn_baseline_on_this_split": cnn_metrics,
        "per_prompt_gemini_metrics": per_prompt,
        "n_error_rows": n_errors,
        "consistency_run": consistency is not None,
        "unified_vision_provider_unchanged": "cnn",
    }
    with open(_OUTPUT_DIR / "evaluation_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # Confusion matrices for each prompt.
    for variant in PROMPTS:
        cm = per_prompt[variant].get("confusion_matrix")
        if not cm:
            continue
        fig, ax = plt.subplots(figsize=(5.5, 5))
        ax.imshow(cm, cmap="Blues")
        labels = ["low_potential_dysgraphia", "potential_dysgraphia"]
        ax.set_xticks([0, 1]); ax.set_xticklabels(labels, rotation=20)
        ax.set_yticks([0, 1]); ax.set_yticklabels(labels)
        ax.set_title(f"Gemini ({variant}) vs. Mendeley test-split labels", fontsize=9)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(cm[i][j]), ha="center", va="center")
        fig.tight_layout(); fig.savefig(_OUTPUT_DIR / f"confusion_matrix_{variant}.png", dpi=150); plt.close(fig)

    # Recall comparison with CIs (the primary pre-registered comparison).
    fig, ax = plt.subplots(figsize=(6, 4))
    names, means, err_low, err_high = [], [], [], []
    for variant in PROMPTS:
        r = per_prompt[variant].get("recall_sensitivity")
        if r and r["point_estimate"] is not None:
            names.append(variant); means.append(r["point_estimate"])
            err_low.append(r["point_estimate"] - r["ci_95_low"]); err_high.append(r["ci_95_high"] - r["point_estimate"])
    if cnn_metrics.get("recall_sensitivity"):
        r = cnn_metrics["recall_sensitivity"]
        names.append("CNN"); means.append(r["point_estimate"])
        err_low.append(r["point_estimate"] - r["ci_95_low"]); err_high.append(r["ci_95_high"] - r["point_estimate"])
    if names:
        ax.bar(names, means, yerr=[err_low, err_high], capsize=5, color=["tab:blue", "tab:orange", "tab:green"][: len(names)])
        ax.set_ylabel("recall (sensitivity)"); ax.set_ylim(0, 1.05)
        ax.set_title("Recall with 95% CI (Clopper-Pearson): CNN vs. Gemini prompts")
        fig.tight_layout(); fig.savefig(_OUTPUT_DIR / "recall_comparison.png", dpi=150)
    plt.close(fig)

    print(json.dumps(summary, indent=2, default=str))
    print(f"\nerror_analysis.csv: {n_errors} rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="phase", required=True)

    subparsers.add_parser("preflight").set_defaults(func=cmd_preflight)
    subparsers.add_parser("cnn-predictions").set_defaults(func=cmd_cnn_predictions)

    p_eval = subparsers.add_parser("gemini-eval")
    p_eval.add_argument("--limit", type=int, default=None)
    p_eval.add_argument("--all", action="store_true")
    p_eval.set_defaults(func=cmd_gemini_eval)

    p_consistency = subparsers.add_parser("consistency")
    p_consistency.add_argument("--subset-size", type=int, default=6)
    p_consistency.add_argument("--runs", type=int, default=3)
    p_consistency.set_defaults(func=cmd_consistency)

    subparsers.add_parser("report").set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
