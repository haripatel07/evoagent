"""Normalize the heterogeneous E0-E16 result artifacts into one read-only view.

The artifacts were written by several generations of experiment drivers, so five
shapes exist in results/final/**:

  * metadata-wrapped      (E0, E1)  -> flat values live under ``metadata``
  * flat arm              (E5-E11, E14, E15, E8, E2, E4, E6, E7, E9, E10)
  * robustness            (E13)     -> no generations, has a ``robustness`` block
  * analysis-only         (E12)     -> no execution statistics at all
  * incomplete            (E16 llama3_2) -> ``failure.json``: real execution
    statistics and a ``partial`` block, but no ``fitness`` block and no
    ``generations``. Its status is ``INCOMPLETE_NOT_COMPLETED``.

Invariant enforced here: every surfaced number is copied from the artifact.
A field that is absent is reported as None (the UI renders "Not recorded");
nothing is ever estimated, averaged-in, or back-filled to complete a chart.
"""
from __future__ import annotations

from typing import Any, Optional

NOT_RECORDED = None


def _first(*values: Any) -> Any:
    for v in values:
        if v is not None:
            return v
    return None


def _scalar_block(block: Any) -> Optional[dict]:
    """Keep only JSON scalars from a nested config-ish mapping (bounded, safe)."""
    if not isinstance(block, dict):
        return None
    out: dict[str, Any] = {}
    for key, value in block.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, list) and all(
            isinstance(item, (str, int, float, bool)) for item in value
        ):
            out[key] = value
    return out or None


def _execution(data: dict) -> tuple[Optional[dict], Optional[dict]]:
    """Return (llm_execution, llm_guardrails) from either flat or metadata form."""
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    return (
        _first(data.get("llm_execution"), meta.get("llm_execution")),
        _first(data.get("llm_guardrails"), meta.get("llm_guardrails")),
    )


def _runs(data: dict) -> list[tuple[str, list[dict]]]:
    """Return (series label, generation dicts) for every recorded run."""
    if isinstance(data.get("generations"), list) and data["generations"]:
        return [("run", data["generations"])]

    progression = data.get("fitness_progression")
    if isinstance(progression, list) and progression:
        first = progression[0]
        if isinstance(first, dict) and "generations" in first:
            # E1: one entry per repeated run, each carrying its own generations.
            series = []
            for index, run in enumerate(progression):
                if not isinstance(run, dict):
                    continue
                seed = run.get("seed")
                label = f"run {index} (seed {seed})" if seed is not None else f"run {index}"
                series.append((label, run.get("generations") or []))
            return series
        if isinstance(first, dict) and "generation" in first:
            # Flat arm results record generations directly.
            return [("run", progression)]

    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    meta_progression = meta.get("fitness_progression")
    if isinstance(meta_progression, list) and meta_progression:
        first = meta_progression[0]
        if isinstance(first, dict) and "generations" in first:
            series = []
            for index, run in enumerate(meta_progression):
                if not isinstance(run, dict):
                    continue
                seed = run.get("seed")
                label = f"run {index} (seed {seed})" if seed is not None else f"run {index}"
                series.append((label, run.get("generations") or []))
            return series
        if isinstance(first, dict) and "generation" in first:
            return [("run", meta_progression)]
    return []


def _progression(runs: list[tuple[str, list[dict]]]) -> list[dict]:
    """Chart-ready series; only fields actually present on a generation survive."""
    series = []
    for label, generations in runs:
        points = []
        for gen in generations:
            if not isinstance(gen, dict):
                continue
            points.append(
                {
                    "generation": gen.get("generation"),
                    "best_fitness": gen.get("best_fitness"),
                    "average_fitness": gen.get("average_fitness"),
                    "diversity": gen.get("diversity"),
                }
            )
        if points:
            series.append({"series": label, "points": points})
    return series


def _diversity(data: dict, runs: list[tuple[str, list[dict]]]) -> Optional[list[dict]]:
    direct = data.get("diversity")
    if isinstance(direct, list) and direct:
        return [row for row in direct if isinstance(row, dict)] or None

    points: list[dict] = []
    for _, generations in runs:
        for gen in generations:
            if isinstance(gen, dict) and gen.get("diversity") is not None:
                points.append(
                    {
                        "generation": gen.get("generation"),
                        "diversity": gen.get("diversity"),
                        "diversity_population_size": gen.get("diversity_population_size"),
                        "preservation_triggered": gen.get("preservation_triggered"),
                        "immigrant_count": gen.get("immigrant_count"),
                    }
                )
    return points or None


