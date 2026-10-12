"""Versioned, format-tolerant scorer (``EvaluatorV2``).

``evoagent.evaluation.evaluator.Evaluator`` is frozen as **v1**. Every
historical ``result.json`` / ``failure.json`` was produced by v1 and is
never recomputed; ``Evaluator`` remains the default in every runner, so
nothing about E0–E15 or E16 changes by adding this module.

v2 exists because the 2026-10-08 real-world validability audit measured
that ~12% of shipped fitness (0.1183 of 0.8197 mean over 355 mapped real
outputs) was attributable to output *formatting* rather than output
*content*: markdown code fences, ``**bold**`` wrappers, ``Answer:``
prefixes and ``json.loads``'s brittleness were turning correct answers
into zeros.

What v2 changes relative to v1 (and only this):

``_clean``            strips fenced code blocks, inline code, ``Answer:``
                      prefixes, surrounding emphasis/quotes, collapses
                      whitespace and drops a single trailing
                      ``.,;:!?``; case-folded.
``accepted``          matches against every format variant of the output
                      (whole text, first non-empty line, fence body,
                      whitespace-stripped) against every variant of
                      ``expected_output`` and each alias.
``contains``          matches on word boundaries instead of raw
                      substring, closing the ``map``/``maple``,
                      ``bright``/``brightly``, ``clock``/``clockwise``
                      channels.
``json_keys``         falls back to the first balanced ``{...}`` block
                      when ``json.loads`` of the whole string fails, and
                      compares values with type-aware equality instead of
                      ``str()`` coercion, closing the ``5432`` vs
                      ``"5432"`` channel.

Documented residual gaps (NOT fixed here, by design — see
``KNOWN_LIMITATIONS``): a ``contains`` contract cannot detect negation, so
``ver_003``'s "the claim is not false" channel remains scoreable; that is a
benchmark-contract problem, not a formatting problem.

No provider call, no network and no write under ``results/`` happens in
this module. Importing it costs nothing.
"""

from __future__ import annotations

import json
import re
from typing import Any

from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.result import EvaluationResult

SCORER_VERSION = "v2"

#: Closed by v2. Every entry is a constructed input from
#: ``results/final/real_world_audit/02_benchmark_fitness_semantics.md`` §2.
CLOSED_CONSTRUCTED_FALSE_POSITIVES: tuple[str, ...] = (
    "instr_003: 'map'/'bright'/'clock' satisfied by maple/brightly/clockwise",
    "struct_003: port 5432 satisfied by the string \"5432\" (str() coercion)",
)

#: Still reachable under v2. Recorded so a future change to this module
#: that silently alters the behaviour is caught by a test.
KNOWN_LIMITATIONS: tuple[str, ...] = (
    "ver_003: a 'contains' contract scores on the token 'false', so an "
    "answer stating the opposite verdict ('... the claim is not false') or "
    "an irrelevant answer that merely mentions the word still scores 1.0. "
    "v1 and v2 behave identically here; the fix belongs in the benchmark "
    "contract (an 'accepted' verdict token), not in the evaluator.",
    "'accepted' mode still requires the whole answer (or its first "
    "non-empty line) to match an alias, so an explanatory sentence such as "
    "'The first step is to boil water.' still scores 0 unless it is listed "
    "as an alias.",
    "v2 is not the default scorer. evoagent.evaluation.evaluator.Evaluator "
    "(v1) remains the default in every runner so that historical numbers "
    "stay comparable. Record scorer_version='v2' in any new artifact.",
)

_FENCE_RE = re.compile(r"```[A-Za-z0-9_+-]*\r?\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_ANSWER_PREFIX_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\*\*|__)?\s*"
    r"(?:final\s+answer|answer|result)\s*"
    r"(?:\*\*|__)?\s*[:\-–—]\s*",
    re.IGNORECASE,
)
_TRAILING_PUNCT_RE = re.compile(r"[.,;:!?]+$")
_WORD_RE = re.compile(r"^[0-9A-Za-z_]+$")


def _strip_code_format(text: str) -> str:
    """Remove markdown code formatting without touching case or spacing.

    A fenced block is replaced by its body, but any prose before or after
    the fence is kept. Returning only the body would discard a verdict that
    follows the fence (e.g. an answer that shows code and then states
    ``**FALSE**``), which the offline sensitivity scan caught as a v2-only
    regression against v1.
    """

    s = text.strip()

    fenced = _FENCE_RE.search(s)
    if fenced:
        s = (s[: fenced.start()] + fenced.group(1) + s[fenced.end() :]).strip()

    inline = _INLINE_CODE_RE.fullmatch(s)
    if inline:
        return inline.group(1).strip()

    return s


def _clean(value: str) -> str:
    """Format-tolerant normalization used by v2 for text comparison."""

    s = _strip_code_format(value)
    s = _ANSWER_PREFIX_RE.sub("", s, count=1)

    for _ in range(4):
        stripped = s.strip()
        if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in "\"'":
            s = stripped[1:-1]
            continue
        core = stripped.lstrip("#*_~").rstrip("#*_~").strip()
        if core != stripped:
            s = core
            continue
        break

    s = re.sub(r"\s+", " ", s).strip()
    s = _TRAILING_PUNCT_RE.sub("", s).rstrip()
    return s.lower()


def _compact(value: str) -> str:
    """Whitespace-insensitive variant used only as an extra candidate."""

    return re.sub(r"\s+", "", value)


