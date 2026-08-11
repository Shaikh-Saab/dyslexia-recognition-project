"""Combines per-modality outputs into a single risk assessment.

This is a deliberately simple, naive weighted-average heuristic — NOT a
learned fusion layer. It is clearly distinct from the CNN/NLP modules
themselves, which perform real (if untrained/unfine-tuned) inference; this
step just averages two already-computed scores and applies fixed thresholds.
"""

from dataclasses import dataclass

from ml.config_loader import load_dataset_config, load_model_config


@dataclass
class FusedResult:
    risk_level: str  # "low" | "moderate" | "high"
    confidence: float
    explanation: str


def cnn_probabilities_to_score(class_probabilities: dict[str, float], class_order: list[str] | None = None) -> float:
    """Reduces an ordered class-probability distribution to a single 0-1 score.

    Weight is assigned by position in `class_order` (defaults to
    configs/dataset_config.yaml's handwriting.class_names): the first class
    contributes 0.0, the last contributes 1.0, evenly spaced in between. For
    the project's binary dysgraphia classes this reduces to
    P(potential_dysgraphia) -- this is an experimental fusion score only, not
    a claim about the CNN's own (honest, per-class) output.
    """
    class_order = class_order or load_dataset_config()["handwriting"]["class_names"]
    n = len(class_order)
    weights = {cls: (idx / (n - 1) if n > 1 else 1.0) for idx, cls in enumerate(class_order)}
    return sum(weights.get(cls, 0.0) * prob for cls, prob in class_probabilities.items())


def score_to_risk_level(score: float, thresholds: dict[str, float] | None = None) -> str:
    thresholds = thresholds or load_model_config()["fusion"]["thresholds"]
    if score < thresholds["low_to_moderate"]:
        return "low"
    if score < thresholds["moderate_to_high"]:
        return "moderate"
    return "high"


def combine_risk(
    cnn_score: float | None,
    nlp_score: float | None,
    top_indicators: list[str] | None = None,
) -> FusedResult:
    """Weighted-average fusion of the two modalities' risk scores.

    Either score may be None if that modality wasn't submitted; in that case
    the available score is used alone (equivalent to giving it full weight).
    """
    fusion_cfg = load_model_config()["fusion"]
    cnn_weight = fusion_cfg["cnn_weight"]
    nlp_weight = fusion_cfg["nlp_weight"]

    if cnn_score is None and nlp_score is None:
        raise ValueError("At least one of cnn_score or nlp_score must be provided")

    if cnn_score is None:
        fused_score = nlp_score
    elif nlp_score is None:
        fused_score = cnn_score
    else:
        total_weight = cnn_weight + nlp_weight
        fused_score = (cnn_score * cnn_weight + nlp_score * nlp_weight) / total_weight

    risk_level = score_to_risk_level(fused_score, fusion_cfg["thresholds"])

    explanation_parts = []
    if cnn_score is not None:
        explanation_parts.append(f"Handwriting analysis (experimental) contributed a risk score of {cnn_score:.2f}.")
    if nlp_score is not None:
        explanation_parts.append(f"Text analysis (experimental) contributed a risk score of {nlp_score:.2f}.")
    if top_indicators:
        explanation_parts.append("Top contributing indicators: " + ", ".join(top_indicators) + ".")
    explanation_parts.append(
        "This fused result is a naive, untrained heuristic combination and should not be treated as diagnostic."
    )

    return FusedResult(
        risk_level=risk_level,
        confidence=fused_score,
        explanation=" ".join(explanation_parts),
    )
