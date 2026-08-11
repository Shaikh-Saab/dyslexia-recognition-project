from dataclasses import dataclass

import torch

from ml.nlp.features import LinguisticFeatures, extract_features
from ml.nlp.model import get_nlp_model_and_tokenizer

# Heuristic weights for combining linguistic features into a 0-1 risk score.
# These are hand-picked, tunable placeholders — NOT learned from data — and
# are explicitly labeled as experimental in the API response. Exposed as a
# public name because app/services/text_service.py reuses these weights to
# build the indicator "contribution" field shown to the frontend.
FEATURE_WEIGHTS = {
    "spelling_error_rate": 0.5,
    "repetition_ratio": 0.3,
    "sentence_length_variance": 0.2,
}
_SENTENCE_VARIANCE_NORMALIZER = 20.0  # divides raw variance before weighting, keeps score in [0,1]-ish range


@dataclass
class NLPOutput:
    risk_score: float  # 0-1, experimental heuristic
    features: LinguisticFeatures
    embedding_dim: int


def _embed(text: str) -> torch.Tensor:
    model, tokenizer = get_nlp_model_and_tokenizer()
    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=256)
    with torch.no_grad():
        outputs = model(**inputs)
    # Mean-pool token embeddings into a single sentence-level vector.
    return outputs.last_hidden_state.mean(dim=1).squeeze(0)


def analyze_text(text: str) -> NLPOutput:
    embedding = _embed(text)
    features = extract_features(text)

    normalized_variance = min(features.sentence_length_variance / _SENTENCE_VARIANCE_NORMALIZER, 1.0)
    risk_score = (
        FEATURE_WEIGHTS["spelling_error_rate"] * min(features.spelling_error_rate, 1.0)
        + FEATURE_WEIGHTS["repetition_ratio"] * min(features.repetition_ratio, 1.0)
        + FEATURE_WEIGHTS["sentence_length_variance"] * normalized_variance
    )

    return NLPOutput(
        risk_score=min(max(risk_score, 0.0), 1.0),
        features=features,
        embedding_dim=embedding.shape[0],
    )
