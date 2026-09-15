from pathlib import Path

import pytest
from pydantic import ValidationError

from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.loader import (
    CODE_AI_BENCHMARK_PATH,
    load_benchmark,
    load_code_ai_benchmark,
    load_research_benchmark,
    validate_benchmark,
)
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator

# One task per capability), with two tasks in the two capabilities where a
# second difficulty level adds independent signal (tracing, complexity).
CATEGORY_COUNTS = {
    "code_tracing": 2,
    "bug_identification": 1,
    "bug_fix_reasoning": 1,
    "algorithm_selection": 1,
    "complexity_analysis": 2,
    "test_case_generation": 1,
    "constraint_aware_design": 1,
    "code_verification": 1,
}


def eval_task(task: BenchmarkTask, output: str, success: bool = True):
    evaluator = Evaluator()

    return evaluator.evaluate(
        execution_result=AgentExecutionResult(
            agent_id="agent_001",
            task_id=task.id,
            output=output,
            success=success,
        ),
        task=task,
    )


def task_by_id(tasks: list[BenchmarkTask], task_id: str) -> BenchmarkTask:
    return next(task for task in tasks if task.id == task_id)


# ---------------------------------------------------------------
# Loading and structure
# ---------------------------------------------------------------


def test_code_ai_benchmark_has_10_tasks():
    tasks = load_code_ai_benchmark()

    assert len(tasks) == 10


def test_code_ai_benchmark_covers_all_capability_categories():
    tasks = load_code_ai_benchmark()

    counts: dict[str, int] = {}

    for task in tasks:
        counts[task.category] = counts.get(task.category, 0) + 1

    assert counts == CATEGORY_COUNTS


def test_code_ai_benchmark_task_ids_are_unique():
    tasks = load_code_ai_benchmark()

    ids = [task.id for task in tasks]

    assert len(ids) == len(set(ids))


def test_code_ai_difficulty_is_mixed_and_within_range():
    tasks = load_code_ai_benchmark()

    difficulties = {task.difficulty for task in tasks}

    assert difficulties == {1, 2, 3}
    assert all(1 <= task.difficulty <= 3 for task in tasks)


def test_all_code_ai_tasks_are_tagged():
    tasks = load_code_ai_benchmark()

    for task in tasks:
        assert "code_ai" in task.tags
        assert task.category in task.tags


def test_code_ai_scoring_modes_are_declared():
    tasks = load_code_ai_benchmark()

    modes = [task.scoring.mode if task.scoring else "exact" for task in tasks]

    assert modes.count("accepted") == 5
    assert modes.count("contains") == 4
    assert modes.count("json_keys") == 1
    assert modes.count("exact") == 0


def test_code_ai_benchmark_integrity_returns_categories():
    tasks = load_benchmark(CODE_AI_BENCHMARK_PATH)

    categories = validate_benchmark(tasks)

    assert set(categories) == set(CATEGORY_COUNTS)


def test_code_ai_spot_check_expected_outputs():
    tasks = load_code_ai_benchmark()

    by_id = {task.id: task for task in tasks}

    assert by_id["trace_001"].expected_output == "6"
    assert by_id["trace_002"].expected_output == "24"
    assert by_id["complx_001"].expected_output == "O(n^2)"
    assert by_id["codeverify_001"].expected_output == "FALSE"
    assert by_id["testgen_001"].expected_output == (
        '{"positive": [4, 8], "negative": [-3, -6], "zero": [0, 0]}'
    )


def test_code_ai_benchmark_contains_no_execution_dependencies():
    tasks = load_code_ai_benchmark()

    forbidden = ["import subprocess", "exec(", "eval(", "open(", "http://"]

    for task in tasks:
        combined = task.description + "\n" + task.input
        for token in forbidden:
            assert token not in combined


def test_all_benchmark_files_share_no_duplicate_ids():
    code_ai = load_code_ai_benchmark()
    research = load_research_benchmark()
    review1 = load_benchmark("benchmarks/review1_tasks.yaml")
    smoke = load_benchmark("benchmarks/smoke_llm_tasks.yaml")

    ids = [task.id for task in code_ai + research + review1 + smoke]

    assert len(ids) == len(set(ids))


# ---------------------------------------------------------------
# Scoring behavior
# ---------------------------------------------------------------


def test_correct_outputs_score_full_credit():
    tasks = load_code_ai_benchmark()

    correct = {
        "trace_001": "6",
        "trace_002": "24",
        "bugid_001": "an all-negative list, returns 0",
        "bugfix_001": (
            "it skips the first element; change range(1, len(nums)) "
            "to range(0, len(nums)) or start at index 0"
        ),
        "algsel_001": "set",
        "complx_001": "O(n^2)",
        "complx_002": "O(n)",
        "testgen_001": (
            '{"positive": [4, 8], "negative": [-3, -6], "zero": [0, 0]}'
        ),
        "desconst_001": (
            "def sum_positive(values):\n"
            "    total = 0\n"
            "    for v in values:\n"
            "        if v > 0:\n"
            "            total += v\n"
            "    return total"
        ),
        "codeverify_001": "It fails on [1, 2, 3]; verdict FALSE.",
    }

    for task in tasks:
        result = eval_task(task, correct[task.id])

        assert result.score == 1.0, task.id
        assert result.correct is True, task.id


