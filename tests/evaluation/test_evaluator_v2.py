"""Adversarial tests for the versioned scorer.

Every false-positive and false-negative input here is taken verbatim from
``results/final/real_world_audit/02_benchmark_fitness_semantics.md`` §§2–3,
so the tests are anchored to measured audit findings rather than invented
cases. Each test asserts **both** scorers: v1 must keep behaving exactly as
it did (historical comparability), v2 must close the format channels.

Offline only: no provider call, no network, no write under ``results/``.
"""

from __future__ import annotations

from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask, TaskScoring
from evoagent.evaluation.evaluator import Evaluator, EvaluatorV1
from evoagent.evaluation.result import EvaluationResult
from evoagent.evaluation.evaluator_v2 import (
    CLOSED_CONSTRUCTED_FALSE_POSITIVES,
    KNOWN_LIMITATIONS,
    SCORER_VERSION,
    EvaluatorV2,
)


def make_task(
    *,
    task_id: str,
    expected_output: str,
    scoring: TaskScoring | None = None,
) -> BenchmarkTask:
    return BenchmarkTask(
        id=task_id,
        description="adversarial fixture",
        input="fixture input",
        expected_output=expected_output,
        category="verification",
        difficulty=1,
        scoring=scoring,
    )


def score_with(scorer, task: BenchmarkTask, output: str, success: bool = True):
    result = scorer.evaluate(
        execution_result=AgentExecutionResult(
            agent_id="agent_001",
            task_id=task.id,
            output=output,
            success=success,
        ),
        task=task,
    )
    return result


def research_tasks() -> dict[str, BenchmarkTask]:
    return {task.id: task for task in load_benchmark("benchmarks/research_tasks.yaml")}


# --------------------------------------------------------------------- v1 --
def test_v1_is_preserved_under_the_versioned_alias():
    assert EvaluatorV1 is Evaluator
    assert SCORER_VERSION == "v2"
    assert EvaluationResult.model_fields["scorer_version"].default == "v1"


def test_v1_still_commits_the_four_constructed_false_positives():
    """Historical behaviour, asserted so a silent v1 edit is caught."""

    tasks = research_tasks()

    # ver_003: negation-adjacent substring
    ver_003 = score_with(
        Evaluator(),
        tasks["ver_003"],
        "TRUE because a> b so b is largest, and the claim is not false.",
    )
    assert ver_003.score == 1.0 and ver_003.correct is True

    # ver_003: irrelevant text that merely mentions the word
    ver_003_irrelevant = score_with(
        Evaluator(),
        tasks["ver_003"],
        "This answer mentions nothing about the function but the word false...",
    )
    assert ver_003_irrelevant.score == 1.0

    # instr_003: substring channel
    instr_003 = score_with(
        Evaluator(),
        tasks["instr_003"],
        "I used a maple tree and a brightly lit clockwise path.",
    )
    assert instr_003.score == 1.0

    # struct_003: str() type coercion
    struct_003 = score_with(
        Evaluator(),
        tasks["struct_003"],
        '{"host": "db-primary", "port": "5432"}',
    )
    assert struct_003.score == 1.0


def test_v1_still_commits_the_constructed_false_negatives():
    tasks = research_tasks()

    assert score_with(Evaluator(), tasks["instr_001"], "Yellow!").score == 0.0
    assert score_with(Evaluator(), tasks["reas_001"], "10:00 am.").score == 0.0
    assert score_with(Evaluator(), tasks["reas_003"], "20.").score == 0.0
    assert score_with(Evaluator(), tasks["code_003"], "[0,1, 4]").score == 0.0
    assert (
        score_with(
            Evaluator(),
            tasks["struct_001"],
            '```json\n{"name": "ada", "role": "programmer"}\n```',
        ).score
        == 0.0
    )


# ------------------------------------------------- closed false positives --
def test_fp_instr_003_maple_brightly_clockwise_is_closed_by_v2():
    tasks = research_tasks()
    output = "I used a maple tree and a brightly lit clockwise path."

    assert score_with(Evaluator(), tasks["instr_003"], output).score == 1.0
    fixed = score_with(EvaluatorV2(), tasks["instr_003"], output)
    assert fixed.score == 0.0 and fixed.correct is False

    required = tasks["instr_003"].scoring.required
    scorer = EvaluatorV2()
    assert scorer._matches_token("maple tree", "map") is False
    assert scorer._matches_token("brightly lit", "bright") is False
    assert scorer._matches_token("clockwise path", "clock") is False
    assert scorer._matches_token(required[0] + " and " + required[1], required[0]) is True


def test_fp_struct_003_string_port_is_closed_by_v2():
    tasks = research_tasks()
    output = '{"host": "db-primary", "port": "5432"}'

    assert score_with(Evaluator(), tasks["struct_003"], output).score == 1.0
    fixed = score_with(EvaluatorV2(), tasks["struct_003"], output)
    # host still matches, port no longer does -> partial credit, never full
    assert fixed.score == 0.5 and fixed.correct is False

    # the correct int form still passes, including a float spelling
    assert score_with(
        EvaluatorV2(), tasks["struct_003"], '{"host": "db-primary", "port": 5432}'
    ).score == 1.0
    assert score_with(
        EvaluatorV2(), tasks["struct_003"], '{"host": "db-primary", "port": 5432.0}'
    ).score == 1.0


