from pathlib import Path

from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner


def test_experiment_runner_produces_result():
    config = ExperimentConfig(
        population_size=5,
        generations=3,
        mutation_rate=0.2,
        tournament_size=2,
        seed=42,
    )

    runner = ExperimentRunner(config)

    result = runner.run()

    assert len(result.generations) == 3

    for generation in result.generations:
        assert 0.0 <= generation.best_fitness <= 1.0
        assert 0.0 <= generation.average_fitness <= 1.0


def test_experiment_result_can_be_saved(tmp_path: Path):
    config = ExperimentConfig(
        population_size=5,
        generations=2,
        seed=42,
    )

    runner = ExperimentRunner(config)

    result = runner.run()

    output_path = tmp_path / "result.json"

    runner.save_result(
        result,
        output_path,
    )

    assert output_path.exists()
    assert output_path.read_text(encoding="utf-8")