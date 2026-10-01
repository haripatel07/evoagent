"""
Batch B2 baselines: E2 (static baseline) and E4 (random search).

Both experiments reuse E1's execution path — ``executor.execute`` per task,
``Evaluator`` for scores, ``FitnessCalculator`` for fitness, the same T18
benchmark, the same provider/model, the same telemetry
(``LLMExecutor.execution_stats``) and the same budget semantics
(``build_llm_guardrails`` + ``validate_execution_stats``) — so the arms are
comparable to each other and to E1 without ever touching E1's artifacts.

Crash safety is part of the contract, not an afterthought:

* ``config.json`` is persisted atomically **before** any provider call;
* ``state.json`` is updated atomically at every phase transition;
* ``result.json`` is written only after ``validate_execution_stats`` passes,
  so an incomplete run can never be marked COMPLETED;
* ``failure.json`` records the phase, the real call counters, and whatever
  partial results exist, so a crash reports honestly instead of silently;
* every run refuses to overwrite an existing ``result.json`` and refuses any
  path that is not isolated from E1.

Driver scripts hold the authorization gate; this module holds the mechanics.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.genome import AgentGenome
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.individual import Individual
from evoagent.evolution.result import IndividualEvaluation
from evoagent.experiments.random_search import run_random_search
from evoagent.experiments.research import (
    BaselineConfig,
    benchmark_identifier,
)
from evoagent.experiments.research_metrics import (
    aggregate_per_category,
    overall_mean,
)
from evoagent.experiments.runner_support import (
    build_llm_guardrails,
    probe_provider,
    validate_execution_stats,
)
from evoagent.llm.config import LLMExecutionConfig

TASK_COUNT = 18
E2_STATIC_POPULATION = 1
E4_RANDOM_SEARCH_K = 12
E2_MAX_CALLS = 21
E4_MAX_CALLS = 219
COMBINED_B2_MAX_CALLS = E2_MAX_CALLS + E4_MAX_CALLS

# E1/E0 output directories are read-only for B2: nothing here may write
# inside them, and the guard below fails closed if asked to.
PROTECTED_OUTPUT_DIRS = (
    "results/final/e1_research_fresh",
    "results/final/e1_research",
    "results/final/e1_partial_2026-09-22",
    "results/final/e0_calibration",
)

E1_CACHE_NAMES = {
    "e1_cache.json",
    "e1_cache_seed_42.json",
    "e1_cache_seed_43.json",
    "e1_cache_seed_44.json",
    "e1_cache_baseline.json",
}

STATIC_GENE_VALUES = {
    "planning_strategy": "direct",
    "reasoning_strategy": "concise",
    "verification_strategy": "none",
    "temperature": 0.0,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_write_json(path: Path, payload: dict) -> None:
    """
    Write JSON atomically (temp file + ``os.replace``) so a crash mid-write
    can never leave a truncated record behind.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")

    with temp_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())

    os.replace(temp_path, path)


