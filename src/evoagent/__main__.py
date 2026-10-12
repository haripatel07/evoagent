"""EvoAgent command-line interface.

Subcommands:

    demo     Deterministic Review 1 run (MockExecutor, seed 42) — the default
    run      Configurable deterministic evolution run (MockExecutor)
    eval     Score one genome on a benchmark with the MockExecutor (offline)
    analyze  Descriptive statistics over a saved result.json (read-only)

Every subcommand is offline: they use the deterministic ``MockExecutor`` or read
existing artifacts, and make zero provider calls. Real-LLM runs stay behind the
authorization-gated drivers under ``scripts/`` — this CLI opens no gate.

Running ``python -m evoagent`` with no arguments is exactly ``demo`` (the
historical Review 1 behavior, including the byte-identical output artifact).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.agents.mock_executor import MockExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.experiments import stats
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.runner import ExperimentRunner

DEFAULT_BENCHMARK = "benchmarks/review1_tasks.yaml"
DEFAULT_DEMO_OUTPUT = "results/review1_result.json"
DEFAULT_RUN_OUTPUT = "results/cli_run_result.json"

PRESETS: dict[str, dict[str, object]] = {
    "naive": {
        "system_prompt": "You are a helpful assistant.",
        "planning_strategy": PlanningStrategy.DIRECT,
        "reasoning_strategy": ReasoningStrategy.CONCISE,
        "verification_strategy": VerificationStrategy.NONE,
    },
    "cot": {
        "system_prompt": (
            "You are a careful, thorough assistant. Reason step by step "
            "before answering, and double-check your reasoning for errors."
        ),
        "planning_strategy": PlanningStrategy.PLAN_FIRST,
        "reasoning_strategy": ReasoningStrategy.STRUCTURED,
        "verification_strategy": VerificationStrategy.SELF_CHECK,
    },
}


def cmd_demo(_args: argparse.Namespace) -> int:
    """Historical Review 1 run — output byte-identical to the frozen artifact."""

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
        DEFAULT_DEMO_OUTPUT,
    )

    print()
    print(
        "Results saved to "
        f"{DEFAULT_DEMO_OUTPUT}"
    )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Configurable deterministic evolution run (MockExecutor, offline)."""

    try:
        config = ExperimentConfig(
            seed=args.seed,
            population_size=args.population,
            generations=args.generations,
            benchmark_path=args.benchmark,
        )
        tasks = load_benchmark(config.benchmark_path)
    except (ValidationError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    result = ExperimentRunner(config).run()

    print()
    print("EvoAgent — Evolution Run")
    print("=" * 48)
    print("Mode:        mock (offline, deterministic)")
    print(f"Population:  {config.population_size}")
    print(f"Tasks:       {len(tasks)}")
    print(f"Generations: {config.generations}")
    print(f"Seed:        {config.seed}")
    print(f"Benchmark:   {config.benchmark_path}")
    print()

    for generation in result.generations:
        print(
            f"Generation {generation.generation}: "
            f"best={generation.best_fitness:.2f}, "
            f"average={generation.average_fitness:.2f}"
        )

    print()
    print(f"Best fitness achieved: {result.best_fitness:.2f}")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    ExperimentRunner.save_result(result, output)
    print(f"Results saved to {output}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    """Score one genome on a benchmark with the MockExecutor (offline)."""

    preset = PRESETS[args.preset]
    try:
        genome = AgentGenome(
            model=args.model,
            system_prompt=str(preset["system_prompt"]),
            planning_strategy=preset["planning_strategy"],  # type: ignore[arg-type]
            reasoning_strategy=preset["reasoning_strategy"],  # type: ignore[arg-type]
            verification_strategy=preset["verification_strategy"],  # type: ignore[arg-type]
            temperature=args.temperature,
        )
        tasks = load_benchmark(args.benchmark)
    except (ValidationError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.limit is not None:
        tasks = tasks[: args.limit]
    if not tasks:
        print(f"error: no tasks in {args.benchmark}", file=sys.stderr)
        return 2

    executor: AgentExecutor = MockExecutor()
    evaluator = Evaluator()

    scores: list[float] = []
    for task in tasks:
        execution = executor.execute(
            agent_id="eval_000",
            genome=genome,
            task=task,
        )
        evaluation = evaluator.evaluate(
            execution_result=execution,
            task=task,
        )
        scores.append(evaluation.score)

    strict = sum(1 for score in scores if score == 1.0) / len(scores)

    print()
    print("EvoAgent — Genome Evaluation")
    print("=" * 48)
    print(f"Mode:        mock (offline, deterministic)")
    print(f"Benchmark:   {args.benchmark}")
    print(f"Tasks:       {len(scores)}")
    print(f"Preset:      {args.preset}")
    print(f"Temperature: {args.temperature}")
    print()
    print(f"Mean score:      {sum(scores) / len(scores):.4f}")
    print(f"Strict (== 1.0): {strict:.4f}")

    spread = stats.summary(scores)
    print(
        "Spread:          "
        f"min={spread['min']:.4f} median={spread['median']:.4f} "
        f"max={spread['max']:.4f} stdev={spread['stdev']:.4f}"
    )
    if all(score == 0.0 for score in scores):
        print()
        print(
            "note: MockExecutor uses a fixed quality landscape — the naive\n"
            "preset scores 0 by design. Try\n"
            "  python -m evoagent eval --preset cot --temperature 0.4\n"
            "for a genome that scores 1.0 on every mock task."
        )
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    """Read-only descriptive statistics over a saved EvolutionResult."""

    path = Path(args.result)
    if not path.exists():
        print(f"error: result file not found: {path}", file=sys.stderr)
        return 2

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"error: cannot read {path}: {exc}", file=sys.stderr)
        return 2

    generations = data.get("generations") or []
    best = [
        float(g["best_fitness"])
        for g in generations
        if g.get("best_fitness") is not None
    ]
    average = [
        float(g["average_fitness"])
        for g in generations
        if g.get("average_fitness") is not None
    ]
    if not best:
        print(
            f"error: no generation fitness found in {path}",
            file=sys.stderr,
        )
        return 2

    best_stats = stats.summary(best)
    average_stats = stats.summary(average)

    print()
    print("EvoAgent — Result Analysis")
    print("=" * 48)
    print(f"Result file:   {path}")
    print(f"Generations:   {len(best)}")
    stopped = data.get("stopped_early")
    if stopped is not None:
        print(f"Stopped early: {stopped}")
    print()
    print("Best fitness per generation:")
    print(
        "  "
        + "  ".join(f"{value:.3f}" for value in best)
    )
    print()
    print(f"{'stat':<10}{'best':>12}{'average':>12}")
    for key in ("mean", "median", "stdev", "min", "max", "q25", "q75"):
        print(
            f"{key:<10}"
            f"{best_stats[key]:>12.4f}"
            f"{average_stats[key]:>12.4f}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evoagent",
        description=(
            "EvoAgent offline CLI (demo/run/eval/analyze). "
            "Real-LLM runs require the authorization-gated drivers under scripts/."
        ),
    )
    subparsers = parser.add_subparsers(dest="command")

    demo = subparsers.add_parser(
        "demo",
        help="deterministic Review 1 run (default subcommand)",
    )
    demo.set_defaults(func=cmd_demo)

    run = subparsers.add_parser(
        "run",
        help="configurable deterministic evolution run (mock executor)",
    )
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--population", type=int, default=10)
    run.add_argument("--generations", type=int, default=5)
    run.add_argument("--benchmark", default=DEFAULT_BENCHMARK)
    run.add_argument("--output", default=DEFAULT_RUN_OUTPUT)
    run.set_defaults(func=cmd_run)

    evaluate = subparsers.add_parser(
        "eval",
        help="score one genome on a benchmark (mock executor, offline)",
    )
    evaluate.add_argument("--benchmark", default=DEFAULT_BENCHMARK)
    evaluate.add_argument("--preset", choices=sorted(PRESETS), default="naive")
    evaluate.add_argument("--model", default="mock-model")
    evaluate.add_argument("--temperature", type=float, default=0.0)
    evaluate.add_argument("--limit", type=int, default=None)
    evaluate.set_defaults(func=cmd_eval)

    analyze = subparsers.add_parser(
        "analyze",
        help="descriptive statistics over a saved result.json (read-only)",
    )
    analyze.add_argument("--result", default=DEFAULT_DEMO_OUTPUT)
    analyze.set_defaults(func=cmd_analyze)

    return parser


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        argv = ["demo"]

    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.print_help(sys.stderr)
        return 2
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
