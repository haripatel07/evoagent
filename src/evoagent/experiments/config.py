from typing import Literal

from pydantic import BaseModel, Field

from evoagent.llm.config import LLMExecutionConfig


class ExperimentConfig(BaseModel):
    """
    Configuration for an evolutionary experiment.
    """

    population_size: int = Field(default=10, ge=1)
    generations: int = Field(default=5, ge=1)
    mutation_rate: float = Field(default=0.2, ge=0.0, le=1.0)
    tournament_size: int = Field(default=3, ge=2)
    elite_count: int = Field(default=1, ge=0)
    seed: int = Field(default=42, ge=0)
    model: str = Field(
        default="mock-model",
        min_length=1,
        description="Provider model assigned to every genome in the experiment.",
    )
    benchmark_path: str = "benchmarks/review1_tasks.yaml"
    executor_name: Literal["mock", "llm"] = "mock"
    llm: LLMExecutionConfig = Field(
        default_factory=LLMExecutionConfig,
        description="Guardrails for real LLM runs.",
    )
