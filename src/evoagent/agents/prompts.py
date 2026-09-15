from evoagent.agents.agent import AgentConfig
from evoagent.benchmarks.task import BenchmarkTask


def build_system_prompt(config: AgentConfig) -> str:
    """
    Assemble the final system prompt from an agent configuration.

    The base prompt from the genome is extended with explicit instructions
    for each active strategy so the evolved configuration actually
    influences model behavior.
    """

    instructions: list[str] = [config.system_prompt.strip()]

    strategy_instructions = {
        "plan_first": "Plan your approach before producing an answer.",
        "structured": (
            "Reason step by step and structure your response "
            "logically."
        ),
        "self_check": (
            "Verify your answer for correctness before responding."
        ),
    }

    for strategy in (
        config.planning_strategy,
        config.reasoning_strategy,
        config.verification_strategy,
    ):
        instruction = strategy_instructions.get(strategy, "")

        if instruction:
            instructions.append(instruction)

    return "\n\n".join(instructions)


def build_user_prompt(task: BenchmarkTask) -> str:
    """
    Assemble the user prompt for a benchmark task.
    """

    return f"{task.description}\n\n{task.input}"
