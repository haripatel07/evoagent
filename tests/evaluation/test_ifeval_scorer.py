"""Tests for the vendored official IFEval constraint scorer.

Two layers:

1. Golden fixtures — hand-verified expected outcomes for representative
   constraint types, pinning behavior against future regressions.
2. Cross-check — when the pristine upstream checkout exists under
   ``data/raw/ifeval_checker/``, every vendored checker result must agree
   exactly with upstream on a fixed response panel. This directly
   validates that the vendoring patches (stdlib logging, plain-dict
   LANGUAGE_CODES, import-path rewrite) are behavior preserving.

Offline only: no provider call, no network. Requires the optional
``langdetect`` and ``nltk`` (with punkt data); the module skips when they
are unavailable so a bare clone still runs the rest of the suite.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("langdetect")
nltk = pytest.importorskip("nltk")
try:
    nltk.data.find("tokenizers/punkt")
except LookupError:
    pytest.skip("nltk punkt data not downloaded", allow_module_level=True)

from evoagent.evaluation.ifeval import (  # noqa: E402
    INSTRUCTION_DICT,
    check_constraints,
    score_response,
)

RAW_CHECKER = Path("data/raw/ifeval_checker")
RAW_IFEVAL = Path("data/raw/ifeval.jsonl")


def _c(instruction_id: str, **kwargs) -> dict:
    return {"id": instruction_id, "kwargs": kwargs}


# ---------------------------------------------------------------------------
# Layer 1: golden fixtures
# ---------------------------------------------------------------------------


def test_no_comma_constraint_golden():
    constraints = [_c("punctuation:no_comma")]
    ok = "This sentence has no comma at all."
    bad = "This sentence has a comma, right here."
    assert check_constraints("p", constraints, ok) == [True]
    assert check_constraints("p", constraints, bad) == [False]


def test_number_words_at_least_golden():
    constraints = [
        _c(
            "length_constraints:number_words",
            relation="at least",
            num_words=5,
        )
    ]
    assert check_constraints("p", constraints, "one two three four five") == [
        True
    ]
    assert check_constraints("p", constraints, "one two") == [False]


def test_number_words_less_than_golden():
    constraints = [
        _c(
            "length_constraints:number_words",
            relation="less than",
            num_words=3,
        )
    ]
    assert check_constraints("p", constraints, "one two") == [True]
    assert check_constraints("p", constraints, "one two three") == [False]


def test_keyword_existence_golden():
    constraints = [_c("keywords:existence", keywords=["cat", "dog"])]
    assert check_constraints("p", constraints, "A cat and a dog.") == [True]
    assert check_constraints("p", constraints, "Only a cat.") == [False]


def test_keyword_frequency_golden():
    constraints = [
        _c(
            "keywords:frequency",
            relation="at least",
            keyword="knock",
            frequency=2,
        )
    ]
    assert check_constraints("p", constraints, "knock knock") == [True]
    assert check_constraints("p", constraints, "knock once") == [False]


def test_forbidden_words_golden():
    constraints = [_c("keywords:forbidden_words", forbidden_words=["apple"])]
    assert check_constraints("p", constraints, "I like oranges.") == [True]
    assert check_constraints("p", constraints, "I like apple pie.") == [
        False
    ]


def test_highlighted_sections_golden():
    constraints = [
        _c("detectable_format:number_highlighted_sections", num_highlights=2)
    ]
    ok = "text\n\n*first*\n\n*second*"
    bad = "text\n\n*only one*"
    assert check_constraints("p", constraints, ok) == [True]
    assert check_constraints("p", constraints, bad) == [False]


def test_bullet_lists_golden():
    # Official semantics: counts bullet lines (``* x`` or ``- x``) and
    # requires an EXACT match to num_bullets, not "at least".
    constraints = [_c("detectable_format:number_bullet_lists", num_bullets=2)]
    ok = "intro\n\n* a\n* b"
    too_many = "intro\n\n* a\n* b\n* c\n* d"
    too_few = "intro\n\n* only one"
    assert check_constraints("p", constraints, ok) == [True]
    assert check_constraints("p", constraints, too_many) == [False]
    assert check_constraints("p", constraints, too_few) == [False]


def test_end_checker_golden():
    constraints = [
        _c("startend:end_checker", end_phrase="The End.")
    ]
    assert check_constraints("p", constraints, "story. The End.") == [True]
    assert check_constraints("p", constraints, "The End. Extra.") == [False]


def test_quotation_wrap_golden():
    constraints = [_c("startend:quotation")]
    assert check_constraints("p", constraints, '"quoted text"') == [True]
    assert check_constraints("p", constraints, "unquoted text") == [False]


def test_english_lowercase_golden():
    constraints = [_c("change_case:english_lowercase")]
    assert check_constraints("p", constraints, "all lowercase here.") == [
        True
    ]
    assert check_constraints("p", constraints, "Has An Upper.") == [False]


def test_title_double_angle_brackets_golden():
    constraints = [_c("detectable_format:title")]
    ok = "<<My Title>>\nbody"
    bad = "No title here."
    assert check_constraints("p", constraints, ok) == [True]
    assert check_constraints("p", constraints, bad) == [False]


def test_letter_frequency_golden():
    constraints = [
        _c(
            "keywords:letter_frequency",
            letter="o",
            let_relation="at least",
            let_frequency=3,
        )
    ]
    assert check_constraints("p", constraints, "ooh look moon") == [True]
    assert check_constraints("p", constraints, "no") == [False]


def test_json_format_golden():
    constraints = [_c("detectable_format:json_format")]
    assert check_constraints("p", constraints, '{"a": 1}') == [True]
    assert check_constraints("p", constraints, "not json") == [False]


def test_number_placeholders_golden():
    constraints = [
        _c("detectable_content:number_placeholders", num_placeholders=2)
    ]
    assert check_constraints("p", constraints, "see [loc] and [name]") == [
        True
    ]
    assert check_constraints("p", constraints, "see [loc]") == [False]


def test_postscript_golden():
    constraints = [_c("detectable_content:postscript", postscript_marker="P.P.S")]
    ok = "body\n\nP.S. ignored\nP.P.S. real"
    bad = "body\n\nP.S. only"
    assert check_constraints("p", constraints, ok) == [True]
    assert check_constraints("p", constraints, bad) == [False]


def test_number_paragraphs_golden():
    # Official semantics: paragraphs are separated by the markdown
    # divider ``***``, not blank lines.
    constraints = [
        _c("length_constraints:number_paragraphs", num_paragraphs=2)
    ]
    ok = "para one\n***\npara two"
    bad = "only one para"
    assert check_constraints("p", constraints, ok) == [True]
    assert check_constraints("p", constraints, bad) == [False]


def test_number_sentences_at_least_golden():
    constraints = [
        _c(
            "length_constraints:number_sentences",
            relation="at least",
            num_sentences=2,
        )
    ]
    assert check_constraints("p", constraints, "One. Two.") == [True]
    assert check_constraints("p", constraints, "Just one.") == [False]


def test_letter_frequency_non_alphabetic_letter_is_deterministic():
    # Known deviation (see KNOWN_DEVIATIONS): upstream would substitute a
    # random letter for "#"; we count the literal character instead.
    constraints = [
        _c(
            "keywords:letter_frequency",
            letter="#",
            let_relation="at least",
            let_frequency=2,
        )
    ]
    assert check_constraints("p", constraints, "issue ## tagged") == [True]
    assert check_constraints("p", constraints, "issue # only") == [False]
    # Deterministic across repeated calls (upstream would not be).
    for _ in range(5):
        assert check_constraints("p", constraints, "issue ## tagged") == [
            True
        ]


def test_unknown_constraint_id_fails_closed():
    results = check_constraints("p", [_c("no_such:checker")], "anything")
    assert results == [False]


def test_score_response_fraction():
    constraints = [
        _c("punctuation:no_comma"),
        _c("keywords:existence", keywords=["hello"]),
    ]
    both = "hello world no comma"
    one = "hello, world has comma"
    none = "goodbye, world"
    assert score_response("p", constraints, both) == 1.0
    assert score_response("p", constraints, one) == 0.5
    assert score_response("p", constraints, none) == 0.0


def test_score_response_empty_constraints_is_zero():
    assert score_response("p", [], "anything") == 0.0


def test_registry_covers_all_25_published_types():
    published = {
        "punctuation:no_comma",
        "length_constraints:number_words",
        "length_constraints:number_sentences",
        "keywords:forbidden_words",
        "detectable_format:number_highlighted_sections",
        "keywords:frequency",
        "combination:repeat_prompt",
        "startend:quotation",
        "change_case:english_lowercase",
        "keywords:existence",
        "detectable_format:title",
        "keywords:letter_frequency",
        "detectable_format:number_bullet_lists",
        "language:response_language",
        "detectable_content:number_placeholders",
        "length_constraints:number_paragraphs",
        "startend:end_checker",
        "detectable_content:postscript",
        "change_case:english_capital",
        "change_case:capital_word_frequency",
        "combination:two_responses",
        "detectable_format:json_format",
        "detectable_format:multiple_sections",
        "length_constraints:nth_paragraph_first_word",
        "detectable_format:constrained_response",
    }
    assert published <= set(INSTRUCTION_DICT)


# ---------------------------------------------------------------------------
# Layer 2: cross-check against the pristine upstream checkout
# ---------------------------------------------------------------------------


def _load_pristine():
    """Import the pristine (unpatched) upstream checkout, if present."""

    if not (RAW_CHECKER / "instruction_following_eval").is_dir():
        return None

    sys.path.insert(0, str(RAW_CHECKER))
    try:
        module = importlib.import_module(
            "instruction_following_eval.instructions_registry"
        )
        return module
    except Exception:  # pragma: no cover - pristine deps missing
        return None
    finally:
        try:
            sys.path.remove(str(RAW_CHECKER))
        except ValueError:  # pragma: no cover
            pass


@pytest.mark.skipif(
    not RAW_IFEVAL.exists() or not RAW_CHECKER.exists(),
    reason="pristine IFEval checkout / raw data not present",
)
def test_vendored_checkers_agree_with_pristine_upstream():
    """Every vendored result must equal the pristine upstream result."""

    pristine = _load_pristine()
    if pristine is None:  # pragma: no cover
        pytest.skip("pristine upstream package failed to import")

    # langdetect is nondeterministic on ambiguous text without a fixed
    # seed; pin it so vendored and pristine calls are comparable.
    import langdetect

    langdetect.DetectorFactory.seed = 0

    with RAW_IFEVAL.open() as handle:
        rows = [json.loads(line) for line in handle if line.strip()]

    # Fixed response panel: exercises compliant, non-compliant, empty,
    # and prompt-echo responses.
    panel = [
        "",
        "This is a plain response with no constraints satisfied, ok.",
        "word " * 50,
        "short answer. another sentence here.",
    ]

    comparisons = 0
    for row in rows[:60]:  # 60 rows is ample coverage; keeps the test fast
        prompt = row["prompt"]
        constraints = [
            {"id": iid, "kwargs": kw}
            for iid, kw in zip(row["instruction_id_list"], row["kwargs"])
        ]

        # Expected-divergent scope (KNOWN_DEVIATIONS): upstream's random
        # letter substitution for non a-z letter_frequency letters cannot
        # agree with our deterministic literal counting by construction.
        comparable = [
            c
            for c in constraints
            if not (
                c["id"] == "keywords:letter_frequency"
                and (
                    not c["kwargs"].get("letter")
                    or len(str(c["kwargs"].get("letter"))) > 1
                    or not str(c["kwargs"].get("letter")).lower().isalpha()
                )
            )
        ]
        if not comparable:
            continue

        responses = panel + [prompt, prompt[:200]]

        for response in responses:
            ours = check_constraints(prompt, comparable, response)

            theirs = []
            for constraint in comparable:
                iid = constraint["id"]
                kwargs = constraint.get("kwargs") or {}
                instruction = pristine.INSTRUCTION_DICT[iid](iid)
                try:
                    instruction.build_description(**kwargs)
                except TypeError:
                    instruction.build_description(prompt=prompt)
                try:
                    theirs.append(bool(instruction.check_following(response)))
                except Exception:  # pragma: no cover - fail-closed parity
                    theirs.append(False)

            assert ours == theirs, (
                f"Mismatch on row key={row['key']} "
                f"response={response[:60]!r}"
            )
            comparisons += len(comparable)

    assert comparisons > 500, "cross-check coverage too thin"
