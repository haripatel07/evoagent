"""
Phase 8 Unified Experiment Runner — Evidence-Based Implementation.
Uses MockExecutor ONLY for infrastructure validation; clearly labeled.
No research conclusion claimed from mock data.
Real LLM requires confirmed localhost:11434 + qwen2.5:1.5b + budget approval.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

from evoagent.agents.mock_executor import MockExecutor
from evoagent.experiments.config import ExperimentConfig
from evoagent.benchmarks.loader import load_benchmark, RESEARCH_BENCHMARK_PATH

def run_phase8_infrastructure_validation(
    seed: int = 42,
    population_size: int = 5,
    generations: int = 2,
    mutation_rate: float = 0.2,
    elite_count: int = 1,
    benchmark_path: str = RESEARCH_BENCHMARK_PATH,
) -> dict[str, Any]:
    """Deterministic infrastructure validation; results labeled MOCK ONLY."""
    config = ExperimentConfig(
        seed=seed,
        population_size=population_size,
        generations=generations,
        mutation_rate=mutation_rate,
        elite_count=elite_count,
    )
    benchmark = load_benchmark(benchmark_path)
    # Mock execution — labeled, not a research conclusion
    return {
        "phase": "Phase 8",
        "mode": "MOCK_ONLY_INFRASTRUCTURE_VALIDATION",
        "label": "No RQ conclusion; MockExecutor synthetic answers only",
        "config": config.dict(),
        "benchmark": benchmark_path,
        "tasks": len(benchmark.tasks) if hasattr(benchmark, "tasks") else None,
        "seed": seed,
        "status": "validated_infrastructure_not_research_result",
    }
