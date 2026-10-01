"""
Phase D5 tests: A7 robustness measurement.

Offline only — MockExecutor and scripted stubs; no network.
"""

import json
import socket
import statistics

import pytest

from evoagent.agents.executor import AgentExecutionResult, AgentExecutor
from evoagent.agents.genome import AgentGenome
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.experiments.robustness import (
    ROBUSTNESS_K_MIN,
    compute_robustness,
    evaluate_robustness,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _genome(**overrides):
    base = {
        "model": "mock-model",
        "system_prompt": "You are a coding assistant.",
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "none",
        "temperature": 0.5,
    }
    base.update(overrides)
    return AgentGenome.model_validate(base)


def _task(task_id="instr_001", expected="42"):
    return BenchmarkTask(
        id=task_id,
        description="Return the expected answer.",
        input="What is the answer?",
        expected_output=expected,
        category="instruction",
        difficulty=1,
    )


class ScriptedExecutor(AgentExecutor):
    """Per-repeat output schedule: schedule[repeat_index][task_id] = output."""

    def __init__(self, schedule):
        self.schedule = list(schedule)
        self._call_counts = {}
        self.total_calls = 0

    def execute(self, agent_id, genome, task):
        self.total_calls += 1
        seen = self._call_counts.get(task.id, 0)
        self._call_counts[task.id] = seen + 1
        repeat = min(seen, len(self.schedule) - 1)
        output = self.schedule[repeat].get(task.id, "incorrect")
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output=output,
            success=True,
        )


# ---------------------------------------------------------------------------
# 1–3: known fitness list → mean, SD, robustness_R
# ---------------------------------------------------------------------------