def test_incorrect_outputs_score_zero():
    tasks = load_code_ai_benchmark()

    wrong = {
        "trace_001": "7",
        "trace_002": "120",
        "bugid_001": "an all-positive list, returns 9",
        "bugfix_001": "the function is correct",
        "algsel_001": "list",
        "complx_001": "O(n)",
        "complx_002": "O(1)",
        "testgen_001": "not json at all",
        "desconst_001": "take the positives and collapse them with sum()",
        "codeverify_001": "The solution is correct; TRUE.",
    }

    for task in tasks:
        result = eval_task(task, wrong[task.id])

        assert result.score == 0.0, task.id
        assert result.correct is False, task.id


def test_failed_execution_scores_zero_for_all_code_ai_tasks():
    tasks = load_code_ai_benchmark()

    for task in tasks:
        result = eval_task(task, "ignored output", success=False)

        assert result.score == 0.0
        assert result.correct is False


def test_empty_output_scores_zero():
    tasks = load_code_ai_benchmark()

    for task in tasks:
        assert eval_task(task, "   ").score == 0.0


# ---------------------------------------------------------------
# Partial credit / malformed outputs
# ---------------------------------------------------------------


def test_bug_identification_partial_credit():
    tasks = load_code_ai_benchmark()
    bugid = task_by_id(tasks, "bugid_001")

    property_only = eval_task(bugid, "the input is an all-negative list")

    assert property_only.score == pytest.approx(0.5)
    assert property_only.correct is False

    value_only = eval_task(bugid, "it incorrectly returns 0")

    assert value_only.score == pytest.approx(0.5)
    assert value_only.correct is False


def test_bug_fix_reasoning_partial_credit():
    tasks = load_code_ai_benchmark()
    bugfix = task_by_id(tasks, "bugfix_001")

    skipped_only = eval_task(bugfix, "it skips the first element")

    assert skipped_only.score == pytest.approx(0.3)
    assert skipped_only.correct is False


def test_constraint_aware_design_partial_credit():
    tasks = load_code_ai_benchmark()
    desconst = task_by_id(tasks, "desconst_001")

    missing_loop = eval_task(
        desconst,
        "def sum_positive(values):\n"
        "    total = 0\n"
        "    return max(values, 0)",
    )

    assert missing_loop.score == pytest.approx(0.75)
    assert missing_loop.correct is False

    def_line_only = eval_task(desconst, "def sum_positive(values): pass")

    assert def_line_only.score == pytest.approx(0.5)
    assert def_line_only.correct is False


def test_test_case_generation_partial_credit():
    tasks = load_code_ai_benchmark()
    testgen = task_by_id(tasks, "testgen_001")

    two_of_three = eval_task(
        testgen,
        '{"positive": [4, 8], "negative": [-3, -6], "zero": [1, 2]}',
    )

    assert two_of_three.score == pytest.approx(2 / 3)
    assert two_of_three.correct is False

    missing = eval_task(testgen, '{"positive": [4, 8]}')

    assert missing.score == pytest.approx(1 / 3)
    assert missing.correct is False


def test_test_case_generation_malformed_json_scores_zero():
    tasks = load_code_ai_benchmark()
    testgen = task_by_id(tasks, "testgen_001")

    malformed = eval_task(testgen, '{"positive": [4, 8], "negative": ')

    assert malformed.score == 0.0
    assert malformed.correct is False


def test_code_verification_rejects_wrong_verdict():
    tasks = load_code_ai_benchmark()
    codeverify = task_by_id(tasks, "codeverify_001")

    wrong_verdict = eval_task(
        codeverify,
        "The proposal returns True for [1, 2, 3], so it is TRUE.",
    )

    assert wrong_verdict.score == 0.0
    assert wrong_verdict.correct is False


def test_every_code_ai_task_supports_deterministic_discrimination():
    tasks = load_code_ai_benchmark()

    for task in tasks:
        correct = eval_task(task, task.expected_output)
        wrong = eval_task(task, "definitely not the right answer")

        assert correct.score > wrong.score, task.id
        assert wrong.score < 1.0, task.id


# ---------------------------------------------------------------
# Schema: tags metadata
# ---------------------------------------------------------------


def test_task_tags_default_to_empty():
    task = BenchmarkTask(
        id="plain_001",
        description="a",
        input="a",
        expected_output="a",
        category="reasoning",
        difficulty=1,
    )

    assert task.tags == []


def test_task_accepts_tags():
    task = BenchmarkTask(
        id="code_001",
        description="a",
        input="a",
        expected_output="a",
        category="code_tracing",
        difficulty=1,
        tags=["code_ai", "code_tracing"],
    )

    assert task.tags == ["code_ai", "code_tracing"]


def test_empty_tag_is_rejected():
    with pytest.raises(ValidationError):
        BenchmarkTask(
            id="code_001",
            description="a",
            input="a",
            expected_output="a",
            category="code_tracing",
            difficulty=1,
            tags=["code_ai", "  "],
        )


# ---------------------------------------------------------------
# Cross-benchmark regression
# ---------------------------------------------------------------


def test_research_benchmark_regression_is_unchanged():
    tasks = load_research_benchmark()

    assert len(tasks) == 18

    counts: dict[str, int] = {}

    for task in tasks:
        assert task.tags == []
        counts[task.category] = counts.get(task.category, 0) + 1

    assert all(count == 3 for count in counts.values())


def test_code_ai_benchmark_is_additive_and_loads_alongside_others(tmp_path: Path):
    code_ai = load_code_ai_benchmark()
    research = load_research_benchmark()
    review1 = load_benchmark("benchmarks/review1_tasks.yaml")
    smoke = load_benchmark("benchmarks/smoke_llm_tasks.yaml")

    assert len(code_ai) == 10
    assert len(research) == 18
    assert len(review1) == 5
    assert len(smoke) == 2
    assert all(task.scoring is None for task in review1)
    assert all(task.scoring is None for task in smoke)