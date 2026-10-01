from typing import Literal

from pydantic import BaseModel, Field, model_validator

from evoagent.evolution.mutation import validate_frozen_genes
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
    temperature_min: float = Field(
        default=0.0,
        ge=0.0,
        le=2.0,
        description="Lower bound of initial population temperatures.",
    )
    temperature_max: float = Field(
        default=1.0,
        ge=0.0,
        le=2.0,
        description="Upper bound of initial population temperatures.",
    )
    benchmark_path: str = "benchmarks/review1_tasks.yaml"
    task_ids: list[str] | None = Field(
        default=None,
        description=(
            "Optional subset of benchmark task ids to run. When omitted, all "
            "tasks in benchmark_path are used (the historical behavior). "
            "Every listed id must exist in the benchmark."
        ),
    )
    executor_name: Literal["mock", "llm"] = "mock"
    record_best_genomes: bool = Field(
        default=False,
        description=(
            "Record the best genome of every generation in the result. "
            "Disabled by default so the deterministic baseline output is "
            "unchanged."
        ),
    )
    record_evaluations: bool = Field(
        default=False,
        description=(
            "Record per-individual, per-task evaluation results so research "
            "experiments can do per-category analysis. Disabled by default "
            "so the deterministic baseline output is unchanged."
        ),
    )
    mutation_strategy: Literal[
        "independent", "block", "single", "llm_guided"
    ] = Field(
        default="independent",
        description=(
            "Mutation strategy passed to GenomeMutator. 'llm_guided' is "
            "validated and recorded but requires an injected authorized "
            "executor/client; it never executes without one."
        ),
    )
    record_diversity: bool = Field(
        default=False,
        description=(
            "Compute unique_genome_ratio diversity every generation and "
            "record it on GenerationResult. Disabled by default."
        ),
    )
    record_lineage: bool = Field(
        default=False,
        description=(
            "Record per-individual lineage (origin, parent_ids, qualified_id) "
            "on GenerationResult. Disabled by default."
        ),
    )
    diversity_preservation: bool = Field(
        default=False,
        description=(
            "Immigrant-based diversity preservation (E8 / RQ-S4): after the "
            "next generation is built by the normal selection/crossover/"
            "mutation pipeline, if its unique_genome_ratio is below "
            "diversity_threshold the worst non-elite slots are replaced with "
            "fresh PopulationFactory immigrants (lineage origin 'immigrant', "
            "no parents). Off by default so existing behavior is unchanged."
        ),
    )
    diversity_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description=(
            "unique_genome_ratio strictly below this value triggers "
            "preservation. The diversity ratio domain is [0.0, 1.0], so any "
            "value outside it is rejected."
        ),
    )
    immigrant_rate: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description=(
            "Fraction of the population requested as immigrants when "
            "preservation triggers: k = max(1, round(rate x population)), "
            "clamped to the available non-elite slots. Bounded to [0.0, "
            "1.0] because it is a population fraction."
        ),
    )
    crossover_enabled: bool = Field(
        default=False,
        description=(
            "Enable uniform per-gene crossover between selected parents "
            "before mutation. Disabled by default so existing behavior is "
            "unchanged."
        ),
    )
    frozen_genes: dict | None = Field(
        default=None,
        description=(
            "Optional mapping of gene name -> fixed value. Frozen genes "
            "initialize to the specified value and never mutate. Used for "
            "ablation studies (A13)."
        ),
    )
    llm: LLMExecutionConfig = Field(
        default_factory=LLMExecutionConfig,
        description="Guardrails for real LLM runs.",
    )

    @model_validator(mode="after")
    def _check_frozen_genes(self) -> "ExperimentConfig":
        validate_frozen_genes(self.frozen_genes)
        return self
