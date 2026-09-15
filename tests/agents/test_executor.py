from evoagent.agents.executor import AgentExecutionResult
from evoagent.agents.genome import AgentGenome
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark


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


def test_mock_executor_returns_execution_result():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = MockExecutor()

    result = executor.execute(
        agent_id="agent_001",
        genome=create_genome(),
        task=tasks[0],
    )

    assert isinstance(result, AgentExecutionResult)
    assert result.agent_id == "agent_001"
    assert result.task_id == "coding_001"
    assert isinstance(result.output, str)
    assert result.success is True
    assert result.error is None


def test_self_check_agent_produces_correct_output():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = MockExecutor()

    genome = create_genome(
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )

    result = executor.execute(
        agent_id="agent_001",
        genome=genome,
        task=tasks[0],
    )

    assert result.output == tasks[0].expected_output


def test_strong_genome_produces_correct_output():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = MockExecutor()

    genome = AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )

    result = executor.execute(
        agent_id="agent_001",
        genome=genome,
        task=tasks[0],
    )

    assert result.output == tasks[0].expected_output

def test_basic_agent_can_produce_incorrect_output():
    tasks = load_benchmark("benchmarks/review1_tasks.yaml")
    executor = MockExecutor()

    genome = create_genome()

    result = executor.execute(
        agent_id="agent_001",
        genome=genome,
        task=tasks[0],
    )

    assert result.output != tasks[0].expected_output