def _lineage(data: dict, runs: list[tuple[str, list[dict]]]) -> Optional[dict]:
    direct = data.get("lineage")
    if isinstance(direct, dict) and direct:
        return direct

    # E0/E1 record lineage per generation instead of as a summary block.
    total = 0
    origins: dict[str, int] = {}
    recorded = False
    for _, generations in runs:
        for gen in generations:
            records = gen.get("lineage") if isinstance(gen, dict) else None
            if isinstance(records, list) and records:
                recorded = True
                total += len(records)
                for record in records:
                    if isinstance(record, dict):
                        origin = str(record.get("origin") or "unknown")
                        origins[origin] = origins.get(origin, 0) + 1
    if not recorded:
        return None
    return {"recorded": True, "total_records": total, "origin_counts": origins}


def _fitness(
    data: dict, runs: list[tuple[str, list[dict]]]
) -> tuple[Optional[dict], Optional[dict]]:
    """Return (fitness, fitness_sources); sources name the artifact field used."""
    sources: dict[str, str] = {}

    raw = data.get("fitness")
    if isinstance(raw, dict):
        best = _first(raw.get("best"), raw.get("final_generation_best"))
        if best is not None:
            sources["best"] = "fitness.best"
        final_mean = raw.get("final_generation_mean")
        if final_mean is not None:
            sources["final_generation_mean"] = "fitness.final_generation_mean"
        mean_over_gens = raw.get("mean_over_generations")
        if mean_over_gens is not None:
            sources["mean_over_generations"] = "fitness.mean_over_generations"
        mean = raw.get("mean")
        if mean is not None:
            sources["mean"] = "fitness.mean"
        if sources:
            return {
                "best": best,
                "final_generation_mean": final_mean,
                "mean_over_generations": mean_over_gens,
                "mean": mean,
            }, sources

    if isinstance(raw, (int, float)):
        # E2 records a single scalar for the static genome.
        return {
            "best": raw,
            "final_generation_mean": None,
            "mean_over_generations": None,
            "mean": data.get("overall_mean_score", raw),
        }, {"best": "fitness (scalar)", "mean": "overall_mean_score"}

    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    repeated = data.get("repeated_runs")
    if isinstance(repeated, dict):
        evolved_best = (repeated.get("evolved_best_fitness") or {}).get("mean")
        evolved_population = data.get("evolved_population")
        evolved_mean = (
            evolved_population.get("overall_mean_score")
            if isinstance(evolved_population, dict)
            else None
        )
        if evolved_best is not None:
            sources["best"] = "repeated_runs.evolved_best_fitness.mean (3 seeds)"
        if evolved_mean is not None:
            sources["final_generation_mean"] = "evolved_population.overall_mean_score"
        if sources:
            return {
                "best": evolved_best,
                "final_generation_mean": evolved_mean,
                "mean_over_generations": None,
                "mean": None,
            }, sources

    robustness = data.get("robustness")
    if isinstance(robustness, dict) and robustness.get("mean") is not None:
        return {
            "best": None,
            "final_generation_mean": None,
            "mean_over_generations": None,
            "mean": robustness.get("mean"),
        }, {"mean": "robustness.mean"}

    # Last resort: derive from the final recorded generation (no arithmetic beyond
    # reading the last row, never a recomputation across generations).
    for _, generations in reversed(runs):
        if generations and isinstance(generations[-1], dict):
            last = generations[-1]
            best = last.get("best_fitness")
            final_mean = last.get("average_fitness")
            if best is not None:
                sources["best"] = "generations[-1].best_fitness"
            if final_mean is not None:
                sources["final_generation_mean"] = "generations[-1].average_fitness"
            if sources:
                return {
                    "best": best,
                    "final_generation_mean": final_mean,
                    "mean_over_generations": None,
                    "mean": None,
                }, sources

    if meta.get("fitness_progression") is not None and not runs:
        return None, None
    return None, None


