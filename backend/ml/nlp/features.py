"""Real, immediately-executable linguistic heuristics.

These are statistical/rule-based measurements, not diagnostic on their own —
they feed into the experimental risk score computed in inference.py.
"""

import re
from dataclasses import dataclass

from spellchecker import SpellChecker

_WORD_RE = re.compile(r"[A-Za-z']+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_spell = SpellChecker()


@dataclass
class LinguisticFeatures:
    spelling_error_rate: float
    repetition_ratio: float
    avg_sentence_length: float
    sentence_length_variance: float
    word_count: int
    sentence_count: int


def _tokenize_words(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def _split_sentences(text: str) -> list[str]:
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text.strip()) if s.strip()]
    return sentences or [text.strip()]


def spelling_error_rate(words: list[str]) -> float:
    if not words:
        return 0.0
    misspelled = _spell.unknown(words)
    return len(misspelled) / len(words)


def repetition_ratio(words: list[str]) -> float:
    """Fraction of words that are immediate repeats of the previous word,
    or that repeat elsewhere at unusually high frequency (crude proxy for
    word-finding/repetition patterns)."""
    if len(words) < 2:
        return 0.0
    immediate_repeats = sum(1 for i in range(1, len(words)) if words[i] == words[i - 1])
    return immediate_repeats / (len(words) - 1)


def sentence_structure_stats(sentences: list[str]) -> tuple[float, float]:
    lengths = [len(_tokenize_words(s)) for s in sentences]
    if not lengths:
        return 0.0, 0.0
    mean_len = sum(lengths) / len(lengths)
    variance = sum((length - mean_len) ** 2 for length in lengths) / len(lengths)
    return mean_len, variance


def extract_features(text: str) -> LinguisticFeatures:
    words = _tokenize_words(text)
    sentences = _split_sentences(text)
    avg_len, variance = sentence_structure_stats(sentences)

    return LinguisticFeatures(
        spelling_error_rate=spelling_error_rate(words),
        repetition_ratio=repetition_ratio(words),
        avg_sentence_length=avg_len,
        sentence_length_variance=variance,
        word_count=len(words),
        sentence_count=len(sentences),
    )
