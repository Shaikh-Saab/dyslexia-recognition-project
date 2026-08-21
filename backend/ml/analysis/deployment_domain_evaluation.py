"""Deployment-domain evaluation: does Gemini (frozen Prompt B) stop the CNN's
near-constant-positive behavior on REALISTIC external photographs, not just
on the controlled Mendeley test split?

This is a narrow, behavioral question, not an accuracy-maximization one. The
CNN has already been shown, independently, to collapse into a near-constant-
positive classifier on two separate realistic external sets:
  - Phase 6 external held-out (17 images): 100% predicted positive on BOTH
    the normal folder (mean p=0.72) and the potential_dysgraphia folder
    (mean p=0.83) -- results/phase6_domain_adaptation/external_held_out_results.json.
  - Phase 8 external (12 images, 8 normal + 4 potential_dysgraphia): CNN
    accuracy 33.3%, FPR 100% (all 8 normal images predicted positive), FNR 0%
    -- results/phase8_gemini_generalization/phase8_summary.json.

PRIMARY EVALUATION POOL (29 images, both classes present, both already
exposed the CNN's failure):
  - Phase 6 external held-out (17 images) -- data/external_eval/white_background_black_ink/,
    split=="held_out" rows of results/phase6_domain_adaptation/split_manifest.csv.
  - Phase 8 external (12 images) -- data/phase8_external_eval/, inclusion_status=="included"
    rows of its metadata.csv.

SECONDARY/SUPPORTING POOL (6 images, all normal-labeled -- informative for
false-positive behavior, uninformative for recall):
  - Phase 8 follow-up -- data/phase8_followup/.

The Mendeley 37-image controlled split (results/gemini_mendeley_evaluation/)
is cited in the report as BACKGROUND ONLY: it is the same dataset family and
visual style as CNN training data, not a realistic-photo test, and must never
be used to justify this script's primary conclusion.

Reuses, never re-scores: all existing CNN and Gemini-Prompt-A predictions for
the primary pool are read directly from their existing results/ JSON files
(results/phase6_domain_adaptation/external_held_out_results.json,
results/phase7_llm_evaluation/phase7_predictions.json,
results/phase8_gemini_generalization/cnn_predictions.json and
phase8_predictions.json), and the complete Phase 8 Follow-up CNN/Prompt-A/
Prompt-B/Prompt-C results are read as-is from results/phase8_followup/. This
script performs ONLY the missing piece: frozen Prompt B against the 29
primary-pool images, via ml.analysis.phase8_followup_prompts.PromptableGeminiProvider
(imported, not duplicated further) with PROMPT_B_STRUCTURED (imported, never
redefined -- byte-identity to the frozen Follow-up winner).

Does not touch any protected results/*/ or data/*/ directory. Writes only to
results/deployment_domain_evaluation/.

Subcommands:
    python -m ml.analysis.deployment_domain_evaluation gemini-prompt-b --all
    python -m ml.analysis.deployment_domain_evaluation report                # no API calls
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
from scipy import stats
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app.config import get_settings  # noqa: E402
from ml.analysis.phase8_followup_prompts import PROMPT_B_STRUCTURED, PromptableGeminiProvider  # noqa: E402
from ml.vision.base import VisionProviderError, VisionProviderRateLimited, VisionProviderTimeout, VisionProviderUnavailable  # noqa: E402
from ml.vision.schemas import LLMVisionAssessment  # noqa: E402
from ml.vision.service import assess_image  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("deployment_domain_evaluation")

_REPO_ROOT = Path(__file__).resolve().parents[3]
_PHASE6_DIR = _REPO_ROOT / "results" / "phase6_domain_adaptation"
_PHASE7_DIR = _REPO_ROOT / "results" / "phase7_llm_evaluation"
_PHASE8_GEN_DIR = _REPO_ROOT / "results" / "phase8_gemini_generalization"
_PHASE8_FOLLOWUP_DIR = _REPO_ROOT / "results" / "phase8_followup"
_MENDELEY_DIR = _REPO_ROOT / "results" / "gemini_mendeley_evaluation"

_EXTERNAL_ROOT = _REPO_ROOT / "data" / "external_eval" / "white_background_black_ink"
_PHASE8_EXTERNAL_ROOT = _REPO_ROOT / "data" / "phase8_external_eval"

_OUTPUT_DIR = _REPO_ROOT / "results" / "deployment_domain_evaluation"

_MIME_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
_RETRYABLE = (VisionProviderUnavailable, VisionProviderRateLimited, VisionProviderTimeout)
_RETRY_DELAYS_SECONDS = [5, 15]
_POSITIVE_LEVELS = {"high", "moderate"}
_NEGATIVE_LEVELS = {"low"}


# ---------------------------------------------------------------------------
# Dataset loading (read-only)
# ---------------------------------------------------------------------------


def _folder_for_class(class_label: str) -> str:
    return "normal" if class_label == "low_potential_dysgraphia" else "potential_dysgraphia"


def _mime_type_for(path: Path) -> str:
    return _MIME_TYPES[path.suffix.lower()]


def _load_phase6_held_out_rows() -> list[dict]:
    with open(_PHASE6_DIR / "split_manifest.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r["split"] == "held_out"]


def _load_phase8_external_rows() -> list[dict]:
    with open(_PHASE8_EXTERNAL_ROOT / "metadata.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [r for r in rows if r["inclusion_status"] == "included"]


def _primary_pool() -> list[dict]:
    """29 images: dataset tag + filename + folder + provisional_label. Used
    both to drive the new Prompt B calls and to align existing CNN/Prompt A
    predictions onto the same image set."""
    pool = []
    for row in _load_phase6_held_out_rows():
        pool.append({
            "dataset": "phase6_held_out", "filename": row["filename"],
            "folder": _folder_for_class(row["class_label"]), "provisional_label": row["class_label"],
        })
    for row in _load_phase8_external_rows():
        pool.append({
            "dataset": "phase8_external", "filename": row["filename"],
            "folder": row["folder"], "provisional_label": row["provisional_label"],
        })
    return pool


def _image_path_for(item: dict) -> Path:
    if item["dataset"] == "phase6_held_out":
        return _EXTERNAL_ROOT / item["folder"] / item["filename"]
    return _PHASE8_EXTERNAL_ROOT / item["folder"] / item["filename"]


# ---------------------------------------------------------------------------
# Reuse existing CNN + Prompt A predictions (read-only, never re-scored)
# ---------------------------------------------------------------------------


def _load_cnn_phase6_held_out() -> dict[str, dict]:
    data = json.load(open(_PHASE6_DIR / "external_held_out_results.json", encoding="utf-8"))
    return {r["filename"]: r for r in data["A_baseline"]["held_out_per_image"]}


def _load_promptA_phase6_held_out() -> dict[str, dict]:
    data = json.load(open(_PHASE7_DIR / "phase7_predictions.json", encoding="utf-8"))
    return {r["filename"]: r for r in data}


def _load_cnn_phase8_external() -> dict[str, dict]:
    data = json.load(open(_PHASE8_GEN_DIR / "cnn_predictions.json", encoding="utf-8"))
    return {r["filename"]: r for r in data}


def _load_promptA_phase8_external() -> dict[str, dict]:
    data = json.load(open(_PHASE8_GEN_DIR / "phase8_predictions.json", encoding="utf-8"))
    return {r["filename"]: r for r in data}


def _load_followup_ablation() -> list[dict]:
    return json.load(open(_PHASE8_FOLLOWUP_DIR / "phase8_followup_ablation_predictions.json", encoding="utf-8"))


def _load_followup_cnn() -> dict[str, dict]:
    data = json.load(open(_PHASE8_FOLLOWUP_DIR / "cnn_predictions.json", encoding="utf-8"))
    return {r["filename"]: r for r in data}


# ---------------------------------------------------------------------------
# New Prompt B calls (the only new API calls this script makes)
# ---------------------------------------------------------------------------


@dataclass
class PredictionRecord:
    filename: str
    dataset: str
    folder: str
    provisional_label: str
    prompt_variant: str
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


def _build_prompt_b_provider() -> PromptableGeminiProvider:
    from ml.analysis.phase8_followup_prompts import PROMPT_B_STRUCTURED as _live_prompt_b
    assert PROMPT_B_STRUCTURED is _live_prompt_b, "PROMPT_B_STRUCTURED is not the live phase8_followup_prompts object -- import identity broken."

    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set in backend/.env -- cannot run a real evaluation.")
    return PromptableGeminiProvider(
        api_key=settings.gemini_api_key, model_name=settings.vision_model, temperature=settings.vision_temperature,
        prompt_text=PROMPT_B_STRUCTURED, prompt_variant_name="B_structured",
        timeout_seconds=settings.vision_request_timeout_seconds,
    )


def _call_with_retry(provider: PromptableGeminiProvider, image_bytes: bytes, mime_type: str) -> tuple[LLMVisionAssessment | None, float, int, dict | None]:
    """No label parameter exists in this call chain -- structurally identical
    guarantee to every other Phase 7/8 evaluation script."""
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


def _prompt_b_predictions_path() -> Path:
    return _OUTPUT_DIR / "prompt_b_predictions.json"


def _load_existing_prompt_b_predictions() -> dict[str, dict]:
    path = _prompt_b_predictions_path()
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {f"{r['dataset']}::{r['filename']}": r for r in json.load(f)}


def cmd_gemini_prompt_b(args: argparse.Namespace) -> None:
    pool = _primary_pool()
    if args.limit:
        pool = pool[: args.limit]

    existing = _load_existing_prompt_b_predictions()
    pending = [item for item in pool if f"{item['dataset']}::{item['filename']}" not in existing]

    print(f"Primary pool: {len(pool)} images. Already cached: {len(pool) - len(pending)}. New calls needed: {len(pending)}.")
    if not pending:
        print("Nothing new to call -- all primary-pool images already have frozen Prompt B predictions cached.")
        return

    provider = _build_prompt_b_provider()
    for i, item in enumerate(pending, 1):
        path = _image_path_for(item)
        image_bytes = path.read_bytes()
        mime_type = _mime_type_for(path)
        logger.info("[%d/%d] assessing %s/%s with frozen Prompt B ...", i, len(pending), item["dataset"], item["filename"])
        assessment, latency, retries, error = _call_with_retry(provider, image_bytes, mime_type)

        record = PredictionRecord(
            filename=item["filename"], dataset=item["dataset"], folder=item["folder"], provisional_label=item["provisional_label"],
            prompt_variant="B_structured",
            provider=assessment.provider if assessment else None, model_name=assessment.model_name if assessment else None,
            risk_level=assessment.risk_level.value if assessment else None, risk_score=assessment.risk_score if assessment else None,
            confidence=assessment.confidence.value if assessment else None,
            observations=assessment.observations if assessment else [], possible_indicators=assessment.possible_indicators if assessment else [],
            image_quality=assessment.image_quality.model_dump() if assessment else None, limitations=assessment.limitations if assessment else [],
            timestamp_utc=datetime.now(timezone.utc).isoformat(), latency_seconds=latency, retries=retries, error=error,
        )
        existing[f"{item['dataset']}::{item['filename']}"] = asdict(record)

    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(_prompt_b_predictions_path(), "w", encoding="utf-8") as f:
        json.dump(list(existing.values()), f, indent=2)
    logger.info("Wrote %s (%d cached records)", _prompt_b_predictions_path(), len(existing))


# ---------------------------------------------------------------------------
# Normalization: every provider's raw prediction record -> one common shape
# ---------------------------------------------------------------------------


def _label_to_binary(provisional_label: str) -> int:
    return 1 if provisional_label == "potential_dysgraphia" else 0


def _binarize_llm(risk_level: str | None) -> int | None:
    if risk_level in _POSITIVE_LEVELS:
        return 1
    if risk_level in _NEGATIVE_LEVELS:
        return 0
    return None


def _normalize_cnn(filename: str, provisional_label: str, predicted_class: str | None, risk_score: float | None, had_error: bool) -> dict:
    if had_error or predicted_class is None:
        return {"filename": filename, "provisional_label": provisional_label, "predicted_binary": None, "risk_score": risk_score, "is_insufficient_evidence": False, "is_error": True}
    pred = 1 if predicted_class == "potential_dysgraphia" else 0
    return {"filename": filename, "provisional_label": provisional_label, "predicted_binary": pred, "risk_score": risk_score, "is_insufficient_evidence": False, "is_error": False}


def _normalize_gemini(filename: str, provisional_label: str, risk_level: str | None, risk_score: float | None, error: dict | None) -> dict:
    if error is not None:
        return {"filename": filename, "provisional_label": provisional_label, "predicted_binary": None, "risk_score": risk_score, "is_insufficient_evidence": False, "is_error": True}
    if risk_level == "insufficient_evidence":
        return {"filename": filename, "provisional_label": provisional_label, "predicted_binary": None, "risk_score": risk_score, "is_insufficient_evidence": True, "is_error": False}
    return {"filename": filename, "provisional_label": provisional_label, "predicted_binary": _binarize_llm(risk_level), "risk_score": risk_score, "is_insufficient_evidence": False, "is_error": False}


def _records_for_subset(subset: str, provider: str) -> list[dict]:
    """provider in {'cnn','gemini_prompt_a','gemini_prompt_b'}; subset in
    {'phase6_held_out','phase8_external','phase8_followup_supporting'}."""
    if subset == "phase6_held_out":
        rows = _load_phase6_held_out_rows()
        if provider == "cnn":
            preds = _load_cnn_phase6_held_out()
            assert len(preds) == len(rows), f"CNN phase6 held_out predictions ({len(preds)}) do not match manifest ({len(rows)}) -- aborting rather than scoring a mismatched set."
            return [_normalize_cnn(row["filename"], row["class_label"], preds[row["filename"]]["predicted_class"], preds[row["filename"]]["positive_class_probability"], False) for row in rows]
        if provider == "gemini_prompt_a":
            preds = _load_promptA_phase6_held_out()
            assert len(preds) == len(rows), f"Prompt A phase6 held_out predictions ({len(preds)}) do not match manifest ({len(rows)}) -- aborting rather than scoring a mismatched set."
            return [_normalize_gemini(row["filename"], row["class_label"], preds[row["filename"]]["risk_level"], preds[row["filename"]]["risk_score"], preds[row["filename"]]["error"]) for row in rows]
        if provider == "gemini_prompt_b":
            preds = _load_existing_prompt_b_predictions()
            out = []
            for row in rows:
                key = f"phase6_held_out::{row['filename']}"
                if key not in preds:
                    raise SystemExit(f"Missing Prompt B prediction for {key} -- run 'gemini-prompt-b --all' first.")
                r = preds[key]
                out.append(_normalize_gemini(row["filename"], row["class_label"], r["risk_level"], r["risk_score"], r["error"]))
            return out

    if subset == "phase8_external":
        rows = _load_phase8_external_rows()
        if provider == "cnn":
            preds = _load_cnn_phase8_external()
            assert len(preds) == len(rows), f"CNN phase8 external predictions ({len(preds)}) do not match metadata ({len(rows)}) -- aborting rather than scoring a mismatched set."
            return [_normalize_cnn(row["filename"], row["provisional_label"], preds[row["filename"]]["cnn_predicted_class"], preds[row["filename"]]["cnn_positive_class_probability"], preds[row["filename"]]["cnn_error"] is not None) for row in rows]
        if provider == "gemini_prompt_a":
            preds = _load_promptA_phase8_external()
            assert len(preds) == len(rows), f"Prompt A phase8 external predictions ({len(preds)}) do not match metadata ({len(rows)}) -- aborting rather than scoring a mismatched set."
            return [_normalize_gemini(row["filename"], row["provisional_label"], preds[row["filename"]]["risk_level"], preds[row["filename"]]["risk_score"], preds[row["filename"]]["error"]) for row in rows]
        if provider == "gemini_prompt_b":
            preds = _load_existing_prompt_b_predictions()
            out = []
            for row in rows:
                key = f"phase8_external::{row['filename']}"
                if key not in preds:
                    raise SystemExit(f"Missing Prompt B prediction for {key} -- run 'gemini-prompt-b --all' first.")
                r = preds[key]
                out.append(_normalize_gemini(row["filename"], row["provisional_label"], r["risk_level"], r["risk_score"], r["error"]))
            return out

    if subset == "phase8_followup_supporting":
        ablation = _load_followup_ablation()
        cnn_preds = _load_followup_cnn()
        if provider == "cnn":
            return [_normalize_cnn(fn, r["provisional_label"], r["cnn_predicted_class"], r["cnn_positive_class_probability"], r["cnn_error"] is not None) for fn, r in cnn_preds.items()]
        variant = {"gemini_prompt_a": "A_baseline", "gemini_prompt_b": "B_structured"}[provider]
        rows = [r for r in ablation if r["prompt_variant"] == variant]
        return [_normalize_gemini(r["filename"], r["provisional_label"], r["risk_level"], r["risk_score"], r["error"]) for r in rows]

    raise ValueError(f"Unknown subset '{subset}'.")


# ---------------------------------------------------------------------------
# Metrics: constant-positive failure analysis (PRIMARY) + secondary context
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


def _failure_analysis(records: list[dict]) -> dict:
    """PRIMARY metric set: does this provider actually predict both classes,
    or does it collapse toward constant-positive like the CNN has already
    been shown to do? Raw counts, not just rates, per your instruction."""
    n = len(records)
    errored = [r for r in records if r["is_error"]]
    insufficient = [r for r in records if r["is_insufficient_evidence"]]
    classified = [r for r in records if not r["is_error"] and not r["is_insufficient_evidence"]]

    n_pred_negative = sum(1 for r in classified if r["predicted_binary"] == 0)
    n_pred_positive = sum(1 for r in classified if r["predicted_binary"] == 1)

    negatives = [r for r in classified if _label_to_binary(r["provisional_label"]) == 0]
    positives = [r for r in classified if _label_to_binary(r["provisional_label"]) == 1]
    n_false_positives = sum(1 for r in negatives if r["predicted_binary"] == 1)
    n_true_positives = sum(1 for r in positives if r["predicted_binary"] == 1)
    n_false_negatives = len(positives) - n_true_positives

    confusion = None
    if negatives and positives:
        tn = len(negatives) - n_false_positives
        confusion = [[tn, n_false_positives], [n_false_negatives, n_true_positives]]

    return {
        "n_total": n, "n_classified": len(classified), "n_insufficient_evidence": len(insufficient), "n_provider_errors": len(errored),
        "insufficient_evidence_rate": len(insufficient) / n if n else None,
        "predicted_class_distribution": {
            "predicted_low_potential_dysgraphia": n_pred_negative, "predicted_potential_dysgraphia": n_pred_positive,
            "insufficient_evidence": len(insufficient), "provider_error": len(errored),
        },
        "both_classes_actually_predicted": n_pred_negative > 0 and n_pred_positive > 0,
        "normal_image_false_positive": {
            "n_normal_examples": len(negatives), "n_false_positives": n_false_positives,
            "false_positive_rate": n_false_positives / len(negatives) if negatives else None,
        },
        "positive_class_recall": {
            "n_positive_examples": len(positives), "n_true_positives_recalled": n_true_positives,
            "n_false_negatives": n_false_negatives,
            "recall": n_true_positives / len(positives) if positives else None,
            "false_negative_rate": n_false_negatives / len(positives) if positives else None,
            "note": None if positives else "No positive-class (potential_dysgraphia) examples in this subset -- recall/FNR are undefined (0/0), not computed.",
        },
        "confusion_matrix": confusion,
        "confusion_matrix_labels": ["low_potential_dysgraphia(0)", "potential_dysgraphia(1)"] if confusion else None,
    }


def _secondary_metrics(records: list[dict]) -> dict:
    """SECONDARY/supporting context only -- pooled accuracy-style numbers.
    Never used alone to declare success; see the failure analysis above."""
    classified = [r for r in records if not r["is_error"] and not r["is_insufficient_evidence"]]
    y_true = [_label_to_binary(r["provisional_label"]) for r in classified]
    y_pred = [r["predicted_binary"] for r in classified]

    if not classified or len(set(y_true)) < 2:
        return {"note": "Not enough class diversity / classified examples in this subset to compute pooled accuracy-style metrics (small-n caveat)."}

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
    tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
    return {
        "accuracy": accuracy_score(y_true, y_pred), "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0), "f1": f1_score(y_true, y_pred, zero_division=0),
        "specificity": tn / (tn + fp) if (tn + fp) else None,
        "recall_with_ci": _proportion_with_ci(tp, tp + fn),
        "false_positive_rate_with_ci": _proportion_with_ci(fp, fp + tn),
    }


_PROVIDERS = ["cnn", "gemini_prompt_a", "gemini_prompt_b"]
_PRIMARY_SUBSETS = ["phase6_held_out", "phase8_external"]


def _build_report_metrics() -> dict:
    metrics: dict = {"by_provider": {}}
    for provider in _PROVIDERS:
        per_subset = {}
        combined_records: list[dict] = []
        for subset in _PRIMARY_SUBSETS:
            records = _records_for_subset(subset, provider)
            combined_records.extend(records)
            per_subset[subset] = {"failure_analysis": _failure_analysis(records), "secondary_metrics": _secondary_metrics(records)}
        per_subset["primary_pool_combined"] = {"failure_analysis": _failure_analysis(combined_records), "secondary_metrics": _secondary_metrics(combined_records)}

        followup_records = _records_for_subset("phase8_followup_supporting", provider)
        per_subset["phase8_followup_supporting_allnormal"] = {
            "failure_analysis": _failure_analysis(followup_records), "secondary_metrics": _secondary_metrics(followup_records),
            "note": "100% normal-labeled dataset (zero potential_dysgraphia examples by design) -- informative for false-positive behavior only, never for recall.",
        }
        metrics["by_provider"][provider] = per_subset

    mendeley_path = _MENDELEY_DIR / "evaluation_summary.json"
    metrics["mendeley_background_only"] = {
        "note": "BACKGROUND ONLY. Same dataset family/visual style as CNN training data, not a realistic-photo test. Never used to justify this script's primary conclusion.",
        "source_file": str(mendeley_path.relative_to(_REPO_ROOT)),
        "raw_summary": json.load(open(mendeley_path, encoding="utf-8")) if mendeley_path.exists() else None,
    }
    return metrics


def _plot_confusion_matrices(metrics: dict) -> None:
    for provider in _PROVIDERS:
        cm = metrics["by_provider"][provider]["primary_pool_combined"]["failure_analysis"]["confusion_matrix"]
        if cm is None:
            continue
        fig, ax = plt.subplots(figsize=(5, 4.5))
        ax.imshow(cm, cmap="Blues")
        labels = ["low_potential_dysgraphia", "potential_dysgraphia"]
        ax.set_xticks([0, 1]); ax.set_xticklabels(labels, rotation=20)
        ax.set_yticks([0, 1]); ax.set_yticklabels(labels)
        ax.set_xlabel("prediction"); ax.set_ylabel("provisional label")
        ax.set_title(f"Primary pool (29 images): {provider}", fontsize=10)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(cm[i][j]), ha="center", va="center")
        fig.tight_layout(); fig.savefig(_OUTPUT_DIR / f"confusion_matrix_{provider}.png", dpi=150); plt.close(fig)


def _plot_class_distribution(metrics: dict) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    width = 0.35
    x = np.arange(len(_PROVIDERS))
    neg = [metrics["by_provider"][p]["primary_pool_combined"]["failure_analysis"]["predicted_class_distribution"]["predicted_low_potential_dysgraphia"] for p in _PROVIDERS]
    pos = [metrics["by_provider"][p]["primary_pool_combined"]["failure_analysis"]["predicted_class_distribution"]["predicted_potential_dysgraphia"] for p in _PROVIDERS]
    ax.bar(x - width / 2, neg, width, label="predicted low_potential_dysgraphia", color="tab:blue")
    ax.bar(x + width / 2, pos, width, label="predicted potential_dysgraphia", color="tab:red")
    ax.set_xticks(x); ax.set_xticklabels(_PROVIDERS)
    ax.set_ylabel("count (of 29 primary-pool images)")
    ax.set_title("Does each provider actually predict both classes?")
    ax.legend()
    fig.tight_layout(); fig.savefig(_OUTPUT_DIR / "predicted_class_distribution.png", dpi=150); plt.close(fig)


def cmd_report(args: argparse.Namespace) -> None:
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    metrics = _build_report_metrics()

    _plot_confusion_matrices(metrics)
    _plot_class_distribution(metrics)

    csv_rows = []
    for provider in _PROVIDERS:
        for subset_name, subset_data in metrics["by_provider"][provider].items():
            fa = subset_data["failure_analysis"]
            csv_rows.append({
                "provider": provider, "subset": subset_name, "n_total": fa["n_total"], "n_classified": fa["n_classified"],
                "n_insufficient_evidence": fa["n_insufficient_evidence"], "n_provider_errors": fa["n_provider_errors"],
                "both_classes_actually_predicted": fa["both_classes_actually_predicted"],
                "n_normal_examples": fa["normal_image_false_positive"]["n_normal_examples"],
                "n_false_positives": fa["normal_image_false_positive"]["n_false_positives"],
                "false_positive_rate": fa["normal_image_false_positive"]["false_positive_rate"],
                "n_positive_examples": fa["positive_class_recall"]["n_positive_examples"],
                "n_true_positives_recalled": fa["positive_class_recall"]["n_true_positives_recalled"],
                "n_false_negatives": fa["positive_class_recall"]["n_false_negatives"],
                "recall": fa["positive_class_recall"]["recall"],
            })
    with open(_OUTPUT_DIR / "constant_positive_failure_analysis.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    summary = {
        "run_metadata_utc": datetime.now(timezone.utc).isoformat(),
        "primary_pool_n": len(_primary_pool()),
        "primary_pool_subsets": _PRIMARY_SUBSETS,
        "secondary_pool": "phase8_followup_supporting_allnormal (6 images, 0 positives -- FPR-only evidence)",
        "background_only_pool": "mendeley (37 images, controlled/same-dataset-family -- never used for the primary conclusion)",
        "metrics": metrics,
    }
    with open(_OUTPUT_DIR / "deployment_domain_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    logger.info("Wrote %s", _OUTPUT_DIR / "deployment_domain_summary.json")
    print(json.dumps({p: metrics["by_provider"][p]["primary_pool_combined"]["failure_analysis"] for p in _PROVIDERS}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="phase", required=True)

    p_gemini = subparsers.add_parser("gemini-prompt-b")
    p_gemini.add_argument("--limit", type=int, default=None)
    p_gemini.add_argument("--all", action="store_true")
    p_gemini.set_defaults(func=cmd_gemini_prompt_b)

    p_report = subparsers.add_parser("report")
    p_report.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