def test_known_fitness_list_mean():
    task = _task()
    # One task, three repeats: fitness = 1.0, 0.0, 1.0
    executor = ScriptedExecutor(
        [
            {task.id: "42"},
            {task.id: "wrong"},
            {task.id: "42"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [task], executor=executor, k=3
    )
    assert result["raw_fitness"] == [1.0, 0.0, 1.0]
    assert result["mean"] == pytest.approx(statistics.mean([1.0, 0.0, 1.0]))
    assert result["mean"] == pytest.approx(2.0 / 3.0)


def test_known_fitness_list_stdev():
    task = _task()
    fitness = [1.0, 0.0, 1.0]
    executor = ScriptedExecutor(
        [
            {task.id: "42"},
            {task.id: "wrong"},
            {task.id: "42"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [task], executor=executor, k=3
    )
    assert result["stdev"] == pytest.approx(statistics.stdev(fitness))


def test_known_sd_to_robustness_r():
    values = [1.0, 0.0, 1.0]
    expected_sd = statistics.stdev(values)
    expected_r = max(0.0, 1.0 - 2.0 * expected_sd)
    assert compute_robustness(values) == pytest.approx(expected_r)
    assert expected_r == pytest.approx(0.0)

    constant = [0.75, 0.75, 0.75]
    assert compute_robustness(constant) == pytest.approx(1.0)

    mild = [0.5, 0.6, 0.55]
    sd = statistics.stdev(mild)
    assert compute_robustness(mild) == pytest.approx(max(0.0, 1.0 - 2.0 * sd))


def test_evaluate_robustness_r_matches_formula():
    task = _task()
    executor = ScriptedExecutor(
        [
            {task.id: "42"},
            {task.id: "wrong"},
            {task.id: "42"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [task], executor=executor, k=3
    )
    assert result["robustness_R"] == pytest.approx(
        compute_robustness(result["raw_fitness"])
    )


# ---------------------------------------------------------------------------
# 4: bounded R
# ---------------------------------------------------------------------------

def test_robustness_r_is_bounded_unit_interval():
    task = _task()
    cases = [
        [{task.id: "42"}, {task.id: "42"}, {task.id: "42"}],
        [{task.id: "x"}, {task.id: "y"}, {task.id: "z"}],
        [{task.id: "42"}, {task.id: "bad"}, {task.id: "42"}],
    ]
    for schedule in cases:
        executor = ScriptedExecutor(schedule)
        result = evaluate_robustness(
            _genome(), [task], executor=executor, k=3
        )
        r = result["robustness_R"]
        assert 0.0 <= r <= 1.0
        assert 0.0 <= compute_robustness(result["raw_fitness"]) <= 1.0

    for values in ([], [0.5], [0.0, 1.0], [0.1] * 10, list(range(10))):
        assert 0.0 <= compute_robustness([float(v) for v in values]) <= 1.0


# ---------------------------------------------------------------------------
# 5: k validation
# ---------------------------------------------------------------------------

def test_k_must_be_at_least_one():
    with pytest.raises(ValueError, match="k must be at least 1"):
        evaluate_robustness(_genome(), [_task()], executor=MockExecutor(), k=0)
    with pytest.raises(ValueError, match="k must be at least 1"):
        evaluate_robustness(_genome(), [_task()], executor=MockExecutor(), k=-1)


def test_planned_minimum_k_is_three():
    assert ROBUSTNESS_K_MIN == 3


def test_k_one_is_allowed_edge_case():
    task = _task()
    executor = ScriptedExecutor([{task.id: "42"}])
    result = evaluate_robustness(
        _genome(), [task], executor=executor, k=1
    )
    assert result["k"] == 1
    assert result["raw_fitness"] == [1.0]
    assert result["stdev"] == 0.0
    assert result["robustness_R"] == 1.0


# ---------------------------------------------------------------------------
# 6–7: per-task consistency
# ---------------------------------------------------------------------------

def test_task_consistency_all_identical():
    a = _task("instr_001", "42")
    b = _task("reas_001", "yes")
    executor = ScriptedExecutor(
        [
            {a.id: "42", b.id: "yes"},
            {a.id: "42", b.id: "yes"},
            {a.id: "42", b.id: "yes"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [a, b], executor=executor, k=3
    )
    assert result["per_task_consistency"] == pytest.approx(1.0)


def test_task_consistency_partial_inconsistency():
    stable = _task("instr_001", "42")
    unstable = _task("reas_001", "yes")
    executor = ScriptedExecutor(
        [
            {stable.id: "42", unstable.id: "yes"},
            {stable.id: "42", unstable.id: "no"},
            {stable.id: "42", unstable.id: "yes"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [stable, unstable], executor=executor, k=3
    )
    # stable consistent, unstable not → 1/2
    assert result["per_task_consistency"] == pytest.approx(0.5)
    assert result["raw_fitness"] == [1.0, 0.5, 1.0]


def test_task_consistency_all_inconsistent():
    a = _task("instr_001", "42")
    b = _task("reas_001", "yes")
    executor = ScriptedExecutor(
        [
            {a.id: "42", b.id: "yes"},
            {a.id: "0", b.id: "no"},
            {a.id: "42", b.id: "no"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [a, b], executor=executor, k=3
    )
    assert result["per_task_consistency"] == pytest.approx(0.0)


def test_task_consistency_empty_tasks_is_zero():
    result = evaluate_robustness(
        _genome(), [], executor=MockExecutor(), k=3
    )
    assert result["per_task_consistency"] == 0.0
    assert result["raw_fitness"] == [0.0, 0.0, 0.0]


# ---------------------------------------------------------------------------
# 8: deterministic stub runner produces expected result
# ---------------------------------------------------------------------------

def test_deterministic_mock_runner_stable_robustness():
    genome = _genome(
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )
    tasks = [_task("instr_001", "14"), _task("code_001", "yes")]
    first = evaluate_robustness(
        genome, tasks, executor=MockExecutor(), k=3
    )
    second = evaluate_robustness(
        genome, tasks, executor=MockExecutor(), k=3
    )

    assert first["raw_fitness"] == second["raw_fitness"]
    assert len(set(first["raw_fitness"])) == 1
    assert first["robustness_R"] == pytest.approx(1.0)
    assert first["per_task_consistency"] == pytest.approx(1.0)
    assert first["mean"] == pytest.approx(first["raw_fitness"][0])
    assert first["stdev"] == 0.0
    assert first["k"] == 3


def test_evaluate_reuses_same_configuration_each_repeat():
    genome = _genome()
    task = _task()
    seen_genomes = []

    class RecordingExecutor(ScriptedExecutor):
        def execute(self, agent_id, genome, task):
            seen_genomes.append(genome.model_dump())
            return super().execute(agent_id, genome, task)

    executor = RecordingExecutor([{task.id: "42"}] * 3)
    evaluate_robustness(genome, [task], executor=executor, k=3)
    assert len(seen_genomes) == 3
    assert all(g == genome.model_dump() for g in seen_genomes)


# ---------------------------------------------------------------------------
# 9: schema serialization
# ---------------------------------------------------------------------------

def test_result_is_json_serializable_with_required_fields():
    task = _task()
    executor = ScriptedExecutor(
        [
            {task.id: "42"},
            {task.id: "wrong"},
            {task.id: "42"},
        ]
    )
    result = evaluate_robustness(
        _genome(), [task], executor=executor, k=3
    )

    required = {
        "k",
        "raw_fitness",
        "mean",
        "stdev",
        "robustness_R",
        "per_task_consistency",
        "limitations",
    }
    assert required <= set(result)

    payload = json.dumps(result)
    restored = json.loads(payload)
    assert restored["k"] == 3
    assert restored["raw_fitness"] == [1.0, 0.0, 1.0]
    assert isinstance(restored["mean"], float)
    assert isinstance(restored["stdev"], float)
    assert isinstance(restored["robustness_R"], float)
    assert isinstance(restored["per_task_consistency"], float)
    assert len(restored["limitations"]) == 4


def test_limitations_document_required_caveats():
    result = evaluate_robustness(
        _genome(), [_task()], executor=MockExecutor(), k=3
    )
    text = " ".join(result["limitations"]).lower()
    assert "adversarial" in text
    assert "k=3" in text or "coarse" in text
    assert "descriptive" in text
    assert "single-model" in text


# ---------------------------------------------------------------------------
# 10: no network invocation
# ---------------------------------------------------------------------------

def test_no_network_invocation(monkeypatch):
    def _blocked(*args, **kwargs):
        raise AssertionError("network call attempted during A7 test")

    monkeypatch.setattr(socket, "socket", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)

    result = evaluate_robustness(
        _genome(),
        [_task()],
        executor=MockExecutor(),
        k=3,
    )
    assert result["k"] == 3
    assert 0.0 <= result["robustness_R"] <= 1.0
