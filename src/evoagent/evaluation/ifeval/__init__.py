# coding=utf-8
# Copyright 2026 The Google Research Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# ---------------------------------------------------------------------------
# Attribution / vendoring notice
# ---------------------------------------------------------------------------
# `instructions.py`, `instructions_registry.py`, and `instructions_util.py`
# in this package are vendored from Google Research's IFEval reference
# implementation:
#
#   https://github.com/google-research/google-research
#     /tree/master/instruction_following_eval
#
# Copyright 2026 The Google Research Authors, licensed under Apache-2.0.
# The IFEval benchmark and its official instruction checkers are described in
# Zhou et al., "Instruction-Following Evaluation for Large Language Models"
# (2023). Using the official checkers is deliberate: the benchmark's metrics
# are *defined* by these checkers, so any reimplementation risks silently
# diverging from published numbers.
#
# Deviations from upstream (dependency hygiene + one determinism fix):
#   1. `absl.logging` replaced with the stdlib `logging` module
#      (upstream only calls `logging.error`).
#   2. The `immutabledict` wrapper removed around `LANGUAGE_CODES`
#      (upstream only reads that mapping).
#   3. Import paths rewritten from `instruction_following_eval` to
#      `evoagent.evaluation.ifeval`.
#   4. `LetterFrequencyChecker`: upstream substitutes a RANDOM ascii
#      letter whenever `letter` is not a single a-z char; the IFEval
#      dataset contains 2 such constraints (letter "#" and "!"), which
#      are therefore nondeterministic even under the official code. We
#      substitute randomly only when `letter` is None/empty (a path the
#      dataset never takes) and count any explicitly given single
#      non-space character literally. All 832 other constraints are
#      byte-for-byte upstream logic.
#
# Optional runtime dependencies of the vendored checkers:
#   - `langdetect`  (language:response_language constraints)
#   - `nltk` + punkt/punkt_tab data (length_constraints:number_sentences)
# Install with: pip install "langdetect" "nltk" && python -m nltk.downloader
# punkt punkt_tab
# ---------------------------------------------------------------------------

# langdetect's detector is nondeterministic on ambiguous text unless a
# seed is set; pin it so scoring is reproducible across runs/machines.
# This is a process-global setting of the optional `langdetect` dep.
# (If langdetect is not installed, the INSTRUCTION_DICT import below
# fails with a clear ImportError; the Evaluator only imports this
# package for ifeval-scored tasks.)
import langdetect

langdetect.DetectorFactory.seed = 0

from evoagent.evaluation.ifeval.instructions_registry import INSTRUCTION_DICT  # noqa: E402

#: Documented deviations from the pristine upstream checkers. Each entry
#: is (scope, description); see the vendoring notice above. The
#: fidelity cross-check test treats these scopes as expected-divergent.
KNOWN_DEVIATIONS = (
    (
        "keywords:letter_frequency with a non a-z letter",
        "Upstream draws a random letter for the 2 dataset constraints "
        "using letter '#' and '!'; we count the given character "
        "literally for determinism.",
    ),
)

__all__ = [
    "INSTRUCTION_DICT",
    "KNOWN_DEVIATIONS",
    "check_constraints",
    "score_response",
]


def check_constraints(prompt, constraints, response):
    """
    Run each IFEval constraint against a response.

    Args:
        prompt: The original task prompt. Needed by `combination:*`
            constraints (repeat_prompt, two_responses) whose checker
            description is built from the prompt rather than kwargs.
        constraints: A list of dicts, each `{"id": str, "kwargs": dict}`,
            matching one entry of IFEval's `instruction_id_list`/`kwargs`.
        response: The model response to check.

    Returns:
        A list of booleans, one per constraint, in order. A constraint
        whose checker raises is recorded as False (fail-closed) and the
        exception is logged; this matches upstream evaluation_lib, which
        treats an exception during checking as "not followed".
    """

    import logging

    results = []

    for constraint in constraints:
        instruction_id = constraint["id"]
        kwargs = constraint.get("kwargs") or {}

        try:
            instruction_cls = INSTRUCTION_DICT[instruction_id]
        except KeyError:
            logging.error(
                "Unknown IFEval instruction id: %s", instruction_id
            )
            results.append(False)
            continue

        try:
            instruction = instruction_cls(instruction_id)
            try:
                instruction.build_description(**kwargs)
            except TypeError:
                # combination:* checkers take the prompt instead of kwargs
                # (mirrors evaluation_lib's fallback path).
                instruction.build_description(prompt=prompt)
            followed = bool(instruction.check_following(response))
        except Exception:  # noqa: BLE001 - fail-closed, logged, upstream-equivalent
            logging.exception(
                "IFEval check failed for %s", instruction_id
            )
            followed = False

        results.append(followed)

    return results


def score_response(prompt, constraints, response):
    """
    Score a response against IFEval constraints.

    Returns:
        The fraction of constraints followed, in [0.0, 1.0]. This is the
        instruction-level metric; the prompt-level (strict) metric is
        `1.0` iff every constraint is followed.
    """

    if not constraints:
        return 0.0

    results = check_constraints(prompt, constraints, response)
    return sum(results) / len(results)
