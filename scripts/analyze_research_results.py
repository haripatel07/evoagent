"""
Deterministic Phase 8 research analysis artifacts.

Reads the persisted full research experiment (results/research_result.json)
and writes:

- results/research_analysis.json  - machine-readable summary tables
- results/research_analysis.md     - human-readable analysis for Review 1

Stdlib only; no plotting or statistical-test dependency. The report itself
contains per-category aggregations and repeated-run mean/std, so this script
only re-formats and cross-tabulates the already-recorded numbers.
"""

import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

RESULT_PATH = Path("results/research_result.json")
JSON_OUTPUT = Path("results/research_analysis.json")
MD_OUTPUT = Path("results/research_analysis.md")

CATEGORIES = [
    "instruction_following",
    "reasoning",
    "structured_output",
    "verification",
    "planning",
    "code_reasoning",
]


def load_report() -> dict:
    with RESULT_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def format_score(value: float) -> str:
    return f"{value:.4f}"


def build_tables(report: dict) -> dict:
    baseline = report["baseline"]
    initial = report["initial_population"]
    evolved = report["evolved_population"]

    category_rows = []

    for category in CATEGORIES:
        baseline_score = baseline["per_category"][category]["mean_score"]
        initial_score = initial["per_category"][category]["mean_score"]
        evolved_score = evolved["per_category"][category]["mean_score"]
        category_rows.append(
            {
                "category": category,
                "task_count": baseline["per_category"][category]["task_count"],
                "baseline_mean_score": baseline_score,
                "initial_mean_score": initial_score,
                "evolved_mean_score": evolved_score,
                "initial_to_evolved_absolute": (
                    evolved_score - initial_score
                ),
                "initial_to_evolved_relative": (
                    (evolved_score - initial_score) / initial_score
                    if initial_score != 0
                    else None
                ),
            }
        )

    fitness_progression = [
        {
            "run": entry["seed"],
            "generations": [
                {
                    "generation": gen["generation"],
                    "best_fitness": gen["best_fitness"],
                    "average_fitness": gen["average_fitness"],
                    "best_agent_id": gen["best_agent_id"],
                }
                for gen in entry["generations"]
            ],
        }
        for entry in report["metadata"]["fitness_progression"]
    ]

    return {
        "experiment_id": report["experiment_id"],
        "timestamp": report["timestamp"],
        "benchmark_id": report["benchmark"]["benchmark_id"],
        "overall": {
            "baseline_mean_score": baseline["overall_mean_score"],
            "initial_mean_score": initial["overall_mean_score"],
            "evolved_mean_score": evolved["overall_mean_score"],
        },
        "categories": category_rows,
        "improvement": report["improvement"],
        "repeated_runs": report["repeated_runs"],
        "fitness_progression": fitness_progression,
        "llm_execution": report["metadata"]["llm_execution"],
        "generated_by": "scripts/analyze_research_results.py",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def mean_scores_across_runs(report: dict) -> dict:
    """Best/average fitness at final generation per run, cross-tabulated."""
    runs = report["metadata"]["fitness_progression"]

    final_best = [entry["generations"][-1]["best_fitness"] for entry in runs]
    final_avg = [
        entry["generations"][-1]["average_fitness"] for entry in runs
    ]

    return {
        "final_best_per_run": final_best,
        "final_best_mean": statistics.mean(final_best),
        "final_best_stdev": (
            statistics.stdev(final_best) if len(final_best) > 1 else 0.0
        ),
        "final_average_per_run": final_avg,
        "final_average_mean": statistics.mean(final_avg),
        "final_average_stdev": (
            statistics.stdev(final_avg) if len(final_avg) > 1 else 0.0
        ),
    }


def build_markdown(tables: dict, report: dict) -> str:
    b = report["baseline"]["overall_mean_score"]
    i = report["initial_population"]["overall_mean_score"]
    e = report["evolved_population"]["overall_mean_score"]
    imp_b2e = report["improvement"]["baseline_to_evolved"]
    imp_i2e = report["improvement"]["initial_to_evolved"]
    runs = report["repeated_runs"]
    stats = tables["repeated_runs_stats"]

    lines = [
        "# EvoAgent — Phase 8 Full Research Experiment — Analysis",
        "",
        "Generated deterministically from `results/research_result.json` by "
        "`scripts/analyze_research_results.py`.",
        "",
        f"- Experiment id: `{tables['experiment_id']}`",
        f"- Timestamp: `{tables['timestamp']}`",
        f"- Benchmark id: `{tables['benchmark_id']}`",
        "",
        "## Overall mean scores",
        "",
        "| Configuration | Overall mean score |",
        "|---|---:|",
        f"| Manual baseline | {format_score(b)} |",
        f"| Initial population (generation 0) | {format_score(i)} |",
        f"| Evolved population (final generation) | {format_score(e)} |",
        "",
        "| Comparison | Absolute | Relative |",
        "|---|---:|---:|",
        f"| Baseline -> Initial | {format_score(imp_b2e['initial'] - 0)}"
        f" | |",
        f"| Baseline -> Evolved | "
        f"{format_score(imp_b2e['absolute_improvement'])} | "
        f"{format_score(imp_b2e['relative_improvement'])} |",
        f"| Initial -> Evolved | "
        f"{format_score(imp_i2e['absolute_improvement'])} | "
        f"{format_score(imp_i2e['relative_improvement'])} |",
        "",
        "## Per-category mean scores",
        "",
        "| Category | Tasks | Baseline | Initial | Evolved | "
        "Initial->Evolved abs | Initial->Evolved rel |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]

    for row in tables["categories"]:
        rel = (
            format_score(row["initial_to_evolved_relative"])
            if row["initial_to_evolved_relative"] is not None
            else "n/a"
        )
        lines.append(
            f"| {row['category']} | {row['task_count']} | "
            f"{format_score(row['baseline_mean_score'])} | "
            f"{format_score(row['initial_mean_score'])} | "
            f"{format_score(row['evolved_mean_score'])} | "
            f"{format_score(row['initial_to_evolved_absolute'])} | "
            f"{rel} |"
        )

    lines += [
        "",
        "## Repeated-run statistics",
        "",
        f"- Runs: {runs['count']} (seeds {runs['run_seeds']})",
        f"- Evolved best fitness: mean "
        f"{format_score(runs['evolved_best_fitness']['mean'])}, "
        f"stdev {format_score(runs['evolved_best_fitness']['stdev'])}",
        f"- Evolved final fitness: mean "
        f"{format_score(runs['evolved_final_fitness']['mean'])}, "
        f"stdev {format_score(runs['evolved_final_fitness']['stdev'])}",
        f"- Final-generation best per run: "
        f"{stats['final_best_per_run']} "
        f"(mean {format_score(stats['final_best_mean'])}, "
        f"stdev {format_score(stats['final_best_stdev'])})",
        f"- Final-generation average per run: "
        f"{stats['final_average_per_run']} "
        f"(mean {format_score(stats['final_average_mean'])}, "
        f"stdev {format_score(stats['final_average_stdev'])})",
        "",
        "## Fitness progression (best / average per generation per run)",
        "",
        "| Run seed | Generation | Best fitness | Average fitness |",
        "|---|---:|---:|---:|",
    ]

    for run in tables["fitness_progression"]:
        for gen in run["generations"]:
            lines.append(
                f"| {run['run']} | {gen['generation']} | "
                f"{format_score(gen['best_fitness'])} | "
                f"{format_score(gen['average_fitness'])} |"
            )

    lines += [
        "",
        "## LLM execution",
        "",
        f"- Successful calls: {report['metadata']['llm_execution']['successful_calls']}",
        f"- Failed calls: {report['metadata']['llm_execution']['failed_calls']}",
        f"- Retries: {report['metadata']['llm_execution']['retries']}",
        f"- Cache hits: {report['metadata']['llm_execution']['cache_hits']}",
        f"- Cache misses: {report['metadata']['llm_execution']['cache_misses']}",
        f"- Budget used: "
        f"{report['metadata']['llm_execution']['budget_used_calls']}/"
        f"{report['metadata']['llm_execution']['budget_max_calls']}",
        f"- Budget exhausted: "
        f"{report['metadata']['llm_execution']['budget_exhausted']}",
        "",
        "These tables record the observed numbers only; they make no "
        "significance or superiority claim.",
        "",
    ]

    return "\n".join(lines)


def main() -> None:
    report = load_report()
    tables = build_tables(report)
    tables["repeated_runs_stats"] = mean_scores_across_runs(report)

    JSON_OUTPUT.write_text(
        json.dumps(tables, indent=2),
        encoding="utf-8",
    )
    MD_OUTPUT.write_text(
        build_markdown(tables, report),
        encoding="utf-8",
    )

    print(f"Wrote {JSON_OUTPUT}")
    print(f"Wrote {MD_OUTPUT}")


if __name__ == "__main__":
    main()