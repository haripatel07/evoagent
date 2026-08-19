from evoagent.agents.mock_executor import MockExecutor
from evoagent.agents.genome import AgentGenome
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator


def create_genome(
    planning_strategy="direct",
    reasoning_strategy="concise",
    verification_strategy="none",
    temperature=0.3,
):
    return AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy=planning_strategy,
        reasoning_strategy=reasoning_strategy,
        verification_strategy=verification_strategy,
        temperature=temperature,
    )

def test_correct_output_gets_score_one():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    task = tasks[0]

    executor = MockExecutor()

    genome = create_genome(
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )

    execution = executor.execute(
        agent_id="agent_001",
        genome=genome,
        task=task,
    )

    evaluator = Evaluator()

    result = evaluator.evaluate(
        execution_result=execution,
        task=task,
    )

    assert result.correct is True
    assert result.score == 1.0

def test_incorrect_output_gets_score_zero():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    task = tasks[0]

    executor = MockExecutor()

    genome = create_genome()

    execution = executor.execute(
        agent_id="agent_001",
        genome=genome,
        task=task,
    )

    evaluator = Evaluator()

    result = evaluator.evaluate(
        execution_result=execution,
        task=task,
    )

    assert result.correct is False
    assert result.score == 0.0


def test_output_comparison_is_case_insensitive():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    task = tasks[1]

    executor = MockExecutor()

    genome = create_genome(
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )

    execution = executor.execute(
        agent_id="agent_001",
        genome=genome,
        task=task,
    )

    evaluator = Evaluator()

    result = evaluator.evaluate(
        execution_result=execution,
        task=task,
    )

    assert result.actual_output.lower() == task.expected_output.lower()