def md5_file(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class RunPaths:
    """Everything a single B2 experiment is allowed to write."""

    output_dir: Path
    cache_path: Path
    config_path: Path
    state_path: Path
    result_path: Path
    failure_path: Path
    resume_path: Path

    @classmethod
    def build(cls, output_dir: Path, cache_name: str) -> "RunPaths":
        return cls(
            output_dir=output_dir,
            cache_path=output_dir / cache_name,
            config_path=output_dir / "config.json",
            state_path=output_dir / "state.json",
            result_path=output_dir / "result.json",
            failure_path=output_dir / "failure.json",
            resume_path=output_dir / "resume.json",
        )


def assert_isolated_paths(
    paths: RunPaths,
    *,
    root: Path,
    protected_dirs: tuple[str, ...] = PROTECTED_OUTPUT_DIRS,
) -> None:
    """
    Fail closed unless the run writes only inside its own output directory
    and never inside an E0/E1 directory, and never reuses an E1 cache name.
    """

    output_dir = paths.output_dir.resolve()
    root = root.resolve()

    for relative in protected_dirs:
        protected = (root / relative).resolve()
        if output_dir == protected or protected in output_dir.parents:
            raise RuntimeError(
                f"Output directory {output_dir} is inside the protected "
                f"directory {protected}; refusing to run."
            )

    if paths.cache_path.name in E1_CACHE_NAMES:
        raise RuntimeError(
            f"E1 cache name {paths.cache_path.name!r} is never reused by B2."
        )

    if paths.cache_path.resolve().parent != output_dir:
        raise RuntimeError(
            "Cache must be a fresh isolated file inside the experiment's "
            f"own output directory; got {paths.cache_path}."
        )

    if paths.result_path.parent != output_dir:
        raise RuntimeError(
            "result.json must live inside the experiment's own output "
            f"directory; got {paths.result_path}."
        )


def refuse_if_result_exists(paths: RunPaths) -> None:
    """Never overwrite a completed artifact."""

    if paths.result_path.exists():
        raise FileExistsError(
            f"{paths.result_path} already exists; refusing to overwrite a "
            "completed result. Use a fresh output directory instead."
        )


@dataclass(frozen=True)
class PriorAttempt:
    """
    Exact accounting of a failed earlier attempt, read from its
    ``failure.json`` — never typed by hand.

    Every resume pre-charges these counters so a new process can never
    reset the study budget.
    """

    experiment: str
    successful_calls: int
    failed_calls: int
    budget_used_calls: int
    budget_max_calls: int
    cache_entries: int
    phase: str
    recorded_at: str
    payload: dict

    @property
    def budget_remaining(self) -> int:
        return self.budget_max_calls - self.budget_used_calls

    @classmethod
    def from_failure(
        cls,
        payload: dict,
        *,
        experiment: str,
        expected_max: int,
        cache_entries: int,
    ) -> "PriorAttempt":
        """Validate a ``failure.json`` payload and adopt its counters."""

        if payload.get("status") != "INCOMPLETE_NOT_COMPLETED":
            raise RuntimeError(
                "Resume requires an honest incomplete record; got status "
                f"{payload.get('status')!r}."
            )
        if payload.get("experiment") != experiment:
            raise RuntimeError(
                f"Prior attempt is for {payload.get('experiment')!r}, "
                f"expected {experiment!r}."
            )
        if payload.get("result_written"):
            raise RuntimeError(
                "Prior attempt claims a written result; a completed "
                "experiment is never resumed."
            )

        stats = payload.get("llm_execution") or {}
        successful = int(stats.get("successful_calls", -1))
        failed = int(stats.get("failed_calls", -1))
        used = int(stats.get("budget_used_calls", -1))
        maximum = int(stats.get("budget_max_calls", -1))

        if failed < 1:
            raise RuntimeError(
                "Resume is only valid for an attempt that recorded at "
                f"least one failed provider call; got failed_calls={failed}."
            )
        if used != successful + failed:
            raise RuntimeError(
                "Budget invariant violated in the prior attempt: "
                f"budget_used ({used}) != successful ({successful}) + "
                f"failed ({failed})."
            )
        if maximum != expected_max:
            raise RuntimeError(
                f"Prior attempt ceiling {maximum} != authorized {expected_max}; "
                "the budget ceiling never changes."
            )
        if used >= maximum:
            raise RuntimeError(
                f"Prior attempt already consumed the ceiling ({used}/"
                f"{maximum}); no remaining budget to resume with."
            )
        if cache_entries != successful:
            raise RuntimeError(
                "Preserved cache does not match the prior attempt's "
                f"successful calls ({cache_entries} != {successful}); "
                "resuming could silently re-run or skip work."
            )

        return cls(
            experiment=experiment,
            successful_calls=successful,
            failed_calls=failed,
            budget_used_calls=used,
            budget_max_calls=maximum,
            cache_entries=cache_entries,
            phase=str(payload.get("phase", "")),
            recorded_at=str(payload.get("recorded_at", "")),
            payload=payload,
        )


def load_prior_attempt(
    paths: RunPaths,
    *,
    experiment: str,
    expected_max: int,
) -> PriorAttempt:
    """
    Read the prior failed attempt from disk for a resume.

    Requires: no ``result.json``, a ``failure.json``, an original
    ``config.json`` (never rewritten) and a preserved cache whose entry
    count equals the attempt's successful calls.
    """

    refuse_if_result_exists(paths)

    if not paths.failure_path.exists():
        raise RuntimeError(
            "Resume requires an existing failure.json to adopt; none found "
            f"at {paths.failure_path}."
        )
    if not paths.config_path.exists():
        raise RuntimeError(
            "Resume requires the original config.json from the failed "
            f"attempt; none found at {paths.config_path}."
        )

    payload = json.loads(paths.failure_path.read_text(encoding="utf-8"))

    cache_entries = 0
    if paths.cache_path.exists():
        cache_entries = len(
            json.loads(paths.cache_path.read_text(encoding="utf-8"))
        )

    return PriorAttempt.from_failure(
        payload,
        experiment=experiment,
        expected_max=expected_max,
        cache_entries=cache_entries,
    )


def assert_resume_config_matches(
    config_payload: dict,
    *,
    sheet: dict,
    guardrails: LLMExecutionConfig,
) -> None:
    """
    Fail closed unless the persisted attempt-1 config still describes the
    run that is being resumed (same model, ceiling, seed, K and cache).
    """

    if config_payload.get("status") != "PREPARED_NOT_EXECUTED":
        raise RuntimeError(
            "Original config must be the untouched pre-execution record; "
            f"got status {config_payload.get('status')!r}."
        )

    stored_guardrails = config_payload.get("llm_guardrails") or {}
    for key in ("max_calls", "cache_path", "max_retries", "timeout_seconds"):
        if stored_guardrails.get(key) != getattr(guardrails, key):
            raise RuntimeError(
                f"Resume guardrail mismatch on {key}: stored "
                f"{stored_guardrails.get(key)!r} != current "
                f"{getattr(guardrails, key)!r}."
            )

    stored_sheet = config_payload.get("sheet") or {}
    for key in ("experiment", "seed", "k", "task_count", "model"):
        if key in sheet and stored_sheet.get(key) != sheet.get(key):
            raise RuntimeError(
                f"Resume sheet mismatch on {key}: stored "
                f"{stored_sheet.get(key)!r} != current {sheet.get(key)!r}."
            )


def _persist_resume(
    paths: RunPaths,
    *,
    sheet: dict,
    authorization: dict,
    guardrails: LLMExecutionConfig,
    prior: PriorAttempt,
    attempt: int,
) -> dict:
    """Record the resume authorization; ``config.json`` is never rewritten."""

    payload = {
        "experiment": prior.experiment,
        "status": "RESUME_AUTHORIZED",
        "attempt": attempt,
        "persisted_at": _now(),
        "sheet": sheet,
        "authorization": authorization,
        "llm_guardrails": guardrails.model_dump(),
        "prior_attempt": {
            "record": str(paths.failure_path),
            "phase": prior.phase,
            "recorded_at": prior.recorded_at,
            "successful_calls": prior.successful_calls,
            "failed_calls": prior.failed_calls,
            "budget_used_calls": prior.budget_used_calls,
            "budget_max_calls": prior.budget_max_calls,
            "budget_remaining_before_resume": prior.budget_remaining,
            "cache_entries_preserved": prior.cache_entries,
        },
        "config_path": str(paths.config_path),
        "config_unchanged": True,
        "failure_record_preserved": True,
        "note": (
            "Attempt 1's config.json and failure.json are preserved "
            "verbatim; this resume pre-charges the prior counters so the "
            "original ceiling is never reset."
        ),
    }
    atomic_write_json(paths.resume_path, payload)
    return payload


def build_e2_guardrails(cache_path: str) -> LLMExecutionConfig:
    """E2: one static genome × 18 tasks + probe + retry headroom."""

    return build_llm_guardrails(
        TASK_COUNT,
        E2_STATIC_POPULATION,
        1,
        cache_path=cache_path,
    )


def build_e4_guardrails(
    cache_path: str,
    *,
    k: int = E4_RANDOM_SEARCH_K,
) -> LLMExecutionConfig:
    """E4: K sampled genomes × 18 tasks + probe + retry headroom."""

    return build_llm_guardrails(
        TASK_COUNT,
        k,
        1,
        cache_path=cache_path,
    )


def static_baseline_genome(model: str) -> AgentGenome:
    """
    The fixed E2 genome: planning=direct, reasoning=concise,
    verification=none, temperature=0.0 — the same manual-baseline genome
    definition used by E1's shared-control arm.
    """

    genome = BaselineConfig().to_genome(model=model)

    for field, expected in STATIC_GENE_VALUES.items():
        actual = getattr(genome, field)
        if actual != expected:
            raise RuntimeError(
                f"Static genome field {field} is {actual!r}, expected "
                f"{expected!r}; refusing to run a different configuration."
            )

    return genome


def evaluate_genome(
    executor: AgentExecutor,
    individual: Individual,
    tasks: list[BenchmarkTask],
    *,
    on_task: Callable[[int, float], None] | None = None,
) -> list:
    """
    Evaluate one genome against every task in benchmark order.

    The same execution path E1 uses to evaluate a genome
    (``executor.execute`` per task, then ``Evaluator.evaluate``), plus an
    optional progress hook so a crash can report partial results honestly.
    """

    evaluator = Evaluator()
    task_results = []

    for index, task in enumerate(tasks):
        execution = executor.execute(
            agent_id=individual.id,
            genome=individual.genome,
            task=task,
        )
        evaluation = evaluator.evaluate(
            execution_result=execution,
            task=task,
        )
        task_results.append(evaluation)

        if on_task is not None:
            on_task(index + 1, evaluation.score)

    return task_results


def _executor_stats(executor: AgentExecutor) -> dict:
    if hasattr(executor, "execution_stats"):
        return executor.execution_stats()
    return {}


def _write_state(paths: RunPaths, phase: str, **extra) -> None:
    payload = {
        "phase": phase,
        "status": "COMPLETED" if phase == "completed" else "IN_PROGRESS",
        "updated_at": _now(),
    }
    payload.update(extra)
    atomic_write_json(paths.state_path, payload)


def _persist_config(
    paths: RunPaths,
    *,
    sheet: dict,
    authorization: dict,
    guardrails: LLMExecutionConfig,
    benchmark: dict,
    payload_extra: dict,
) -> dict:
    """Persist config **before** any provider call, then mark the phase."""

    refuse_if_result_exists(paths)

    if paths.cache_path.name in E1_CACHE_NAMES:
        raise RuntimeError(
            f"E1 cache name {paths.cache_path.name!r} is never reused by B2."
        )

    payload = {
        "status": "PREPARED_NOT_EXECUTED",
        "phase": "config_persisted",
        "persisted_at": _now(),
        "sheet": sheet,
        "authorization": authorization,
        "llm_guardrails": guardrails.model_dump(),
        "benchmark": benchmark,
        **payload_extra,
    }
    atomic_write_json(paths.config_path, payload)
    _write_state(paths, "config_persisted", experiment=payload_extra.get("experiment"))
    return payload


def _record_failure(
    paths: RunPaths,
    *,
    experiment: str,
    phase: str,
    error: BaseException,
    stats: dict,
    partial: dict,
    prior_attempt: dict | None = None,
) -> None:
    """Persist an honest incomplete record; ``result.json`` is never touched."""

    payload = {
        "experiment": experiment,
        "status": "INCOMPLETE_NOT_COMPLETED",
        "phase": phase,
        "error_type": type(error).__name__,
        "error": str(error),
        "recorded_at": _now(),
        "llm_execution": stats,
        "partial": partial,
        "result_written": paths.result_path.exists(),
        "cache_path": str(paths.cache_path),
        "note": (
            "Execution did not complete cleanly. This attempt never wrote "
            "result.json, the experiment is never marked COMPLETED, and the "
            "recorded call counters are the actual in-process counters at "
            "the moment of failure."
        ),
    }
    if prior_attempt is not None:
        # A failed resume never destroys the earlier attempt's record: the
        # whole prior failure payload is carried inside this one.
        payload["prior_attempt"] = prior_attempt
        payload["resume_attempt_failed"] = True
        payload["note"] += (
            " This is a failed resume: 'prior_attempt' carries the complete "
            "attempt-1 record unchanged."
        )
    atomic_write_json(paths.failure_path, payload)
    _write_state(
        paths,
        "failed",
        experiment=experiment,
        failure_phase=phase,
        error_type=type(error).__name__,
    )


def _probe(executor, sheet: dict, model: str, tasks: list[BenchmarkTask]) -> None:
    if not isinstance(executor, LLMExecutor):
        return
    population = PopulationFactory(
        seed=int(sheet["seed"]),
        model=model,
        temperature_min=float(sheet["temperature_min"]),
        temperature_max=float(sheet["temperature_max"]),
    ).create(size=1)
    probe_provider(executor, population, tasks, error_type=RuntimeError)


def _combined_study_stats(stats: dict, prior: PriorAttempt) -> dict:
    """
    Merge the prior attempt's counters with this run's counters for
    reporting. Integer counters are exact (both attempts recorded them);
    latency and token aggregates are **never merged** because attempt-1
    percentiles cannot be recomputed from its aggregate — they stay in
    the per-attempt blocks.
    """

    if not stats.get("prior_usage_seeded"):
        raise RuntimeError(
            "Resume stats were not taken from a seeded executor; combined "
            "accounting would risk a budget reset."
        )

    prior_stats = prior.payload.get("llm_execution") or {}
    combined = dict(stats)

    # stats already include the pre-charged prior for successful/budget.
    combined["failed_calls"] = prior.failed_calls + int(
        stats.get("failed_calls", 0)
    )
    combined["historical_failed_calls"] = prior.failed_calls
    combined["this_run_failed_calls"] = int(stats.get("failed_calls", 0))
    combined["cache_hits"] = int(stats.get("cache_hits", 0)) + int(
        prior_stats.get("cache_hits", 0)
    )
    combined["cache_misses"] = int(stats.get("cache_misses", 0)) + int(
        prior_stats.get("cache_misses", 0)
    )
    combined["retries"] = int(stats.get("retries", 0)) + int(
        prior_stats.get("retries", 0)
    )

    prior_events = [
        {**event, "attempt": 1}
        for event in (prior_stats.get("failure_events") or [])
    ]
    this_events = [
        {**event, "attempt": 2}
        for event in (stats.get("failure_events") or [])
    ]
    combined["failure_events"] = prior_events + this_events

    combined["latency_scope"] = "attempt_2_only"
    combined["tokens_scope"] = "attempt_2_only"
    combined["attempt_1_latency"] = prior_stats.get("latency")
    combined["attempt_1_tokens"] = prior_stats.get("tokens")

    combined["prior_budget_used_calls"] = prior.budget_used_calls
    combined["budget_max_calls"] = prior.budget_max_calls
    combined["budget_used_calls"] = int(stats["budget_used_calls"])
    combined["budget_remaining"] = max(
        0, prior.budget_max_calls - int(stats["budget_used_calls"])
    )
    combined["budget_exhausted"] = (
        int(stats["budget_used_calls"]) >= prior.budget_max_calls
    )

    if combined["budget_used_calls"] != (
        combined["successful_calls"] + combined["failed_calls"]
    ):
        raise RuntimeError(
            "Combined accounting invariant violated: budget_used "
            f"({combined['budget_used_calls']}) != successful "
            f"({combined['successful_calls']}) + failed "
            f"({combined['failed_calls']})."
        )
    if combined["budget_used_calls"] > prior.budget_max_calls:
        raise RuntimeError(
            "Combined usage exceeds the original ceiling; the budget was "
            "never allowed to be reset or extended."
        )

    return combined


def run_e2_static(
    *,
    paths: RunPaths,
    executor: AgentExecutor,
    model: str,
    tasks: list[BenchmarkTask],
    sheet: dict,
    authorization: dict,
    benchmark_path: str,
    root: Path,
) -> dict:
    """
    Execute E2: evaluate the fixed static genome over T18 and persist a
    validated ``result.json``. Any failure records ``failure.json`` and
    re-raises without writing ``result.json``.
    """

    experiment = "E2"
    partial: dict = {"evaluated_tasks": 0, "scores_so_far": []}
    phase = "config"
    guardrails = build_e2_guardrails(str(paths.cache_path))

    try:
        _persist_config(
            paths,
            sheet=sheet,
            authorization=authorization,
            guardrails=guardrails,
            benchmark=benchmark_identifier(benchmark_path),
            payload_extra={
                "experiment": experiment,
                "genome": static_baseline_genome(model).model_dump(),
            },
        )
        assert_isolated_paths(paths, root=root)

        individual = Individual(
            id="static_baseline_e2",
            genome=static_baseline_genome(model),
        )

        phase = "probe"
        _probe(executor, sheet, model, tasks)
        _write_state(paths, "probe_completed", experiment=experiment)

        phase = "evaluation"
        _write_state(paths, "evaluation_started", experiment=experiment)

        def _on_task(done: int, score: float) -> None:
            partial["evaluated_tasks"] = done
            partial["scores_so_far"].append(score)
            if done % 6 == 0:
                _write_state(
                    paths,
                    "evaluation_in_progress",
                    experiment=experiment,
                    evaluated_tasks=done,
                )

        task_results = evaluate_genome(
            executor, individual, tasks, on_task=_on_task
        )
        partial["evaluated_tasks"] = len(task_results)

        phase = "validation"
        stats = _executor_stats(executor)
        validate_execution_stats(stats, error_type=RuntimeError)

        if len(task_results) != len(tasks):
            raise RuntimeError(
                f"E2 evaluated {len(task_results)} of {len(tasks)} tasks; "
                "an incomplete evaluation is never written as a result."
            )

        evaluation = IndividualEvaluation(
            individual_id=individual.id,
            task_results=task_results,
        )
        fitness = FitnessCalculator().calculate(task_results)
        mean_score = overall_mean(tasks, [evaluation])
        per_category = aggregate_per_category(tasks, [evaluation])

        phase = "finalize"
        report = {
            "experiment": experiment,
            "batch": "B2",
            "status": "COMPLETED",
            "experiment_id": str(uuid.uuid4()),
            "timestamp": _now(),
            "authorization": authorization,
            "sheet": sheet,
            "benchmark": benchmark_identifier(benchmark_path),
            "configuration": {
                "model": model,
                "endpoint_policy": "local_ollama_only_loopback",
                "task_count": len(tasks),
                "task_ids": [task.id for task in tasks],
                "seed": sheet["seed"],
                "generations": 1,
                "static_genome": individual.genome.model_dump(),
                "mutation": "none (no evolution step exists)",
                "crossover": False,
                "diversity_recording": False,
                "diversity_preservation": False,
                "timeout_seconds": sheet["timeout_seconds"],
                "max_retries": sheet["max_retries"],
                "cache": "ON (fresh isolated file, never E1's)",
                "cache_path": str(paths.cache_path),
            },
            "genome": individual.genome.model_dump(),
            "fitness": fitness,
            "overall_mean_score": mean_score,
            "per_category": per_category,
            "llm_guardrails": guardrails.model_dump(),
            "llm_execution": stats,
            "cost_convention": {
                "provider_monetary_cost": "not_applicable_local_ollama",
                "local_execution_cost": "not_measured",
            },
            "notes": [
                "E2 is a static-baseline measurement (BASE-1): one fixed "
                "genome, no evolution, no selection, no mutation, no "
                "crossover, no diversity preservation.",
                "Descriptive scores only; no RQ-1 conclusion is claimed.",
                "Never compared against historical mock data.",
            ],
        }
        atomic_write_json(paths.result_path, report)
        _write_state(paths, "completed", experiment=experiment)
        return report

    except BaseException as error:
        _record_failure(
            paths,
            experiment=experiment,
            phase=phase,
            error=error,
            stats=_executor_stats(executor),
            partial=partial,
        )
        raise


def run_e4_random_search(
    *,
    paths: RunPaths,
    executor: AgentExecutor,
    model: str,
    tasks: list[BenchmarkTask],
    sheet: dict,
    authorization: dict,
    benchmark_path: str,
    root: Path,
    k: int = E4_RANDOM_SEARCH_K,
    resume_authorization: dict | None = None,
) -> dict:
    """
    Execute E4: sample K genomes with the same factory/evaluator/fitness
    path as E1 and persist a validated ``result.json``.

    When ``resume_authorization`` is given this is a **resume of a failed
    prior attempt**: the original ``config.json`` and ``failure.json`` are
    preserved, the prior counters are read from disk and pre-charged on the
    executor (so the original ceiling is never reset), and the preserved
    cache makes only the missing work billable.
    """

    experiment = "E4"
    partial: dict = {"sampled_count": 0, "fitness_scores": []}
    phase = "config"
    guardrails = build_e4_guardrails(str(paths.cache_path), k=k)
    prior: PriorAttempt | None = None

    try:
        if resume_authorization is None:
            _persist_config(
                paths,
                sheet=sheet,
                authorization=authorization,
                guardrails=guardrails,
                benchmark=benchmark_identifier(benchmark_path),
                payload_extra={"experiment": experiment, "k": k},
            )
        else:
            phase = "resume_preparation"
            prior = load_prior_attempt(
                paths, experiment=experiment, expected_max=guardrails.max_calls
            )
            config_payload = json.loads(
                paths.config_path.read_text(encoding="utf-8")
            )
            assert_resume_config_matches(
                config_payload, sheet=sheet, guardrails=guardrails
            )
            _persist_resume(
                paths,
                sheet=sheet,
                authorization=resume_authorization,
                guardrails=guardrails,
                prior=prior,
                attempt=2,
            )
            if not isinstance(executor, LLMExecutor):
                raise RuntimeError(
                    "Resume requires the real LLMExecutor so the prior "
                    "attempt's usage can be pre-charged before any call."
                )
            executor.seed_prior_usage(
                prior_successful_calls=prior.successful_calls,
                prior_failed_calls=prior.failed_calls,
                prior_budget_used=prior.budget_used_calls,
                accounting_reserve_calls=0,
                reason=(
                    f"{experiment} resume: exact prior usage from "
                    "failure.json pre-charged so the original ceiling is "
                    "never reset."
                ),
            )
            _write_state(
                paths,
                "resume_prepared",
                experiment=experiment,
                attempt=2,
                prior_budget_used=prior.budget_used_calls,
                prior_budget_remaining=prior.budget_remaining,
            )

        assert_isolated_paths(paths, root=root)

        phase = "probe"
        _probe(executor, sheet, model, tasks)
        _write_state(paths, "probe_completed", experiment=experiment)

        phase = "evaluation"
        _write_state(paths, "evaluation_started", experiment=experiment, k=k)

        def _on_evaluated(individual: Individual, fitness: float) -> None:
            partial["sampled_count"] += 1
            partial["fitness_scores"].append(fitness)
            _write_state(
                paths,
                "evaluation_in_progress",
                experiment=experiment,
                sampled_count=partial["sampled_count"],
                k=k,
            )

        result = run_random_search(
            population_size=k,
            generations=1,
            benchmark_path=benchmark_path,
            seed=int(sheet["seed"]),
            executor=executor,
            model=model,
            temperature_min=float(sheet["temperature_min"]),
            temperature_max=float(sheet["temperature_max"]),
            on_evaluated=_on_evaluated,
        )

        phase = "validation"
        stats = _executor_stats(executor)
        # A seeded (resume) executor reports this-run failures in
        # ``failed_calls`` and the prior failure in ``historical_failed_calls``,
        # so validating ``stats`` still rejects any *new* provider failure.
        validate_execution_stats(stats, error_type=RuntimeError)
        combined = _combined_study_stats(stats, prior) if prior else None

        if result.k != k or len(result.sampled_individuals) != k:
            raise RuntimeError(
                f"E4 sampled {len(result.sampled_individuals)} genomes, "
                f"expected K={k}; an incomplete run is never a result."
            )

        evaluations = result.evaluations or []
        if len(evaluations) != k:
            raise RuntimeError(
                f"E4 recorded {len(evaluations)} evaluations, expected {k}."
            )

        per_category = aggregate_per_category(tasks, evaluations)
        mean_overall = overall_mean(tasks, evaluations)

        phase = "finalize"
        report = {
            "experiment": experiment,
            "batch": "B2",
            "status": "COMPLETED",
            "experiment_id": str(uuid.uuid4()),
            "timestamp": _now(),
            "authorization": authorization,
            "sheet": sheet,
            "benchmark": benchmark_identifier(benchmark_path),
            "configuration": {
                "model": model,
                "endpoint_policy": "local_ollama_only_loopback",
                "task_count": len(tasks),
                "task_ids": [task.id for task in tasks],
                "seed": sheet["seed"],
                "k": k,
                "generations": 1,
                "selection": "none (pure random sampling)",
                "mutation": "none",
                "crossover": False,
                "diversity_recording": False,
                "diversity_preservation": False,
                "temperature_min": sheet["temperature_min"],
                "temperature_max": sheet["temperature_max"],
                "timeout_seconds": sheet["timeout_seconds"],
                "max_retries": sheet["max_retries"],
                "cache": "ON (fresh isolated file, never E1's)",
                "cache_path": str(paths.cache_path),
            },
            "fitness": {
                "best": result.best_fitness,
                "mean": result.mean_fitness,
            },
            "overall_mean_score": mean_overall,
            "per_category": per_category,
            "random_search": result.to_dict(),
            "llm_guardrails": guardrails.model_dump(),
            "llm_execution": combined if combined is not None else stats,
            "cost_convention": {
                "provider_monetary_cost": "not_applicable_local_ollama",
                "local_execution_cost": "not_measured",
            },
            "notes": [
                "E4 samples K = population × generations genomes with no "
                "selection, no mutation and no evolution: an equal-budget "
                "random-search baseline.",
                "Same evaluator, fitness calculator, task set, model, "
                "execution path, telemetry and budget semantics as E1.",
                "Descriptive scores only; no RQ-1 conclusion is claimed.",
                "Never compared against historical mock data.",
            ],
        }

        if prior is not None and combined is not None:
            report["llm_execution_resume_run"] = stats
            report["llm_execution_validation"] = {
                "validated_view": "llm_execution_resume_run",
                "combined_view_validated": False,
                "reason": (
                    "The combined view deliberately reports the prior "
                    f"attempt's {prior.failed_calls} failed call so the "
                    "artifact never hides it; validating it would reject a "
                    "clean resume. The resume-run view has this-run "
                    "failed_calls only and passes validate_execution_stats."
                ),
            }
            report["resume"] = {
                "attempt": 2,
                "authorization": resume_authorization,
                "prior_attempt_failure_record": str(paths.failure_path),
                "prior_attempt_failure_preserved": True,
                "config_preserved": str(paths.config_path),
                "config_unchanged": True,
                "budget_never_reset": True,
                "prior_budget_used_calls": prior.budget_used_calls,
                "prior_successful_calls": prior.successful_calls,
                "prior_failed_calls": prior.failed_calls,
                "budget_remaining_before_resume": prior.budget_remaining,
                "budget_used_after_resume": combined["budget_used_calls"],
                "budget_remaining_after_resume": combined["budget_remaining"],
                "cache_reused_from_attempt_1": prior.cache_entries,
            }
            report["prior_attempt"] = {
                "status": prior.payload.get("status"),
                "phase": prior.phase,
                "recorded_at": prior.recorded_at,
                "llm_execution": prior.payload.get("llm_execution"),
                "partial": prior.payload.get("partial"),
                "note": (
                    "Attempt 1 stopped on one non-retryable provider "
                    "failure; its counters, failure event, latency and "
                    "token aggregates are reproduced here unchanged."
                ),
            }
            report["notes"].append(
                "Resumed after a failed first attempt: prior usage was "
                "pre-charged under the original ceiling, latency/token "
                "aggregates are reported per attempt and never merged."
            )

        atomic_write_json(paths.result_path, report)
        _write_state(paths, "completed", experiment=experiment)
        return report

    except BaseException as error:
        _record_failure(
            paths,
            experiment=experiment,
            phase=phase,
            error=error,
            stats=_executor_stats(executor),
            partial=partial,
            prior_attempt=prior.payload if prior is not None else None,
        )
        raise
