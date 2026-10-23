"""
Prompt feature extraction for the ConfigRouter.

All features are computed from the instruction text (BenchmarkTask.input) only.
No expected_output or constraint metadata is used to avoid leakage.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from evoagent.benchmarks.task import BenchmarkTask


# IFEval constraint families (for reference; features extract these from text)
IFEVAL_CONSTRAINT_FAMILIES = (
    "detectable_format",
    "keywords",
    "length_constraints",
    "change_case",
    "startend",
    "punctuation",
    "combination",
    "detectable_content",
    "language",
)

# Keywords that signal specific constraint types
CONSTRAINT_KEYWORDS = {
    "detectable_format": [
        "highlight",
        "markdown",
        "bold",
        "italic",
        "section",
        "title",
        "format",
    ],
    "keywords": [
        "keyword",
        "include",
        "contain",
        "mention",
        "must include",
        "required",
    ],
    "length_constraints": [
        "word",
        "character",
        "length",
        "at least",
        "at most",
        "maximum",
        "minimum",
        "exactly",
        "no more than",
        "no fewer than",
    ],
    "change_case": [
        "uppercase",
        "lowercase",
        "capitalize",
        "title case",
        "case",
    ],
    "startend": [
        "start with",
        "end with",
        "begin with",
        "finish with",
        "first word",
        "last word",
    ],
    "punctuation": [
        "comma",
        "period",
        "semicolon",
        "colon",
        "exclamation",
        "question mark",
        "punctuation",
        "no punctuation",
    ],
    "combination": [
        "and",
        "or",
        "both",
        "either",
        "neither",
        "combination",
    ],
    "detectable_content": [
        "word from",
        "sentence from",
        "paragraph from",
        "copy",
        "repeat",
    ],
    "language": [
        "english",
        "spanish",
        "french",
        "german",
        "language",
        "translate",
    ],
}


@dataclass(frozen=True)
class PromptFeatures:
    """Deterministic features extracted from a prompt."""

    # Size
    word_count: int
    char_count: int
    sentence_count: int

    # Numeric
    numeric_token_count: int
    distinct_operand_count: int

    # Operators / symbols
    plus_count: int
    minus_count: int
    multiply_count: int
    divide_count: int
    percent_count: int
    dollar_count: int
    fraction_count: int

    # Language cues
    remaining_count: int
    each_count: int
    total_count: int
    per_count: int
    more_count: int
    less_count: int
    twice_count: int
    half_count: int
    how_many_count: int
    how_much_count: int

    # IFEval constraint family indicators (0/1)
    has_keywords: int
    has_format: int
    has_length: int
    has_case: int
    has_startend: int
    has_punctuation: int
    has_combination: int
    has_detectable_content: int
    has_language: int

    # Constraint family counts (for more granular routing)
    constraint_family_detectable_format: int
    constraint_family_keywords: int
    constraint_family_length_constraints: int
    constraint_family_change_case: int
    constraint_family_startend: int
    constraint_family_punctuation: int
    constraint_family_combination: int
    constraint_family_detectable_content: int
    constraint_family_language: int

    total_constraints: int


def _count_pattern(text: str, pattern: str) -> int:
    """Count non-overlapping occurrences of pattern (case-insensitive)."""
    return len(re.findall(pattern, text, re.IGNORECASE))


def _count_keywords(text: str, keywords: list[str]) -> int:
    """Count occurrences of any keyword in the list."""
    count = 0
    text_lower = text.lower()
    for kw in keywords:
        count += text_lower.count(kw.lower())
    return count


def _detect_constraint_families(text: str) -> dict[str, int]:
    """Detect IFEval constraint families from text."""
    counts = {}
    for family, keywords in CONSTRAINT_KEYWORDS.items():
        counts[f"constraint_family_{family}"] = _count_keywords(text, keywords)
    return counts


def _extract_features(text: str) -> dict:
    """Extract all features from prompt text."""
    words = text.split()
    sentences = re.split(r"[.!?]+", text)
    sentences = [s.strip() for s in sentences if s.strip()]

    # Numeric tokens and operands
    numeric_tokens = re.findall(r"\b\d+(?:[.,]\d+)?\b", text)
    numeric_count = len(numeric_tokens)
    distinct_operands = len(set(numeric_tokens))

    # Operators and symbols
    features = {
        "word_count": len(words),
        "char_count": len(text),
        "sentence_count": len(sentences),
        "numeric_token_count": numeric_count,
        "distinct_operand_count": distinct_operands,
        "plus_count": _count_pattern(text, r"\+"),
        "minus_count": _count_pattern(text, r"-"),
        "multiply_count": _count_pattern(text, r"\*"),
        "divide_count": _count_pattern(text, r"/"),
        "percent_count": _count_pattern(text, r"%"),
        "dollar_count": _count_pattern(text, r"\$"),
        "fraction_count": _count_pattern(text, r"\d+/\d+"),
        "remaining_count": _count_keywords(text, ["remaining", "remains", "left"]),
        "each_count": _count_keywords(text, ["each", "per"]),
        "total_count": _count_keywords(text, ["total", "sum", "altogether"]),
        "per_count": _count_keywords(text, ["per", "each"]),
        "more_count": _count_keywords(text, ["more", "greater", "exceeds"]),
        "less_count": _count_keywords(text, ["less", "fewer", "less than"]),
        "twice_count": _count_keywords(text, ["twice", "double", "two times"]),
        "half_count": _count_keywords(text, ["half", "halve"]),
        "how_many_count": _count_keywords(text, ["how many", "how much"]),
        "how_much_count": _count_keywords(text, ["how much"]),
    }

    # IFEval constraint families
    families = _detect_constraint_families(text)
    features.update(families)

    # Binary flags for major constraint types
    features["has_keywords"] = 1 if features.get("constraint_family_keywords", 0) > 0 else 0
    features["has_format"] = 1 if features.get("constraint_family_detectable_format", 0) > 0 else 0
    features["has_length"] = 1 if features.get("constraint_family_length_constraints", 0) > 0 else 0
    features["has_case"] = 1 if features.get("constraint_family_change_case", 0) > 0 else 0
    features["has_startend"] = 1 if features.get("constraint_family_startend", 0) > 0 else 0
    features["has_punctuation"] = 1 if features.get("constraint_family_punctuation", 0) > 0 else 0
    features["has_combination"] = 1 if features.get("constraint_family_combination", 0) > 0 else 0
    features["has_detectable_content"] = 1 if features.get("constraint_family_detectable_content", 0) > 0 else 0
    features["has_language"] = 1 if features.get("constraint_family_language", 0) > 0 else 0

    # Total constraints
    features["total_constraints"] = sum(
        features.get(f"constraint_family_{fam}", 0)
        for fam in [
            "detectable_format", "keywords", "length_constraints", "change_case",
            "startend", "punctuation", "combination", "detectable_content", "language"
        ]
    )

    return features


def extract_features(task: BenchmarkTask) -> PromptFeatures:
    """
    Extract deterministic features from a benchmark task's input.

    Uses only the task input (the instruction text) — no expected_output
    or constraint metadata to avoid leakage.
    """
    text = task.input or ""
    feats = _extract_features(text)
    return PromptFeatures(**feats)


def feature_names() -> list[str]:
    """Return the list of feature names in order for classifier compatibility."""
    return [
        "word_count", "char_count", "sentence_count",
        "numeric_token_count", "distinct_operand_count",
        "plus_count", "minus_count", "multiply_count", "divide_count",
        "percent_count", "dollar_count", "fraction_count",
        "remaining_count", "each_count", "total_count", "per_count",
        "more_count", "less_count", "twice_count", "half_count",
        "how_many_count", "how_much_count",
        "has_keywords", "has_format", "has_length", "has_case",
        "has_startend", "has_punctuation", "has_combination",
        "has_detectable_content", "has_language",
        "constraint_family_detectable_format",
        "constraint_family_keywords",
        "constraint_family_length_constraints",
        "constraint_family_change_case",
        "constraint_family_startend",
        "constraint_family_punctuation",
        "constraint_family_combination",
        "constraint_family_detectable_content",
        "constraint_family_language",
        "total_constraints",
    ]


def feature_vector(features: PromptFeatures) -> list[float]:
    """Convert PromptFeatures to a list of floats in the canonical order."""
    return [float(getattr(features, name)) for name in feature_names()]


# For backward compatibility
extract_prompt_features = extract_features