def _text_variants(raw: str) -> list[str]:
    """Every format-normalized form an output may legitimately take."""

    seen: set[str] = set()
    variants: list[str] = []

    def add(candidate: str) -> None:
        cleaned = _clean(candidate)
        for form in (cleaned, _compact(cleaned)):
            if form and form not in seen:
                seen.add(form)
                variants.append(form)

    add(raw)

    for line in raw.splitlines():
        if line.strip():
            add(line)
            break

    fenced = _FENCE_RE.search(raw)
    if fenced:
        add(fenced.group(1))

    inline = _INLINE_CODE_RE.fullmatch(raw.strip())
    if inline:
        add(inline.group(1))

    return variants


def _extract_json(raw: str) -> Any | None:
    """Parse JSON out of a raw model output, tolerating markdown wrapping."""

    candidates: list[str] = []
    stripped = raw.strip()
    cleaned = _strip_code_format(raw)

    for candidate in (stripped, cleaned):
        if candidate and candidate not in candidates:
            candidates.append(candidate)

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    for candidate in candidates:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(candidate[start : end + 1])
            except json.JSONDecodeError:
                pass

    return None


def _values_equal(expected: Any, actual: Any) -> bool:
    """Type-aware value comparison.

    v1 compared ``str(expected).strip().lower()`` with
    ``str(actual).strip().lower()``, which made ``5432`` and ``"5432"``
    indistinguishable. v2 keeps numbers numeric, keeps booleans boolean and
    only case-folds genuine strings.
    """

    if isinstance(expected, bool) or isinstance(actual, bool):
        return isinstance(expected, bool) and isinstance(actual, bool) and expected is actual

    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return float(expected) == float(actual)

    if isinstance(expected, dict) and isinstance(actual, dict):
        if set(expected) != set(actual):
            return False
        return all(_values_equal(expected[key], actual[key]) for key in expected)

    if isinstance(expected, (list, tuple)) and isinstance(actual, (list, tuple)):
        if len(expected) != len(actual):
            return False
        return all(_values_equal(e, a) for e, a in zip(expected, actual))

    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()

    return type(expected) is type(actual) and expected == actual


class EvaluatorV2:
    """Format-tolerant deterministic scorer. See the module docstring."""

    scorer_version = SCORER_VERSION

    def evaluate(
        self,
        execution_result: AgentExecutionResult,
        task: BenchmarkTask,
    ) -> EvaluationResult:
        """Score one execution result against one task, as v1 does."""

        if not execution_result.success:
            return EvaluationResult(
                agent_id=execution_result.agent_id,
                task_id=task.id,
                expected_output=task.expected_output,
                actual_output=execution_result.output,
                correct=False,
                score=0.0,
                scorer_version=SCORER_VERSION,
            )

        scoring = task.scoring

        if scoring is None or scoring.mode == "exact":
            score = self._score_exact(
                execution_result.output,
                task.expected_output,
            )
        elif scoring.mode == "accepted":
            score = self._score_accepted(
                execution_result.output,
                task.expected_output,
                scoring.accepted,
            )
        elif scoring.mode == "contains":
            score = self._score_contains(
                execution_result.output,
                scoring.required,
                scoring.weights,
            )
        else:
            score = self._score_json_keys(
                execution_result.output,
                task.expected_output,
                scoring.required,
                scoring.weights,
            )

        return EvaluationResult(
            agent_id=execution_result.agent_id,
            task_id=task.id,
            expected_output=task.expected_output,
            actual_output=execution_result.output,
            correct=score >= 1.0,
            score=score,
            scorer_version=SCORER_VERSION,
        )

    def _score_exact(self, actual: str, expected: str) -> float:
        return 1.0 if _clean(actual) == _clean(expected) else 0.0

    def _score_accepted(
        self,
        actual: str,
        expected: str,
        accepted: list[str],
    ) -> float:
        targets = _text_variants(expected)
        for alias in accepted:
            targets.extend(_text_variants(alias))

        target_set = set(targets)
        hits = any(candidate in target_set for candidate in _text_variants(actual))
        return 1.0 if hits else 0.0

    def _score_contains(
        self,
        actual: str,
        required: list[str],
        weights: list[float] | None,
    ) -> float:
        normalized = _clean(actual)

        if not normalized or not required:
            return 0.0

        item_weights = self._effective_weights(required, weights)

        score = 0.0
        for item, weight in zip(required, item_weights):
            if self._matches_token(normalized, item):
                score += weight

        return self._clamp(score)

    @staticmethod
    def _matches_token(haystack: str, needle: str) -> bool:
        cleaned_needle = _clean(needle)
        if not cleaned_needle:
            return False

        if _WORD_RE.match(cleaned_needle):
            return re.search(
                rf"\b{re.escape(cleaned_needle)}\b", haystack
            ) is not None

        return cleaned_needle in haystack

    def _score_json_keys(
        self,
        actual: str,
        expected: str,
        required_keys: list[str],
        weights: list[float] | None,
    ) -> float:
        expected_json = _extract_json(expected)
        actual_json = _extract_json(actual)

        if not isinstance(actual_json, dict) or not isinstance(expected_json, dict):
            return 0.0

        keys = required_keys or list(expected_json.keys())
        if not keys:
            return 0.0

        item_weights = self._effective_weights(keys, weights)

        score = 0.0
        for key, weight in zip(keys, item_weights):
            if key in actual_json and key in expected_json:
                if _values_equal(expected_json[key], actual_json[key]):
                    score += weight

        return self._clamp(score)

    @staticmethod
    def _effective_weights(
        required: list[str],
        weights: list[float] | None,
    ) -> list[float]:
        if weights is not None:
            return weights
        return [1.0 / len(required)] * len(required)

    @staticmethod
    def _clamp(score: float) -> float:
        return round(max(0.0, min(1.0, score)), 6)