def _calls(data: dict) -> Optional[dict]:
    execution, guardrails = _execution(data)
    if not isinstance(execution, dict):
        if data.get("analysis_only"):
            return {
                "used": data.get("provider_calls_made_by_e12"),
                "max": data.get("provider_calls_made_by_e12"),
                "successful": None,
                "failed": None,
                "retries": None,
                "cache_hits": None,
                "cache_misses": None,
                "budget_exhausted": None,
                "analysis_only": True,
            }
        return None
    return {
        "used": execution.get("budget_used_calls"),
        "max": _first(execution.get("budget_max_calls"), (guardrails or {}).get("max_calls")),
        "successful": execution.get("successful_calls"),
        "failed": execution.get("failed_calls"),
        "retries": execution.get("retries"),
        "cache_hits": execution.get("cache_hits"),
        "cache_misses": execution.get("cache_misses"),
        "budget_exhausted": execution.get("budget_exhausted"),
        "analysis_only": False,
    }


def _authorization(data: dict) -> Optional[dict]:
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    record = _first(data.get("authorization"), meta.get("authorization"))
    if not isinstance(record, dict):
        return None
    return {
        "granted": record.get("granted"),
        "batch": record.get("batch"),
        "session_date": record.get("session_date"),
        "requirement": record.get("requirement"),
        "research_question": record.get("research_question"),
        "confirmation_string": record.get("confirmation_string"),
        "batch_ceiling": record.get("batch_ceiling"),
    }


def _configuration(data: dict) -> tuple[Optional[dict], Optional[dict]]:
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    configuration = _first(data.get("configuration"), meta.get("configuration"))
    sheet = data.get("sheet") if isinstance(data.get("sheet"), dict) else None
    return _scalar_block(configuration), _scalar_block(sheet)


def _populations(data: dict) -> Optional[dict]:
    """E1-style baseline / initial / evolved population means, when recorded."""
    out = {}
    for key, label in (
        ("baseline", "baseline"),
        ("initial_population", "initial"),
        ("evolved_population", "evolved"),
    ):
        block = data.get(key)
        if isinstance(block, dict) and block.get("overall_mean_score") is not None:
            out[label] = {
                "overall_mean_score": block.get("overall_mean_score"),
                "generation": block.get("generation"),
                "label": block.get("label"),
            }
    return out or None


def _comparison_group(experiment: str, analysis_only: bool) -> str:
    if analysis_only:
        return "analysis_only"
    return {
        "E0": "calibration",
        "E2": "static_reference",
        "E4": "random_search",
        "E13": "robustness",
    }.get(experiment, "evolution")


