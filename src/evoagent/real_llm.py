"""
Command-line entry point for the Phase 6C real-LLM evolution experiment.

Run:

    python -m evoagent.real_llm

Required environment:
    EVOAGENT_LLM_MODEL      model served by the endpoint (e.g. llama3.1)
    EVOAGENT_LLM_BASE_URL   OpenAI-compatible endpoint (default local Ollama)
    EVOAGENT_API_KEY        only for providers that require a key
"""

import argparse

from evoagent.experiments.real_llm import (
    DEFAULT_REAL_LLM_GENERATIONS,
    DEFAULT_REAL_LLM_POPULATION_SIZE,
    DEFAULT_REAL_LLM_SEED,
    DEFAULT_REAL_LLM_TEMPERATURE_MAX,
    REAL_LLM_BENCHMARK_PATH,
    REAL_LLM_RESULT_PATH,
    RealLLMExperimentError,
    compare_generations,
    run_real_llm_experiment,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evoagent.real_llm",
        description=(
            "Run the Phase 6C first genuine real-LLM evolutionary "
            "experiment against a live OpenAI-compatible provider."
        ),
    )
    parser.add_argument(
        "--population-size",
        type=int,
        default=DEFAULT_REAL_LLM_POPULATION_SIZE,
        help=(
            "population size "
            f"(default: {DEFAULT_REAL_LLM_POPULATION_SIZE})"
        ),
    )
    parser.add_argument(
        "--generations",
        type=int,
        default=DEFAULT_REAL_LLM_GENERATIONS,
        help=(
            "number of generations "
            f"(default: {DEFAULT_REAL_LLM_GENERATIONS})"
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_REAL_LLM_SEED,
        help=f"evolution seed (default: {DEFAULT_REAL_LLM_SEED})",
    )
    parser.add_argument(
        "--temperature-max",
        type=float,
        default=DEFAULT_REAL_LLM_TEMPERATURE_MAX,
        help=(
            "upper bound of initial population temperatures "
            f"(default: {DEFAULT_REAL_LLM_TEMPERATURE_MAX})"
        ),
    )
    parser.add_argument(
        "--benchmark",
        type=str,
        default=REAL_LLM_BENCHMARK_PATH,
        help=(
            "benchmark YAML file "
            f"(default: {REAL_LLM_BENCHMARK_PATH})"
        ),
    )
    parser.add_argument(
        "--output",
        type=str,
        default=REAL_LLM_RESULT_PATH,
        help=(
            "result JSON path "
            f"(default: {REAL_LLM_RESULT_PATH})"
        ),
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="print best genomes and execution details",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    try:
        result = run_real_llm_experiment(
            population_size=args.population_size,
            generations=args.generations,
            seed=args.seed,
            temperature_max=args.temperature_max,
            benchmark_path=args.benchmark,
            result_path=args.output,
        )
    except RealLLMExperimentError as exc:
        print()
        print("EvoAgent — Real-LLM Experiment FAILED")
        print("=" * 48)
        print()
        print(f"  {exc}")
        print()
        raise SystemExit(1)

    metadata = result.metadata or {}
    comparison = metadata.get("comparison", {})

    print()
    print("EvoAgent — Real-LLM Evolution Experiment")
    print("=" * 48)
    print()
    print(f"Provider:   {metadata.get('executor', 'unknown')}")
    print(f"Model:      {metadata.get('provider', {}).get('model', '-')}")
    print(
        f"Population: "
        f"{metadata.get('configuration', {}).get('population_size', '-')}"
    )
    print(
        f"Tasks:      "
        f"{metadata.get('configuration', {}).get('task_count', '-')}"
    )
    print(
        f"Generations:"
        f"{metadata.get('configuration', {}).get('generations', '-')}"
    )
    print(
        f"Seed:       "
        f"{metadata.get('configuration', {}).get('seed', '-')}"
    )
    print(
        f"Initial T:  "
        f"{metadata.get('configuration', {}).get('temperature_min', '-')} - "
        f"{metadata.get('configuration', {}).get('temperature_max', '-')}"
    )
    print()

    for generation in result.generations:
        print(
            f"Generation {generation.generation}: "
            f"best={generation.best_fitness:.2f}, "
            f"average={generation.average_fitness:.2f}"
        )

    print()
    print(f"Best fitness achieved: {result.best_fitness:.2f}")
    print()

    if comparison:
        print("Generation comparison:")
        print(f"  Generation 0:   best={comparison['generation_0_best']:.2f}, "
              f"avg={comparison['generation_0_average']:.2f}")
        print(f"  Final generation: best={comparison['final_generation_best']:.2f}, "
              f"avg={comparison['final_generation_average']:.2f}")
        print()

    if args.verbose:
        best_genomes = metadata.get("best_genomes", [])
        if best_genomes:
            print("Best genome per generation:")
            for entry in best_genomes:
                genome = entry.get("best_genome", {})
                print(
                    f"  gen {entry['generation']} "
                    f"(best_agent={entry['best_agent_id']}): "
                    f"plan={genome.get('planning_strategy')}, "
                    f"reason={genome.get('reasoning_strategy')}, "
                    f"verify={genome.get('verification_strategy')}, "
                    f"temp={genome.get('temperature')}"
                )
            print()

        stats = metadata.get("llm_execution", {})
        if stats:
            print("Provider execution:")
            for key in (
                "successful_calls",
                "failed_calls",
                "retries",
                "cache_hits",
                "cache_misses",
            ):
                print(f"  {key}: {stats.get(key)}")
            print(
                f"  budget: {stats.get('budget_used_calls')} used / "
                f"{stats.get('budget_max_calls')} allowed"
            )
            print()

    print(f"Results saved to {args.output}")
    print()


if __name__ == "__main__":
    main()