import pytest

from ml.fusion.decision import combine_risk, cnn_probabilities_to_score, score_to_risk_level


def test_cnn_probabilities_to_score_weights_positive_class_most():
    # Default class order comes from configs/dataset_config.yaml:
    # ["low_potential_dysgraphia", "potential_dysgraphia"] -- the score is P(potential_dysgraphia).
    score = cnn_probabilities_to_score({"low_potential_dysgraphia": 0.0, "potential_dysgraphia": 1.0})
    assert score == 1.0

    score = cnn_probabilities_to_score({"low_potential_dysgraphia": 1.0, "potential_dysgraphia": 0.0})
    assert score == 0.0


def test_cnn_probabilities_to_score_accepts_explicit_class_order():
    score = cnn_probabilities_to_score({"a": 0.0, "b": 0.5, "c": 1.0}, class_order=["a", "b", "c"])
    assert score == pytest.approx(0.5 * 0.5 + 1.0 * 1.0)


@pytest.mark.parametrize(
    "score,expected",
    [(0.1, "low"), (0.5, "moderate"), (0.9, "high")],
)
def test_score_to_risk_level_thresholds(score, expected):
    assert score_to_risk_level(score) == expected


def test_combine_risk_returns_valid_risk_level_and_explanation():
    result = combine_risk(cnn_score=0.8, nlp_score=0.2)
    assert result.risk_level in {"low", "moderate", "high"}
    assert 0.0 <= result.confidence <= 1.0
    assert "experimental" in result.explanation.lower() or "naive" in result.explanation.lower()


def test_combine_risk_works_with_only_one_modality():
    cnn_only = combine_risk(cnn_score=0.9, nlp_score=None)
    assert cnn_only.risk_level == "high"

    nlp_only = combine_risk(cnn_score=None, nlp_score=0.1)
    assert nlp_only.risk_level == "low"


def test_combine_risk_requires_at_least_one_score():
    with pytest.raises(ValueError):
        combine_risk(cnn_score=None, nlp_score=None)
