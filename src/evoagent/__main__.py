from evoagent.benchmarks.loader import load_benchmark
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner


def main() -> None:
    config = ExperimentConfig()

    tasks = load_benchmark(
        config.benchmark_path
    )

    runner = ExperimentRunner(config)

    result = runner.run()

    print()
    print("EvoAgent — Review 1 Evolution Experiment")
    print("=" * 48)
    print()
    print(f"Population:  {config.population_size}")
    print(f"Tasks:       {len(tasks)}")
    print(f"Generations: {config.generations}")
    print(f"Mutation:    {config.mutation_rate}")
    print(f"Tournament:  {config.tournament_size}")
    print(f"Seed:        {config.seed}")
    print()

    for generation in result.generations:
        print(
            f"Generation {generation.generation}: "
            f"best={generation.best_fitness:.2f}, "
            f"average={generation.average_fitness:.2f}"
        )

    print()
    print(
        f"Best fitness achieved: "
        f"{result.best_fitness:.2f}"
    )

    ExperimentRunner.save_result(
        result,
        "results/review1_result.json",
    )

    print()
    print(
        "Results saved to "
        "results/review1_result.json"
    )


if __name__ == "__main__":
    main()