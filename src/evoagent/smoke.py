"""
Command-line entry point for the Phase 6B real-LLM smoke experiment.

Run:

    python -m evoagent.smoke

Required environment:
    EVOAGENT_LLM_MODEL      model served by the endpoint (e.g. llama3.1)
    EVOAGENT_LLM_BASE_URL   OpenAI-compatible endpoint (default local Ollama)
    EVOAGENT_API_KEY        only for providers that require a key
"""

import argparse

from evoagent.experiments.smoke import (
    DEFAULT_SMOKE_GENERATIONS,
    DEFAULT_SMOKE_POPULATION_SIZE,
    DEFAULT_SMOKE_SEED,
    SMOKE_RESULT_PATH,
    SmokeExperimentError,
    run_smoke_experiment,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evoagent.smoke",
        description=(
            "Run the Phase 6B real-LLM smoke experiment: a small "
            "evolutionary run against a real LLM provider."
        ),
    )
    parser.add_argument(
        "--population-size",
        type=int,
        default=DEFAULT_SMOKE_POPULATION_SIZE,
        help=f"smoke population size (default: {DEFAULT_SMOKE_POPULATION_SIZE})",
    )
    parser.add_argument(
        "--generations",
        type=int,
        default=DEFAULT_SMOKE_GENERATIONS,
        help=f"number of generations (default: {DEFAULT_SMOKE_GENERATIONS})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SMOKE_SEED,
        help=f"evolution seed (default: {DEFAULT_SMOKE_SEED})",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=SMOKE_RESULT_PATH,
        help=(
            "result JSON path "
            f"(default: {SMOKE_RESULT_PATH})"
        ),
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="print per-generation and execution details",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    try:
        result = run_smoke_experiment(
            population_size=args.population_size,
            generations=args.generations,
            seed=args.seed,
            result_path=args.output,
        )
    except SmokeExperimentError as exc:
        print()
        print("EvoAgent — Real-LLM Smoke Experiment FAILED")
        print("=" * 48)
        print()
        print(f"  {exc}")
        print()
        raise SystemExit(1)

    metadata = result.metadata or {}

    print()
    print("EvoAgent — Real-LLM Smoke Experiment")
    print("=" * 48)
    print()
    print(f"Provider:   {metadata.get('executor', 'unknown')}")
    print(f"Model:      {metadata.get('provider', {}).get('model', '-')}")
    print(f"Population: {metadata.get('configuration', {}).get('population_size', '-')}")
    print(f"Tasks:      {metadata.get('configuration', {}).get('task_count', '-')}")
    print(f"Generations:{metadata.get('configuration', {}).get('generations', '-')}")
    print(f"Seed:       {metadata.get('configuration', {}).get('seed', '-')}")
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

    if args.verbose:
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