def normalize(artifact_id: str, artifact_path: str, data: Any) -> Optional[dict]:
    """Build the read-only experiment view for one result artifact."""
    if not isinstance(data, dict):
        return None

    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    experiment = str(_first(data.get("experiment"), meta.get("experiment"), "UNKNOWN"))
    analysis_only = bool(data.get("analysis_only"))
    runs = _runs(data)
    fitness, fitness_sources = _fitness(data, runs)
    configuration, sheet = _configuration(data)
    execution, _ = _execution(data)

    provider = meta.get("provider") if isinstance(meta.get("provider"), dict) else {}
    model = _first(
        (configuration or {}).get("model"),
        (sheet or {}).get("model"),
        data.get("model"),
        provider.get("model"),
    )
    endpoint = _first(
        (configuration or {}).get("endpoint"),
        data.get("endpoint"),
        provider.get("base_url"),
    )

    task_ids = _first(
        (configuration or {}).get("task_ids"),
        (sheet or {}).get("task_ids"),
    )
    task_count = _first(
        (configuration or {}).get("task_count"),
        (sheet or {}).get("task_count"),
        len(task_ids) if isinstance(task_ids, list) else None,
    )
    protocol = data.get("protocol") if isinstance(data.get("protocol"), dict) else None
    task_set = _first(
        (configuration or {}).get("task_set"),
        (sheet or {}).get("task_set"),
        (protocol or {}).get("task_set"),
        _task_set_from_ids(task_ids),
        _task_set_from_count(task_count),
    )

    limitations = data.get("limitations") if isinstance(data.get("limitations"), list) else None
    notes = data.get("notes") if isinstance(data.get("notes"), list) else None
    # An attempt that never completed writes no fitness block; it records the
    # generations it did finish under `partial`. Surfaced separately so the UI
    # can show what happened without ever presenting it as a completed result.
    partial = data.get("partial") if isinstance(data.get("partial"), dict) else None

    return {
        "id": artifact_id,
        "artifact_path": artifact_path,
        "experiment": experiment,
        "display_label": _first(data.get("arm_label"), data.get("arm_id")) or experiment,
        "arm_id": data.get("arm_id"),
        "batch": _first(data.get("batch"), meta.get("batch"), data.get("authorization_batch")),
        "status": str(_first(data.get("status"), meta.get("status"), "UNKNOWN")),
        "experiment_id": _first(data.get("experiment_id"), meta.get("experiment_id")),
        # `recorded_at` is what an incomplete artifact stamps itself with; a
        # completed one carries `timestamp`. Both mean "when this artifact was
        # written"; neither is ever synthesized.
        "timestamp": _first(data.get("timestamp"), meta.get("timestamp"), data.get("recorded_at")),
        "analysis_only": analysis_only,
        "model": model,
        "endpoint": endpoint,
        "task_set": task_set,
        "task_count": task_count,
        "task_ids": task_ids if isinstance(task_ids, list) else None,
        "benchmark_path": _first(
            (configuration or {}).get("benchmark_path"),
            (sheet or {}).get("benchmark_path"),
            (data.get("benchmark") or {}).get("benchmark_path")
            if isinstance(data.get("benchmark"), dict)
            else None,
            meta.get("configuration", {}).get("benchmark_path")
            if isinstance(meta.get("configuration"), dict)
            else None,
        ),
        "population": _first(
            (configuration or {}).get("population"),
            (configuration or {}).get("population_size"),
            (sheet or {}).get("population"),
        ),
        "generations": _first(
            (configuration or {}).get("generations"),
            (sheet or {}).get("generations"),
        ),
        "seed": _first((configuration or {}).get("seed"), (sheet or {}).get("seed")),
        "tournament_size": _first(
            (configuration or {}).get("tournament_size"), (sheet or {}).get("tournament_size")
        ),
        "mutation_rate": _first(
            (configuration or {}).get("mutation_rate"), (sheet or {}).get("mutation_rate")
        ),
        "elite_count": _first(
            (configuration or {}).get("elite_count"), (sheet or {}).get("elite_count")
        ),
        "crossover": _first((configuration or {}).get("crossover"), (sheet or {}).get("crossover")),
        "diversity_preservation": _first(
            (configuration or {}).get("diversity_preservation"),
            (sheet or {}).get("diversity_preservation"),
        ),
        "frozen_genes": _first(
            (configuration or {}).get("frozen_genes"), (sheet or {}).get("frozen_genes")
        ),
        "configuration": configuration,
        "populations": _populations(data),
        "fitness": fitness,
        "fitness_sources": fitness_sources,
        "partial": partial,
        "progression": _progression(runs),
        "diversity": _diversity(data, runs),
        "lineage": _lineage(data, runs),
        "calls": _calls(data),
        "latency": (execution or {}).get("latency")
        if isinstance(execution, dict)
        else None,
        "tokens": (execution or {}).get("tokens") if isinstance(execution, dict) else None,
        "authorization": _authorization(data),
        "robustness": data.get("robustness") if isinstance(data.get("robustness"), dict) else None,
        "llm_guided_mutation": data.get("llm_guided_mutation")
        if isinstance(data.get("llm_guided_mutation"), dict)
        else None,
        "per_category": data.get("per_category")
        if isinstance(data.get("per_category"), dict)
        else None,
        "comparison_group": _comparison_group(experiment, analysis_only),
        "notes": notes,
        "limitations": limitations,
    }


def _task_set_from_ids(task_ids: Any) -> Optional[str]:
    if not isinstance(task_ids, list) or not task_ids:
        return None
    return _task_set_from_count(len(task_ids))


def _task_set_from_count(task_count: Any) -> Optional[str]:
    if not isinstance(task_count, int):
        return None
    if task_count >= 18:
        return "T18"
    if task_count == 6:
        return "T6"
    return None