def test_ver_003_negation_and_irrelevance_channels_are_a_documented_residual_risk():
    """v2 cannot fix a 'contains' contract's inability to read negation.

    The behaviour is asserted (v1 == v2 == 1.0) *and* required to be
    recorded in ``KNOWN_LIMITATIONS``, so a future silent change to this
    module fails the test instead of quietly altering the contract.
    """

    assert any("ver_003" in limitation for limitation in KNOWN_LIMITATIONS)

    tasks = research_tasks()
    for output in (
        "TRUE because a> b so b is largest, and the claim is not false.",
        "This answer mentions nothing about the function but the word false...",
    ):
        v1 = score_with(Evaluator(), tasks["ver_003"], output)
        v2 = score_with(EvaluatorV2(), tasks["ver_003"], output)
        assert v1.score == 1.0
        assert v2.score == 1.0


def test_closed_constructed_false_positives_are_recorded():
    assert len(CLOSED_CONSTRUCTED_FALSE_POSITIVES) == 2


# ------------------------------------------------- closed false negatives --
def test_v2_closes_at_least_ten_constructed_false_negatives():
    tasks = research_tasks()

    closed = [
        ("instr_001", "Yellow!"),
        ("reas_001", "10:00 am."),
        ("reas_003", "20."),
        ("code_003", "[0,1, 4]"),
        ("struct_001", '```json\n{"name": "ada", "role": "programmer"}\n```'),
        ("struct_002", '```json\n{\n  "date": "2026-09-17"\n}\n```'),
        ("struct_003", '```json\n{"host":"db-primary","port":5432}\n```'),
        ("ver_002", "**SyntaxError**"),
        ("code_002", "**3**"),
        ("reas_002", "**12**"),
        ("reas_003", "**20**\n\n(Bob is 10, Alice is 20. See the derivation.)"),
        ("plan_003", "**C**\n\nThe full dependency chain is: C before A."),
    ]

    for task_id, output in closed:
        v1 = score_with(Evaluator(), tasks[task_id], output)
        v2 = score_with(EvaluatorV2(), tasks[task_id], output)
        assert v1.score == 0.0, f"{task_id}: v1 unexpectedly scored {v1.score}"
        assert v2.score == 1.0, f"{task_id}: v2 did not close the false negative"
        assert v2.correct is True


def test_v2_does_not_open_new_false_positives_on_the_fixture_set():
    tasks = research_tasks()

    wrong = [
        ("instr_001", "green"),
        ("instr_003", "I used a maple tree and a brightly lit clockwise path."),
        ("struct_003", '{"host": "db-primary", "port": "5432"}'),
        ("ver_001", "ValueError"),
        ("plan_003", "D"),
        ("code_001", "4"),
    ]

    for task_id, output in wrong:
        result = score_with(EvaluatorV2(), tasks[task_id], output)
        assert result.correct is False, f"{task_id}: v2 credited {output!r}"
        assert result.score < 1.0


def test_a_non_json_contract_violation_still_scores_zero_under_v2():
    tasks = research_tasks()
    result = score_with(
        EvaluatorV2(), tasks["struct_001"], "name=ada, role=programmer"
    )
    assert result.score == 0.0 and result.correct is False


# ------------------------------------------------------------ shared rules --
def test_v2_still_fails_closed_on_an_unsuccessful_execution():
    tasks = research_tasks()
    result = EvaluatorV2().evaluate(
        execution_result=AgentExecutionResult(
            agent_id="agent_001",
            task_id="struct_001",
            output='{"name": "ada", "role": "programmer"}',
            success=False,
        ),
        task=tasks["struct_001"],
    )
    assert result.score == 0.0 and result.correct is False


def test_scorer_version_is_recorded_on_every_result():
    tasks = research_tasks()
    v1 = score_with(Evaluator(), tasks["instr_001"], "yellow")
    v2 = score_with(EvaluatorV2(), tasks["instr_001"], "yellow")
    assert v1.scorer_version == "v1"
    assert v2.scorer_version == "v2"
    assert v1.score == 1.0 and v2.score == 1.0


# -- regression found by the offline sensitivity scan (2026-10-09) ----------
#
# ``_strip_code_format`` used to return only the body of the first fenced
# block, discarding everything before and after it. An answer that shows a
# code block and then states its verdict in prose therefore lost the verdict,
# so a ``contains`` contract scored 0 where v1 (substring on the raw text)
# scored 1.0. The scan found exactly one such output among the 355 mapped
# real outputs; this test pins the corrected behaviour.

_FENCE_THEN_VERDICT = (
    "The function only compares `a` and `b`, completely ignoring `c`. "
    "For example, `biggest(1, 2, 100)` would return `2` instead of `100`. "
    "A correct version needs to consider all three values, such as:\n\n"
    "```python\n"
    "def biggest(a, b, c):\n"
    "    return a if a > b and a > c else (b if b > c else c)\n"
    "```\n\n"
    "**FALSE**"
)


def test_a_verdict_after_a_code_fence_is_not_lost_by_fence_stripping():
    tasks = research_tasks()
    task = tasks["ver_003"]
    v1 = score_with(Evaluator(), task, _FENCE_THEN_VERDICT)
    v2 = score_with(EvaluatorV2(), task, _FENCE_THEN_VERDICT)
    assert v1.score == 1.0 and v1.correct is True
    assert v2.score == 1.0 and v2.correct is True, (
        "v2 dropped the trailing verdict when stripping the code fence"
    )
