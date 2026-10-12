"""
E16 ``llama3_2`` arm recovery audit and two-phase fail-closed recovery.

Attempt 1 (§24 batch B6, executed 2026-10-06) recorded
``results/final/e16_crossmodel/llama3_2/failure.json``: 51 successful /
3 failed / 54-of-99 provider calls used, all four generations evaluated,
and validation rejected the run because three provider calls failed with
non-retryable 60 s ``TimeoutError``s. No ``result.json`` exists; the arm
is INCOMPLETE. The paired arm ``qwen1_5b`` COMPLETED and is untouched.

Unlike the E11 recovery (§15), the three misses sit in generations 0, 1
and 2 — **not** the final generation — so correcting their scores can in
principle change downstream selection. E11's "exactly one miss, final
generation only" rule therefore does not apply. This module replaces it
with a strictly stronger, *empirically checkable* rule:

    **selection invariance**: after the missing responses are obtained,
    a zero-provider-call replay with the corrected scores must reproduce
    attempt 1's per-generation populations and best agents exactly. Only
    then is attempt 1's recorded trajectory certified as exactly what a
    complete run would have produced.

Four stages, all fail-closed:

1. **Evidence audit** (``load_e16_recovery_evidence``) — proves the
   attempt-1 arithmetic from on-disk artifacts only, with cross-checks
   (budget invariant, cache entries == successes, honest incomplete
   status, no result, model/fingerprint pinned to ``llama3.2:latest``).
2. **Offline replay audit** (``offline_replay_audit``) — replays the
   whole evolution against the preserved cache with **zero provider
   calls**, reproduces ``failure.json``'s fitness progression bit-exactly
   and pins every missing evaluation (generation / individual / task /
   cache key) plus the per-generation population fingerprints.
3. **Phase A — execute only the missing evaluations**
   (``execute_missing_evaluations``): at most one real call per distinct
   missing cache key, each pre-verified against the audit's key before
   the call, seeded with attempt-1 usage so the 99-call ceiling is never
   reset, and rejected outright if any call fails.
4. **Phase B — selection-invariance audit + finalization**
   (``selection_invariance_audit`` then ``run_e16_recovery``): a second
   zero-call replay over the completed cache must match attempt 1's
   trajectory exactly, after which ``result.json`` is written with status
   ``COMPLETED_VIA_RECOVERY``.

Recovery is **PREPARED / NOT EXECUTED** here: the driver
``scripts/run_e16_llama3_recovery.py`` stays gated closed until a fresh
in-session confirmation of the exact §25 string in
``docs/authorization.md``.

Fail-closed rules:

  * ``failure.json`` and ``config.json`` are never rewritten; the 51
    original cache entries are never modified (only the recovered
    responses may be *added*); a failed recovery writes
    ``recovery_failure.json`` only and never marks the arm COMPLETED
  * prior usage is pre-charged via ``seed_prior_usage`` — the 99-call
    ceiling is never reset or extended
  * offline replay must reproduce the recorded progression bit-exactly,
    and the set of missing evaluations must be exactly the failed work
    proven by ``failure.json``
  * every recovery call must land under its audit-proven cache key
  * ``validate_execution_stats`` is applied unchanged to this-run stats
    (this-run ``failed_calls`` must be 0)
  * selection invariance must hold, or no result is written
  * historical latency/token aggregates stay in ``failure.json`` and are
    never merged with recovery-run aggregates
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evoagent.agents.agent import Agent
from evoagent.agents.executor import AgentExecutionResult
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.prompts import build_system_prompt, build_user_prompt
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.factory import PopulationFactory
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    BENCHMARK_PATH,
    CLOUD_FALLBACK,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TEMPERATURE_MAX,
    DEFAULT_TEMPERATURE_MIN,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_TOURNAMENT_SIZE,
    ENDPOINT,
    PAID_FALLBACK,
    PROVIDER_POLICY,
    T6_TASK_IDS,
    _build_engine,
    _fitness_progression,
    _lineage_summary,
    _now,
    arm_experiment_config,
    arm_guardrails,
    benchmark_identifier,
    control_fingerprint,
)
from evoagent.experiments.e16_crossmodel import (
    E16_AUTHORIZATION_BATCH,
    E16_BATCH,
    E16_EXPECTED_CALLS_PER_ARM,
    E16_MAX_CALLS_PER_ARM,
    E16_SHEET_SECTION,
    E16Arm,
    e16_arm,
    e16_execution_config,
    load_e16_tasks,
)
from evoagent.experiments.runner_support import validate_execution_stats
from evoagent.llm.cache import cache_key
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

E16_RECOVERY_ARM_ID = "llama3_2"
RECOVERY_STATUS = "COMPLETED_VIA_RECOVERY"
RECOVERY_FAILURE_NAME = "recovery_failure.json"
RECOVERY_SHEET = "docs/authorization.md §25"

# Retry headroom planned for the recovery: the missing evaluations plus
# the arm's max_retries allowance, measured against the never-reset
# original ceiling.
RECOVERY_RETRY_HEADROOM = DEFAULT_MAX_RETRIES

# Exact confirmation string for §25; byte-identical text must appear in
# docs/authorization.md and be typed in the session that executes.
E16_RECOVERY_CONFIRMATION = (
    "I authorize this exact E16 llama3_2 arm recovery described in "
    "docs/authorization.md §25. This is the recovery of the previously "
    "authorized E16 batch B6 arm llama3_2 (§24 attempt 1, INCOMPLETE) - "
    "not a new experiment, not a fresh 99-call rerun, not a re-run of the "
    "completed qwen1_5b arm, and not an authorization for any other arm "
    "or batch. Provider: local Ollama only; Endpoint: "
    "http://localhost:11434/v1; Model: llama3.2:latest (the installed "
    "tag, never a bare or unpulled name; qwen2.5:3b is not installed and "
    "is not pulled); Benchmark: T6 exactly (instr_001, reas_001, "
    "struct_001, ver_001, plan_001, code_001) from "
    "benchmarks/research_tasks.yaml; Population: 4; Generations: 4; "
    "Seed: 42; Tournament size: 3; Elite count: 1; Mutation: independent "
    "at rate 0.2; Crossover: false; Diversity recording: true; Diversity "
    "preservation: false; Lineage recording: true; Temperature range: "
    "0.0-1.0; Timeout: 60 seconds; Max retries: 2; Cache: ON at "
    "results/final/e16_crossmodel/llama3_2/llama3_2_cache.json (51 "
    "preserved entries). Attempt 1 (§24) accounting from failure.json: "
    "successful calls 51; failed calls 3 (non-retryable TimeoutError, "
    "message \"timed out\", attempt 1, timestamps "
    "2026-10-06T12:55:11.760498+00:00, 2026-10-06T12:59:18.559644+00:00 "
    "and 2026-10-06T13:02:17.764524+00:00, preserved verbatim); retries "
    "0; budget used 54 of the original maximum 99; remaining 45; the "
    "99-call ceiling never resets. Offline cache replay proves the "
    "trajectory exactly: 96 engine evaluations (4 population x 6 tasks x "
    "4 generations) plus 1 probe, 93 engine cache hits plus 1 probe hit, "
    "and exactly three missing evaluations - generation 0 agent_001 "
    "struct_001 cache key "
    "ebe2dbe05159d2031c720ba06807e3268a6cbc8c302ee93645eca431423938ca; "
    "generation 1 agent_002 struct_001 cache key "
    "bd08574d6d3f644103ef4c5bf995d52e75ae8cac9d16431f332851ced2f4e62d; "
    "generation 2 agent_004 struct_001 cache key "
    "c160df9752d399baa75c5d084dc53bd11658aa6709148f7273082e776718b301 - "
    "and the recorded fitness progression in failure.json is reproduced "
    "bit-exactly. Because these misses are NOT in the final generation, "
    "correcting their scores could in principle change downstream "
    "selection: recovery therefore additionally requires a selection "
    "invariance audit, in which a zero-call replay with the corrected "
    "scores must reproduce attempt 1's per-generation populations and "
    "best agents exactly, or the recovery is refused. Recovery may: "
    "replay all cached evaluations and the probe from the preserved "
    "cache, execute only the missing provider work (expected 3 new "
    "calls, one per distinct missing cache key; planned maximum 5 with "
    "retry headroom), validate this-run statistics, run the selection "
    "invariance audit, and write the final result.json with status "
    "COMPLETED_VIA_RECOVERY. Preserved and never overwritten, rewritten "
    "or deleted: failure.json, config.json and the 51 original cache "
    "entries (only the three recovered responses may be added to the "
    "cache); a failed recovery writes recovery_failure.json only and "
    "never marks the arm COMPLETED. validate_execution_stats is applied "
    "unchanged to this-run stats (this-run failed_calls must be 0); "
    "combined accounting after a successful recovery must equal 57 of "
    "99 and may never exceed 99. Attempt-1 latency and token aggregates "
    "stay in failure.json, are never merged with recovery-run "
    "aggregates, and are never invented. Cloud fallback FORBIDDEN; paid "
    "API fallback FORBIDDEN; no fresh rerun; no budget reset; no model "
    "pulls; no qwen1_5b re-execution; no Group B execution; no E8 "
    "execution; no B4 execution. I authorize this exact E16 llama3_2 arm "
    "recovery execution."
)


class RecoveryRefused(RuntimeError):
    """Raised when exact accounting or a recovery safety rule fails."""


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecoveryEvidence:
    """Attempt-1 evidence read from disk (read-only)."""

    root: Path
    arm: E16Arm
    paths: b2.RunPaths
    config_payload: dict
    failure_payload: dict
    prior: b2.PriorAttempt
    cache_entries: dict[str, str]
    guardrails: LLMExecutionConfig


def _md5_file(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _genome_fingerprint(genome: Any) -> str:
    """Stable fingerprint of one genome, identical across replay runs."""

    if hasattr(genome, "model_dump_json"):
        payload = genome.model_dump_json()
    elif hasattr(genome, "model_dump"):
        payload = json.dumps(genome.model_dump(), sort_keys=True, default=str)
    else:  # pragma: no cover - defensive
        payload = str(genome)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_e16_recovery_evidence(root: Path) -> RecoveryEvidence:
    """
    Fail-closed evidence load for the ``llama3_2`` attempt-1 artifacts.

    Every check is a cross-check between independent artifacts; any
    inconsistency raises :class:`RecoveryRefused` instead of guessing.
    """
    root = Path(root)
    arm = e16_arm(E16_RECOVERY_ARM_ID)
    paths = b2.RunPaths.build(
        (root / arm.output_dir).resolve(), arm.cache_name or "x"
    )

    if paths.result_path.exists():
        raise RecoveryRefused(
            f"result.json already exists at {paths.result_path}; there is "
            "nothing to recover and results are never overwritten."
        )
    if not paths.config_path.exists():
        raise RecoveryRefused(
            "Recovery requires the original attempt-1 config.json "
            f"(never rewritten); missing at {paths.config_path}."
        )
    if not paths.failure_path.exists():
        raise RecoveryRefused(
            "Recovery requires the attempt-1 failure.json record; "
            f"missing at {paths.failure_path}."
        )
    if not paths.cache_path.exists():
        raise RecoveryRefused(
            f"Preserved attempt-1 cache missing at {paths.cache_path}."
        )
    if (paths.output_dir / RECOVERY_FAILURE_NAME).exists():
        raise RecoveryRefused(
            f"{RECOVERY_FAILURE_NAME} already exists: a previous recovery "
            "attempt failed and mutated the cache, so attempt-1's "
            "cache==successful invariant no longer holds. A failed "
            "recovery is terminal."
        )

    config_payload = json.loads(paths.config_path.read_text(encoding="utf-8"))
    if config_payload.get("status") != "PREPARED_NOT_EXECUTED":
        raise RecoveryRefused(
            "config.json must be the untouched pre-execution record; got "
            f"status {config_payload.get('status')!r}."
        )
    if config_payload.get("experiment") != E16_BATCH:
        raise RecoveryRefused(
            f"config.json experiment {config_payload.get('experiment')!r} "
            f"!= {E16_BATCH!r}."
        )
    stored_guardrails = config_payload.get("llm_guardrails") or {}
    expected_guardrails = arm_guardrails(arm.spec, str(paths.cache_path))
    if stored_guardrails.get("max_calls") != expected_guardrails.max_calls:
        raise RecoveryRefused(
            "config.json guardrail max_calls "
            f"{stored_guardrails.get('max_calls')} != arm ceiling "
            f"{expected_guardrails.max_calls}; the ceiling never changes."
        )
    if expected_guardrails.max_calls != E16_MAX_CALLS_PER_ARM:
        raise RecoveryRefused(
            f"Arm ceiling {expected_guardrails.max_calls} != E16 arm "
            f"ceiling {E16_MAX_CALLS_PER_ARM}."
        )
    stored_cache = Path(str(stored_guardrails.get("cache_path") or ""))
    if stored_cache.resolve() != paths.cache_path.resolve():
        raise RecoveryRefused(
            "config.json cache_path does not match the run cache path; "
            "recovery must target the preserved attempt-1 cache."
        )
    if stored_guardrails.get("timeout_seconds") != DEFAULT_TIMEOUT_SECONDS:
        raise RecoveryRefused(
            "config.json timeout differs from the control fingerprint's "
            "60 seconds; recovery never changes a fingerprint field."
        )

    # The arm must run the model its own sheet recorded, never another.
    stored_sheet = config_payload.get("sheet") or {}
    if stored_sheet.get("model") != arm.model:
        raise RecoveryRefused(
            f"config.json sheet model {stored_sheet.get('model')!r} != arm "
            f"model {arm.model!r}."
        )
    fingerprint = config_payload.get("control_fingerprint") or {}
    if fingerprint.get("model") != arm.model:
        raise RecoveryRefused(
            f"config.json control_fingerprint model "
            f"{fingerprint.get('model')!r} != {arm.model!r}."
        )
    if fingerprint.get("timeout_seconds") != DEFAULT_TIMEOUT_SECONDS:
        raise RecoveryRefused("control fingerprint timeout changed.")

    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    if failure.get("status") != "INCOMPLETE_NOT_COMPLETED":
        raise RecoveryRefused(
            "Recovery needs an honest incomplete failure record; got "
            f"status {failure.get('status')!r}."
        )
    if failure.get("result_written") is not False:
        raise RecoveryRefused("failure.json claims a written result.")
    if failure.get("phase") != "validation":
        raise RecoveryRefused(
            f"Expected validation-phase rejection, got "
            f"{failure.get('phase')!r}."
        )
    if Path(str(failure.get("cache_path") or "")).resolve() != (
        paths.cache_path.resolve()
    ):
        raise RecoveryRefused(
            "failure.json cache_path does not match the preserved cache."
        )

    stats = failure.get("llm_execution") or {}
    successful = int(stats.get("successful_calls", -1))
    failed = int(stats.get("failed_calls", -1))
    used = int(stats.get("budget_used_calls", -1))
    maximum = int(stats.get("budget_max_calls", -1))
    retries = int(stats.get("retries", -1))

    if maximum != expected_guardrails.max_calls:
        raise RecoveryRefused(
            f"failure.json ceiling {maximum} != authorized ceiling "
            f"{expected_guardrails.max_calls}."
        )
    if failed < 1:
        raise RecoveryRefused(
            "Recovery applies to an attempt with at least one failed "
            f"provider call; got failed_calls={failed}."
        )
    if used != successful + failed:
        raise RecoveryRefused(
            f"Budget invariant violated: {used} != {successful} + {failed}."
        )
    if used >= maximum:
        raise RecoveryRefused(
            f"Attempt 1 already consumed the ceiling ({used}/{maximum})."
        )
    events = stats.get("failure_events") or []
    if len(events) != failed:
        raise RecoveryRefused(
            "failure_events count does not match failed_calls; exact "
            "accounting cannot be established."
        )
    if retries != 0:
        raise RecoveryRefused(
            f"Expected 0 retries for the recorded non-retryable failures, "
            f"got {retries}."
        )
    for event in events:
        if event.get("retryable"):
            raise RecoveryRefused(
                "A recorded failure event is retryable; attempt-1 "
                "accounting assumptions do not hold."
            )
        if event.get("error_class") != "TimeoutError":
            raise RecoveryRefused(
                "Attempt-1 failure event is not the recorded TimeoutError; "
                f"got {event.get('error_class')!r}."
            )

    partial = failure.get("partial") or {}
    if int(partial.get("generations_completed", -1)) != arm.spec.generations:
        raise RecoveryRefused(
            "Attempt-1 did not complete every generation before the "
            "validation rejection; replay assumptions do not hold."
        )
    progression = partial.get("fitness_progression") or []
    if len(progression) != arm.spec.generations:
        raise RecoveryRefused(
            "Attempt-1 partial fitness progression is incomplete."
        )

    cache_entries_raw = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    if not isinstance(cache_entries_raw, dict):
        raise RecoveryRefused("Preserved cache is not a JSON object.")
    cache_entries = {
        key: value
        for key, value in cache_entries_raw.items()
        if isinstance(key, str) and isinstance(value, str)
    }
    if len(cache_entries) != len(cache_entries_raw):
        raise RecoveryRefused("Preserved cache contains non-string entries.")
    if len(cache_entries) != successful:
        raise RecoveryRefused(
            f"Cache entries ({len(cache_entries)}) != attempt-1 successful "
            f"calls ({successful}); only successes are cached, so the "
            "cache and failure record disagree."
        )

    prior = b2.load_prior_attempt(
        paths, experiment=E16_BATCH, expected_max=maximum
    )

    return RecoveryEvidence(
        root=root,
        arm=arm,
        paths=paths,
        config_payload=config_payload,
        failure_payload=failure,
        prior=prior,
        cache_entries=cache_entries,
        guardrails=expected_guardrails,
    )


# ---------------------------------------------------------------------------
# Offline replay (zero provider calls)
# ---------------------------------------------------------------------------


class ReplayMiss(BaseModel):
    """One evaluation with no cached response."""

    model_config = ConfigDict(frozen=True)

    generation: int
    agent_id: str
    task_id: str
    cache_key: str = Field(min_length=64, max_length=64)


class ReplayAudit(BaseModel):
    """JSON-safe summary of one zero-provider-call trajectory replay."""

    model_config = ConfigDict(frozen=True)

    probe_key: str
    probe_cached: bool
    probe_equals_first_engine_key: bool
    engine_lookups: int
    expected_engine_lookups: int
    engine_hits: int
    misses: list[ReplayMiss]
    distinct_missing_keys: int
    generations_replayed: int
    progression_exact_match: bool
    population_fingerprints: list[list[str]] = Field(
        description=(
            "sha256 of every individual's genome, per generation, in "
            "slot order — the trajectory identity checked by the "
            "selection-invariance audit."
        )
    )
    best_agent_ids: list[str]
    diversities: list[float | None]
    progression: list[dict]


@dataclass
class _ReplayOutcome:
    """Everything one replay observed (including non-serializable genomes)."""

    result: Any
    audit: ReplayAudit
    populations: dict[int, dict[str, Any]] = field(default_factory=dict)


class _CacheOnlyExecutor:
    """Answers every lookup from a cache; never calls a provider."""

    def __init__(self, cache_entries: dict[str, str], settings: LLMSettings) -> None:
        self._entries = cache_entries
        self._settings = settings
        self._generation: int | None = None
        self.lookups: list[dict] = []
        self.misses: list[dict] = []

    @property
    def generation(self) -> int | None:
        return self._generation

    @generation.setter
    def generation(self, value: int | None) -> None:
        self._generation = value

    def execute(
        self, *, agent_id: str, genome, task: BenchmarkTask
    ) -> AgentExecutionResult:
        agent = Agent.from_genome(agent_id, genome)
        cfg = agent.config
        max_tokens = (
            cfg.max_tokens
            if cfg.max_tokens is not None
            else self._settings.default_max_tokens
        )
        key = cache_key(
            model=cfg.model,
            system_prompt=build_system_prompt(cfg),
            user_prompt=build_user_prompt(task),
            temperature=cfg.temperature,
            max_tokens=max_tokens,
        )
        hit = key in self._entries
        self.lookups.append(
            {
                "generation": self._generation,
                "agent_id": agent_id,
                "task_id": task.id,
                "cache_key": key,
                "hit": hit,
            }
        )
        if hit:
            return AgentExecutionResult(
                agent_id=agent_id,
                task_id=task.id,
                output=self._entries[key],
                success=True,
            )
        self.misses.append(self.lookups[-1])
        # Reproduce the historical outcome of a timed-out call:
        # run_agent caught the exception -> success=False, output="".
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output="",
            success=False,
            error="offline replay: no cached response for this key",
        )


def _probe_key(config, tasks, settings: LLMSettings) -> str:
    """The probe's cache key: same factory/slot the driver's probe used."""

    probe_population = PopulationFactory(
        seed=int(config.seed),
        model=config.model,
        temperature_min=float(config.temperature_min),
        temperature_max=float(config.temperature_max),
    ).create(size=1)
    probe_agent = Agent.from_genome(
        "experiment_probe", probe_population.individuals[0].genome
    )
    cfg = probe_agent.config
    max_tokens = (
        cfg.max_tokens
        if cfg.max_tokens is not None
        else settings.default_max_tokens
    )
    return cache_key(
        model=cfg.model,
        system_prompt=build_system_prompt(cfg),
        user_prompt=build_user_prompt(tasks[0]),
        temperature=cfg.temperature,
        max_tokens=max_tokens,
    )


def _replay(
    evidence: RecoveryEvidence,
    cache_entries: dict[str, str],
    *,
    settings: LLMSettings,
) -> _ReplayOutcome:
    """
    Replay the arm's evolution against ``cache_entries``.

    Zero provider calls. Returns the engine result plus the audit
    summary (lookups, misses, population fingerprints, progression).
    """
    arm = evidence.arm
    config = arm_experiment_config_for(evidence, settings=settings)
    tasks = load_e16_tasks()
    if [task.id for task in tasks] != list(T6_TASK_IDS):
        raise RecoveryRefused("Replay task set is not exactly T6.")

    executor = _CacheOnlyExecutor(cache_entries, settings)
    populations: dict[int, dict[str, Any]] = {}

    engine = _build_engine(arm.spec, config, executor)
    original_evaluate = engine._evaluate_population

    def _tagged_evaluate(population_, tasks_):
        executor.generation = population_.generation
        populations[int(population_.generation)] = {
            individual.id: individual.genome
            for individual in population_.individuals
        }
        return original_evaluate(population_, tasks_)

    engine._evaluate_population = _tagged_evaluate

    population = PopulationFactory(
        seed=config.seed,
        model=config.model,
        temperature_min=config.temperature_min,
        temperature_max=config.temperature_max,
        fixed_genes=config.frozen_genes,
    ).create(size=config.population_size)

    executor.generation = 0
    result = engine.run(
        population=population,
        tasks=tasks,
        generations=arm.spec.generations,
    )

    expected_lookups = (
        arm.spec.population * len(tasks) * arm.spec.generations
    )
    if len(executor.lookups) != expected_lookups:
        raise RecoveryRefused(
            f"Replay performed {len(executor.lookups)} lookups, expected "
            f"{expected_lookups}; trajectory is not reproducible."
        )

    misses = [
        ReplayMiss(
            generation=int(miss["generation"]),
            agent_id=str(miss["agent_id"]),
            task_id=str(miss["task_id"]),
            cache_key=str(miss["cache_key"]),
        )
        for miss in executor.misses
    ]

    progression = [
        {
            "generation": generation.generation,
            "best_fitness": generation.best_fitness,
            "average_fitness": generation.average_fitness,
            "diversity": generation.diversity,
        }
        for generation in result.generations
    ]

    audit = ReplayAudit(
        probe_key=_probe_key(config, tasks, settings),
        probe_cached=_probe_key(config, tasks, settings) in cache_entries,
        probe_equals_first_engine_key=bool(executor.lookups)
        and executor.lookups[0]["cache_key"]
        == _probe_key(config, tasks, settings),
        engine_lookups=len(executor.lookups),
        expected_engine_lookups=expected_lookups,
        engine_hits=sum(1 for entry in executor.lookups if entry["hit"]),
        misses=misses,
        distinct_missing_keys=len({miss.cache_key for miss in misses}),
        generations_replayed=len(result.generations),
        progression_exact_match=False,
        population_fingerprints=[
            [
                _genome_fingerprint(populations[generation][agent_id])
                for agent_id in sorted(populations[generation])
            ]
            for generation in sorted(populations)
        ],
        best_agent_ids=[
            generation.best_agent_id for generation in result.generations
        ],
        diversities=[
            generation.diversity for generation in result.generations
        ],
        progression=progression,
    )
    return _ReplayOutcome(result=result, audit=audit, populations=populations)


def arm_experiment_config_for(
    evidence: RecoveryEvidence, *, settings: LLMSettings | None = None
):
    """Attempt-1's exact ``ExperimentConfig`` (model, seed, guardrails)."""

    arm = evidence.arm
    config = arm_experiment_config(
        arm.spec,
        cache_path=str(evidence.paths.cache_path),
        model=arm.model,
    )
    if config.model != arm.model:
        raise RecoveryRefused(
            f"Replay config model {config.model!r} != arm model "
            f"{arm.model!r}."
        )
    if config.population_size != arm.spec.population:
        raise RecoveryRefused("Replay population differs from attempt 1.")
    if config.generations != arm.spec.generations:
        raise RecoveryRefused("Replay generations differ from attempt 1.")
    if config.seed != arm.spec.seed:
        raise RecoveryRefused("Replay seed differs from attempt 1.")
    if settings is not None and config.llm is not None:
        if config.llm.max_calls != evidence.guardrails.max_calls:
            raise RecoveryRefused("Replay guardrail ceiling changed.")
    return config


def _require_progression_match(
    evidence: RecoveryEvidence, audit: ReplayAudit
) -> ReplayAudit:
    """Fail closed unless the replay reproduced ``failure.json`` exactly."""

    recorded = evidence.failure_payload["partial"]["fitness_progression"]
    exact = audit.progression == recorded
    audit = audit.model_copy(update={"progression_exact_match": exact})
    if not exact:
        raise RecoveryRefused(
            "Offline replay did not reproduce failure.json's fitness "
            "progression exactly; the trajectory is not provable, so "
            "recovery is refused."
        )
    return audit


def offline_replay_outcome(
    evidence: RecoveryEvidence,
    *,
    settings: LLMSettings,
) -> _ReplayOutcome:
    """
    Replay attempt 1 against the preserved cache (zero provider calls).

    Returns the full outcome — engine result, audit summary and the
    per-generation genomes — after the recorded fitness progression has
    been verified bit-exactly. The genomes are attempt 1's populations
    (misses scoring zero), which is what Phase A reconstructs work from.
    """

    outcome = _replay(evidence, evidence.cache_entries, settings=settings)
    outcome.audit = _require_progression_match(evidence, outcome.audit)
    return outcome


def offline_replay_audit(
    evidence: RecoveryEvidence,
    *,
    settings: LLMSettings,
) -> ReplayAudit:
    """
    Replay attempt-1's evolution against the preserved cache.

    Zero provider calls. ``settings`` must be the same LLM settings the
    attempt used (they shape the cache keys); the trajectory must
    reproduce ``failure.json``'s recorded fitness progression exactly,
    and every evaluation whose key has no cached response is one of the
    historical timeouts.
    """

    return offline_replay_outcome(evidence, settings=settings).audit


# ---------------------------------------------------------------------------
# Safety plan
# ---------------------------------------------------------------------------


class RecoveryPlan(BaseModel):
    """Proven accounting and planned work for the recovery run."""

    model_config = ConfigDict(frozen=True)

    prior_successful_calls: int
    prior_failed_calls: int
    prior_budget_used: int
    budget_max_calls: int
    budget_remaining_before: int
    failed_replay_misses: int
    missing_evaluations: int
    missing: list[ReplayMiss]
    unique_missing: list[ReplayMiss]
    generations_with_misses: list[int]
    misses_in_final_generation: int
    retry_headroom: int
    planned_new_calls: int
    planned_maximum_calls: int
    engine_lookups: int
    engine_cache_hits_expected: int
    probe_cache_hit_expected: bool
    expected_budget_used_after: int
    final_generation: int


def check_recovery_safety(
    evidence: RecoveryEvidence,
    audit: ReplayAudit,
    *,
    retry_headroom: int = RECOVERY_RETRY_HEADROOM,
) -> RecoveryPlan:
    """
    Fail closed unless exact accounting can be established.

    Rules: the replay must reproduce the recorded progression; the probe
    must be cached and equal the first engine key; the number of missing
    evaluations must be consistent with the failed calls recorded by
    attempt 1 (every replay miss is a proven failed call); and the
    planned calls must fit in the remaining budget under the original
    99-call ceiling.

    The misses are **not** required to sit in the final generation — that
    rule cannot hold here (they are in generations 0, 1 and 2). Instead
    the caller must additionally pass the selection-invariance audit
    after the missing responses exist.
    """
    arm = evidence.arm
    final_generation = arm.spec.generations - 1

    if not audit.progression_exact_match:
        raise RecoveryRefused(
            "Offline replay did not reproduce failure.json's fitness "
            "progression exactly; recovery is refused."
        )
    if audit.generations_replayed != arm.spec.generations:
        raise RecoveryRefused(
            "Replay generation count does not match the arm configuration."
        )
    if audit.engine_lookups != audit.expected_engine_lookups:
        raise RecoveryRefused("Replay lookup arithmetic is inconsistent.")
    if len(audit.population_fingerprints) != arm.spec.generations:
        raise RecoveryRefused(
            "Replay did not record a population for every generation."
        )
    if not audit.probe_cached:
        raise RecoveryRefused(
            "Attempt-1's probe response is missing from the preserved "
            "cache; more provider work is missing than the failed-call "
            "record accounts for."
        )
    if not audit.probe_equals_first_engine_key:
        raise RecoveryRefused(
            "Probe key does not match the first engine evaluation key; "
            "replay assumptions do not hold."
        )

    failed_calls = evidence.prior.failed_calls
    if len(audit.misses) < 1:
        raise RecoveryRefused(
            "No missing evaluation was found, but attempt 1 recorded "
            f"{failed_calls} failed provider calls; exact accounting "
            "cannot be established."
        )
    if len(audit.misses) > failed_calls:
        raise RecoveryRefused(
            f"Replay found {len(audit.misses)} missing evaluations but "
            f"attempt 1 recorded only {failed_calls} failed calls; a "
            "cached response was lost."
        )
    if audit.distinct_missing_keys < 1:
        raise RecoveryRefused("No distinct missing cache key to recover.")

    prior_successful = evidence.prior.successful_calls
    prior_used = evidence.prior.budget_used_calls
    maximum = evidence.prior.budget_max_calls
    remaining = maximum - prior_used
    if remaining <= 0:
        raise RecoveryRefused(
            "No remaining budget under the original ceiling; the budget "
            "is never reset to make room."
        )
    planned = audit.distinct_missing_keys
    planned_maximum = planned + retry_headroom
    if planned_maximum > remaining:
        raise RecoveryRefused(
            f"Planned recovery calls ({planned_maximum} = {planned} "
            f"missing + {retry_headroom} retry headroom) exceed remaining "
            f"budget ({remaining} of {maximum})."
        )
    if prior_used + planned > maximum:
        raise RecoveryRefused(
            "Expected recovery usage would exceed the original ceiling."
        )

    unique: list[ReplayMiss] = []
    seen: set[str] = set()
    for miss in audit.misses:
        if miss.cache_key not in seen:
            seen.add(miss.cache_key)
            unique.append(miss)

    engine_hits = audit.engine_lookups - len(audit.misses)
    return RecoveryPlan(
        prior_successful_calls=prior_successful,
        prior_failed_calls=failed_calls,
        prior_budget_used=prior_used,
        budget_max_calls=maximum,
        budget_remaining_before=remaining,
        failed_replay_misses=len(audit.misses),
        missing_evaluations=audit.distinct_missing_keys,
        missing=list(audit.misses),
        unique_missing=unique,
        generations_with_misses=sorted(
            {miss.generation for miss in audit.misses}
        ),
        misses_in_final_generation=sum(
            1 for miss in audit.misses if miss.generation == final_generation
        ),
        retry_headroom=retry_headroom,
        planned_new_calls=planned,
        planned_maximum_calls=planned_maximum,
        engine_lookups=audit.engine_lookups,
        engine_cache_hits_expected=engine_hits,
        probe_cache_hit_expected=True,
        expected_budget_used_after=prior_used + planned,
        final_generation=final_generation,
    )


def recovery_provenance(
    evidence: RecoveryEvidence,
    audit: ReplayAudit,
    plan: RecoveryPlan,
    *,
    invariance: dict | None = None,
) -> dict:
    """
    The recovery-audit questions with explicit provenance labels.

    PROVEN        — directly observed in a preserved artifact
    RECONSTRUCTED — derived by a documented rule from proven inputs
                    (offline replay is a demonstration, not a guess)
    UNKNOWN       — not recoverable; never invented
    """

    stats = evidence.failure_payload["llm_execution"]
    events = stats["failure_events"]
    answers: dict[str, dict] = {
        "1_successful_responses": {
            "value": stats["successful_calls"],
            "provenance": "PROVEN",
            "evidence": (
                "failure.json llm_execution.successful_calls, cross-checked "
                "against the preserved cache entry count "
                f"({len(evidence.cache_entries)}) — only successes are "
                "cached."
            ),
        },
        "2_failed_attempts": {
            "value": stats["failed_calls"],
            "provenance": "PROVEN",
            "evidence": (
                "failure.json failure_events: exactly "
                f"{len(events)} non-retryable TimeoutError events "
                "(\"timed out\") at "
                + ", ".join(event["timestamp"] for event in events)
                + "."
            ),
        },
        "3_retries": {
            "value": stats["retries"],
            "provenance": "PROVEN",
            "evidence": (
                "failure.json llm_execution.retries == 0; at attempt-1 "
                "time the client treated bare TimeoutError as "
                "non-retryable (the defect, later fixed), so no "
                "failed call was ever retried."
            ),
        },
        "4_budget_used_and_remaining": {
            "value": {
                "budget_used_calls": stats["budget_used_calls"],
                "budget_max_calls": stats["budget_max_calls"],
                "budget_remaining": stats["budget_remaining"],
            },
            "provenance": "PROVEN",
            "evidence": "failure.json counters (used == successes+failed).",
        },
        "5_incomplete_work": {
            "value": [miss.model_dump() for miss in plan.missing],
            "provenance": "RECONSTRUCTED (offline replay demonstration)",
            "evidence": (
                "Those keys have no cached response (the cache is "
                "successes-only), and a deterministic replay of all "
                f"{audit.expected_engine_lookups} engine evaluations "
                "against the preserved cache reproduces failure.json's "
                f"progression bit-exactly with exactly "
                f"{len(audit.misses)} misses."
            ),
        },
        "6_only_missing_evaluations": {
            "value": plan.missing_evaluations,
            "provenance": "PROVEN + offline replay demonstration",
            "evidence": (
                f"failure.json: {stats['failed_calls']} failed calls "
                "(never cached); replay: "
                f"{audit.engine_lookups} lookups, {audit.engine_hits} "
                f"hits, {len(audit.misses)} misses over "
                f"{plan.missing_evaluations} distinct cache keys; probe "
                "key present."
            ),
        },
        "7_replayable": {
            "value": audit.progression_exact_match
            and audit.probe_cached
            and audit.engine_lookups == audit.expected_engine_lookups,
            "provenance": "PROVEN (offline replay demonstration)",
            "evidence": (
                "Zero-provider replay served every evaluation but the "
                "missing ones from the preserved cache and reproduced the "
                "recorded fitness progression exactly."
            ),
        },
        "8_selection_invariance_required": {
            "value": plan.misses_in_final_generation
            < plan.failed_replay_misses,
            "provenance": "PROVEN",
            "evidence": (
                f"Missing evaluations sit in generations "
                f"{plan.generations_with_misses} of "
                f"{plan.final_generation + 1}; at least one is upstream "
                "of downstream selection, so correcting its score could "
                "change the trajectory. Exact accounting therefore "
                "requires the post-execution selection-invariance audit "
                "(zero-call replay with the corrected scores must "
                "reproduce attempt 1's populations and best agents)."
            ),
        },
        "9_ceiling_never_reset": {
            "value": plan.budget_max_calls,
            "provenance": "PROVEN",
            "evidence": (
                "seed_prior_usage enforces prior usage <= max_calls and "
                "budget_used == successful + failed before any call."
            ),
        },
    }
    if invariance is not None:
        answers["10_selection_invariance_holds"] = {
            "value": invariance.get("invariant"),
            "provenance": "PROVEN (offline replay demonstration)",
            "evidence": invariance.get("evidence", ""),
        }
    return answers


# ---------------------------------------------------------------------------
# Seeding
# ---------------------------------------------------------------------------


def seed_recovery_executor(
    executor: LLMExecutor,
    evidence: RecoveryEvidence,
    plan: RecoveryPlan,
) -> dict:
    """
    Pre-charge attempt-1 usage before any provider call.

    Returns the historical-failure block carried into the recovery
    result. This-run ``failed_calls`` stays 0 so validation still
    rejects *new* failures; the historical failures are reported
    separately and never merged away.
    """
    execution = executor.execution
    if not isinstance(execution, LLMExecutionConfig):  # pragma: no cover
        raise RecoveryRefused("Executor has no execution guardrails.")
    if execution.max_calls != plan.budget_max_calls:
        raise RecoveryRefused(
            f"Executor ceiling {execution.max_calls} != original ceiling "
            f"{plan.budget_max_calls}; the budget must not be extended."
        )
    if execution.use_cache is not True:
        raise RecoveryRefused("Recovery requires the preserved cache (ON).")
    if Path(str(execution.cache_path or "")).resolve() != (
        evidence.paths.cache_path.resolve()
    ):
        raise RecoveryRefused(
            "Executor cache path does not match the preserved attempt-1 "
            "cache; recovery must reuse it unchanged."
        )
    if execution.timeout_seconds != DEFAULT_TIMEOUT_SECONDS:
        raise RecoveryRefused(
            "Executor timeout differs from the 60 s control-fingerprint "
            "value; recovery never changes a fingerprint field."
        )

    executor.seed_prior_usage(
        prior_successful_calls=plan.prior_successful_calls,
        prior_failed_calls=plan.prior_failed_calls,
        prior_budget_used=plan.prior_budget_used,
        accounting_reserve_calls=0,
        reason=(
            "e16_crossmodel llama3_2 §25 recovery: attempt-1 usage "
            "pre-charged so the 99-call ceiling is never reset."
        ),
    )
    stats = executor.execution_stats()
    if stats["budget_used_calls"] != plan.prior_budget_used:
        raise RecoveryRefused("Seeded budget usage does not match attempt 1.")
    if stats["failed_calls"] != 0:
        raise RecoveryRefused("This-run failed_calls must start at 0.")

    failure = evidence.failure_payload
    return {
        "classification": "B3A_RUN_INCOMPLETE_TIMEOUT",
        "recovery_status": "PREPARED_NOT_EXECUTED",
        "sheet": RECOVERY_SHEET,
        "historical_failure_file": evidence.paths.failure_path.name,
        "historical_failure_md5": _md5_file(evidence.paths.failure_path),
        "historical_failure_recorded_at": failure.get("recorded_at"),
        "historical_failure_phase": failure.get("phase"),
        "historical_failure_events": stats_events(failure),
        "historical_partial": failure.get("partial"),
        "prior_successful_calls": plan.prior_successful_calls,
        "prior_failed_calls": plan.prior_failed_calls,
        "prior_budget_used": plan.prior_budget_used,
        "budget_max_calls": plan.budget_max_calls,
        "budget_remaining_before": plan.budget_remaining_before,
        "notes": [
            "Prior usage is pre-charged, never reset or decreased.",
            "Historical failures stay in failure.json and are reported "
            "separately from recovery-run failures.",
            "Recovery-run failed_calls must be 0 for validation; a new "
            "failure refuses the result.",
        ],
    }


def stats_events(failure_payload: dict) -> list[dict]:
    return list(
        (failure_payload.get("llm_execution") or {}).get("failure_events")
        or []
    )


# ---------------------------------------------------------------------------
# Phase A — execute only the missing evaluations
# ---------------------------------------------------------------------------


def _cache_key_for(
    agent_id: str,
    genome,
    task: BenchmarkTask,
    settings: LLMSettings,
) -> str:
    agent = Agent.from_genome(agent_id, genome)
    cfg = agent.config
    max_tokens = (
        cfg.max_tokens
        if cfg.max_tokens is not None
        else settings.default_max_tokens
    )
    return cache_key(
        model=cfg.model,
        system_prompt=build_system_prompt(cfg),
        user_prompt=build_user_prompt(task),
        temperature=cfg.temperature,
        max_tokens=max_tokens,
    )


def execute_missing_evaluations(
    *,
    evidence: RecoveryEvidence,
    audit: ReplayAudit,
    plan: RecoveryPlan,
    executor: LLMExecutor,
    settings: LLMSettings,
    outcome: _ReplayOutcome,
    partial: dict | None = None,
) -> dict:
    """
    Phase A: obtain every missing response, one call per distinct key.

    Each call is pre-verified against the audit-proven cache key before
    it is made, so a mis-reconstructed genome can never spend a call on
    the wrong request. Any failed call refuses the recovery.
    """
    paths = evidence.paths
    tasks = load_e16_tasks()
    task_by_id = {task.id: task for task in tasks}

    executed: list[dict] = []
    for miss in plan.unique_missing:
        genome = outcome.populations.get(miss.generation, {}).get(
            miss.agent_id
        )
        if genome is None:
            raise RecoveryRefused(
                f"Replay has no genome for {miss.agent_id} in generation "
                f"{miss.generation}; the missing evaluation cannot be "
                "reconstructed."
            )
        task = task_by_id.get(miss.task_id)
        if task is None:
            raise RecoveryRefused(
                f"Missing task {miss.task_id!r} is not part of T6."
            )

        expected_key = _cache_key_for(
            miss.agent_id, genome, task, settings
        )
        if expected_key != miss.cache_key:
            raise RecoveryRefused(
                f"Reconstructed key {expected_key[:16]}... does not match "
                f"the audit-proven key {miss.cache_key[:16]}...; refusing "
                "to spend a call on an unproven request."
            )

        before = executor.execution_stats()
        result = executor.execute(
            agent_id=miss.agent_id, genome=genome, task=task
        )
        after = executor.execution_stats()

        if not result.success:
            raise RecoveryRefused(
                f"Recovery call for key {miss.cache_key[:16]}... failed: "
                f"{result.error!r}. A failed recovery never writes "
                "result.json."
            )

        cache_now = json.loads(paths.cache_path.read_text(encoding="utf-8"))
        if miss.cache_key not in cache_now:
            raise RecoveryRefused(
                "The recovered response was not stored under the "
                f"audit-proven key {miss.cache_key[:16]}..."
            )
        if after["cache_misses"] - before["cache_misses"] != 1:
            raise RecoveryRefused(
                "The recovery call was not a cache miss on the preserved "
                "attempt-1 cache; accounting cannot be established."
            )
        if after["cache_hits"] - before["cache_hits"] != 0:
            raise RecoveryRefused(
                "A recovery call was served from cache; it was expected "
                "to execute provider work."
            )
        if after["budget_used_calls"] - before["budget_used_calls"] != 1:
            raise RecoveryRefused(
                "A recovery call did not charge exactly one unit of the "
                "never-reset budget."
            )

        latency = after.get("latency") or {}
        before_latency = before.get("latency") or {}
        total_ms = latency.get("total_ms")
        before_total_ms = before_latency.get("total_ms")
        latency_ms = (
            round(float(total_ms) - float(before_total_ms), 3)
            if isinstance(total_ms, (int, float))
            and isinstance(before_total_ms, (int, float))
            else None
        )

        executed.append(
            {
                "generation": miss.generation,
                "agent_id": miss.agent_id,
                "task_id": miss.task_id,
                "cache_key": miss.cache_key,
                "latency_ms": latency_ms,
            }
        )
        if partial is not None:
            partial["recovered_keys"] = [
                entry["cache_key"] for entry in executed
            ]

    return {
        "planned": plan.missing_evaluations,
        "executed": executed,
        "executed_keys": [entry["cache_key"] for entry in executed],
    }


# ---------------------------------------------------------------------------
# Phase B — selection-invariance audit
# ---------------------------------------------------------------------------


class InvarianceAudit(BaseModel):
    """Result of the corrected-score selection-invariance comparison."""

    model_config = ConfigDict(frozen=True)

    invariant: bool
    generations_compared: int
    population_fingerprints_equal: bool
    best_agent_ids_equal: bool
    diversities_equal: bool
    attempt_1_progression: list[dict]
    corrected_progression: list[dict]
    changed_generations: list[int]
    corrected_audit: ReplayAudit
    evidence: str


@dataclass(frozen=True)
class InvarianceOutcome:
    """The invariance verdict plus the corrected replay's generations."""

    audit: InvarianceAudit
    generations: list  # GenerationResult objects of the corrected replay


def selection_invariance_audit(
    evidence: RecoveryEvidence,
    attempt1: ReplayAudit,
    *,
    settings: LLMSettings,
) -> InvarianceOutcome:
    """
    Phase B: replay the *corrected* trajectory and require it to match.

    Zero provider calls. The cache now holds every response, so the
    replay executes no missing evaluation; its scores are the corrected
    ones. Attempt 1's recorded trajectory is certified only if the
    corrected replay reproduces the same per-generation populations, the
    same best agents and the same diversities.
    """
    cache_now = json.loads(
        evidence.paths.cache_path.read_text(encoding="utf-8")
    )
    # Exact expected size: the preserved entries plus one response per
    # distinct missing key (never more, never fewer).
    expected = len(evidence.cache_entries) + len(
        {miss.cache_key for miss in attempt1.misses}
    )
    if len(cache_now) != expected:
        raise RecoveryRefused(
            f"Cache holds {len(cache_now)} entries, expected {expected}; "
            "recovery may only add the missing responses."
        )

    outcome = _replay(evidence, cache_now, settings=settings)
    corrected = outcome.audit
    if corrected.misses:
        raise RecoveryRefused(
            "Selection invariance failed: with the recovered scores the "
            f"corrected replay needs {len(corrected.misses)} evaluation(s) "
            "attempt 1 never made (correcting the missing scores changed "
            "the trajectory — the recorded run cannot be certified as what "
            "a complete run would have produced); no result is written."
        )

    populations_equal = (
        corrected.population_fingerprints == attempt1.population_fingerprints
    )
    best_equal = corrected.best_agent_ids == attempt1.best_agent_ids
    diversities_equal = corrected.diversities == attempt1.diversities
    invariant = populations_equal and best_equal and diversities_equal

    changed = [
        index
        for index, (before, after) in enumerate(
            zip(attempt1.progression, corrected.progression)
        )
        if before != after
    ]

    if not invariant:
        raise RecoveryRefused(
            "Selection invariance failed: correcting the missing scores "
            "changed the trajectory (populations "
            f"{'match' if populations_equal else 'DIVERGED'}, best "
            f"agents {'match' if best_equal else 'DIVERGED'}). Attempt 1's "
            "recorded trajectory cannot be certified as what a complete "
            "run would have produced, so no result is written."
        )

    return InvarianceOutcome(
        audit=InvarianceAudit(
            invariant=True,
            generations_compared=len(corrected.progression),
            population_fingerprints_equal=populations_equal,
            best_agent_ids_equal=best_equal,
            diversities_equal=diversities_equal,
            attempt_1_progression=list(attempt1.progression),
            corrected_progression=list(corrected.progression),
            changed_generations=changed,
            corrected_audit=corrected,
            evidence=(
                f"Zero-call replay over the completed cache reproduced "
                f"attempt 1's per-generation population fingerprints, best "
                f"agents and diversities exactly across "
                f"{len(corrected.progression)} generations, so the "
                "corrected scores would not have changed any elite, "
                "tournament winner or offspring."
            ),
        ),
        generations=list(outcome.result.generations),
    )


# ---------------------------------------------------------------------------
# Sheet
# ---------------------------------------------------------------------------


def recovery_sheet(
    evidence: RecoveryEvidence,
    plan: RecoveryPlan | None = None,
    *,
    authorization: dict | None = None,
) -> dict:
    """The complete §25 recovery sheet, never abbreviated."""

    arm = evidence.arm
    guardrails = e16_execution_config(arm)
    recorded = evidence.failure_payload["llm_execution"]

    sheet: dict = {
        "batch": E16_AUTHORIZATION_BATCH,
        "experiment": E16_BATCH,
        "sheet_section": RECOVERY_SHEET,
        "parent_sheet_section": E16_SHEET_SECTION,
        "status": "RECOVERY_PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "experiment_purpose": (
            "E16: recover the incomplete llama3_2 arm of the cross-model "
            "pair so the pre-registered cross-model comparison can be "
            "answered with two completed arms"
        ),
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": arm.model,
        "arm_id": arm.arm_id,
        "role": arm.role,
        "label": arm.spec.label,
        "output": f"{arm.output_dir}/",
        "cache_path": arm.cache_path,
        "benchmark_path": BENCHMARK_PATH,
        "task_set": "T6",
        "tasks": list(T6_TASK_IDS),
        "task_count": len(T6_TASK_IDS),
        "population": arm.spec.population,
        "generations": arm.spec.generations,
        "seed": arm.spec.seed,
        "temperature_min": DEFAULT_TEMPERATURE_MIN,
        "temperature_max": DEFAULT_TEMPERATURE_MAX,
        "tournament_size": DEFAULT_TOURNAMENT_SIZE,
        "mutation_strategy": arm.spec.mutation_strategy,
        "mutation_rate": arm.spec.mutation_rate,
        "crossover": arm.spec.crossover,
        "diversity_recording": arm.spec.record_diversity,
        "diversity_preservation": arm.spec.diversity_preservation,
        "lineage_recording": arm.spec.record_lineage,
        "elite_count": arm.spec.elite_count,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "max_retries": DEFAULT_MAX_RETRIES,
        "cache": True,
        "cache_policy": (
            "ON — the preserved attempt-1 cache, extended only by the "
            "recovered responses; never shared with another arm or model"
        ),
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
        "maximum_calls": guardrails.max_calls,
        "expected_calls": E16_EXPECTED_CALLS_PER_ARM,
        "fingerprint": control_fingerprint(arm.spec, model=arm.model),
        "attempt_1": {
            "sheet_section": E16_SHEET_SECTION,
            "status": "INCOMPLETE_NOT_COMPLETED",
            "failure_file": evidence.paths.failure_path.name,
            "successful_calls": recorded.get("successful_calls"),
            "failed_calls": recorded.get("failed_calls"),
            "retries": recorded.get("retries"),
            "budget_used_calls": recorded.get("budget_used_calls"),
            "budget_max_calls": recorded.get("budget_max_calls"),
            "budget_remaining": recorded.get("budget_remaining"),
            "generations_completed": (
                evidence.failure_payload.get("partial") or {}
            ).get("generations_completed"),
            "cache_entries": len(evidence.cache_entries),
            "result_written": False,
        },
        "llm_guardrails": guardrails.model_dump(),
        "confirmation": {
            "string": E16_RECOVERY_CONFIRMATION,
            "typed_in_session": bool(
                (authorization or {}).get("user_confirmation_received")
            ),
            "granted": bool((authorization or {}).get("granted")),
        },
    }

    if plan is not None:
        sheet["planned_recovery"] = {
            "missing_evaluations": plan.missing_evaluations,
            "missing": [miss.model_dump() for miss in plan.missing],
            "planned_new_calls": plan.missing_evaluations,
            "planned_maximum_calls": plan.planned_maximum_calls,
            "budget_remaining_before": plan.budget_remaining_before,
            "expected_budget_used_after": plan.expected_budget_used_after,
            "generations_with_misses": plan.generations_with_misses,
            "selection_invariance_required": (
                plan.misses_in_final_generation
                < plan.failed_replay_misses
            ),
        }
    return sheet


# ---------------------------------------------------------------------------
# Recovery execution (gated by the driver)
# ---------------------------------------------------------------------------


def run_e16_recovery(
    *,
    root: Path,
    executor: LLMExecutor,
    authorization: dict,
) -> dict:
    """
    Execute the authorized recovery and persist ``result.json``.

    Fail-closed at every step: authorization, evidence, offline replay,
    safety plan, seeded budget, Phase A calls, this-run validation,
    Phase B selection invariance, artifact preservation. Any failure
    after seeding writes ``recovery_failure.json`` (never
    ``failure.json``) and re-raises without a result.
    """
    granted = bool(authorization.get("granted"))
    confirmation = str(authorization.get("confirmation_string") or "")
    received = str(authorization.get("user_confirmation_received") or "")
    if not granted:
        raise RecoveryRefused(
            "Recovery requires a granted §25 authorization "
            "(granted=True was not set)."
        )
    if confirmation != E16_RECOVERY_CONFIRMATION:
        raise RecoveryRefused(
            "authorization confirmation_string is not the exact §25 "
            "e16 llama3_2 recovery string."
        )
    if received.strip() != E16_RECOVERY_CONFIRMATION:
        raise RecoveryRefused(
            "The exact §25 confirmation string was not received in this "
            "session."
        )

    evidence = load_e16_recovery_evidence(root)
    attempt1_outcome = offline_replay_outcome(
        evidence, settings=executor.settings
    )
    attempt1 = attempt1_outcome.audit
    plan = check_recovery_safety(evidence, attempt1)
    historical_block = seed_recovery_executor(executor, evidence, plan)
    historical_block["recovery_status"] = "EXECUTED"

    arm = evidence.arm
    paths = evidence.paths
    sheet = recovery_sheet(evidence, plan, authorization=authorization)
    guardrails = arm_guardrails(arm.spec, str(paths.cache_path))

    failure_md5_before = _md5_file(paths.failure_path)
    config_md5_before = _md5_file(paths.config_path)
    cache_before = dict(evidence.cache_entries)

    partial: dict = {
        "recovery_phase": "starting",
        "attempt_1_generations_completed": (
            evidence.failure_payload.get("partial") or {}
        ).get("generations_completed"),
        "recovered_keys": [],
    }
    phase = "probe"
    try:
        tasks = load_e16_tasks()
        if [task.id for task in tasks] != list(T6_TASK_IDS):
            raise RecoveryRefused("Task set is not exactly T6.")

        # The probe key is preserved: this is a cache hit, no new call.
        b2._probe(executor, sheet, arm.model, tasks)
        partial["recovery_phase"] = "probe_completed"
        b2._write_state(
            paths, "probe_completed", experiment=E16_BATCH,
            arm_id=arm.arm_id, recovery=True,
        )

        phase = "execution"
        b2._write_state(
            paths, "execution_started", experiment=E16_BATCH,
            arm_id=arm.arm_id, recovery=True,
        )
        # Phase A reconstructs genomes from attempt 1's own trajectory
        # (the pre-recovery replay computed above, with misses scoring
        # zero) and executes only the missing provider work.
        execution_block = execute_missing_evaluations(
            evidence=evidence,
            audit=attempt1,
            plan=plan,
            executor=executor,
            settings=executor.settings,
            outcome=attempt1_outcome,
            partial=partial,
        )
        partial["recovery_phase"] = "execution_completed"

        phase = "validation"
        stats = b2._executor_stats(executor)
        validate_execution_stats(stats, error_type=RecoveryRefused)

        if stats.get("recovery_run_successful_calls") != (
            plan.missing_evaluations
        ):
            raise RecoveryRefused(
                "Recovery executed "
                f"{stats.get('recovery_run_successful_calls')} new "
                f"successful calls; exactly {plan.missing_evaluations} "
                "missing evaluations were expected."
            )
        if stats.get("cache_misses") != plan.missing_evaluations:
            raise RecoveryRefused(
                f"Replay was not cache-exact: {stats.get('cache_misses')} "
                f"cache misses, expected {plan.missing_evaluations}."
            )
        if stats.get("cache_hits") != 1:  # the preserved probe
            raise RecoveryRefused(
                f"Recovery cache hits {stats.get('cache_hits')} != 1 "
                "(the preserved probe)."
            )
        if stats["successful_calls"] != (
            plan.prior_successful_calls + plan.missing_evaluations
        ):
            raise RecoveryRefused("Combined successful-call accounting broke.")
        if stats["budget_used_calls"] != plan.expected_budget_used_after:
            raise RecoveryRefused(
                f"Budget used {stats['budget_used_calls']} != expected "
                f"{plan.expected_budget_used_after}."
            )
        if stats["budget_used_calls"] > plan.budget_max_calls:
            raise RecoveryRefused(
                "Recovery exceeded the original 99-call ceiling."
            )
        if stats.get("failed_calls", 0) != 0:
            raise RecoveryRefused("Recovery-run failed_calls must be 0.")
        if stats.get("prior_usage_seeded") is not True:
            raise RecoveryRefused("Executor prior usage was not seeded.")
        if stats.get("retries", 0) != 0:
            raise RecoveryRefused(
                "Recovery recorded retries; only clean single attempts "
                "are acceptable for exact accounting."
            )
        partial["recovery_phase"] = "validation_completed"

        # --- Phase B: selection invariance (fail closed) ------------------
        phase = "invariance"
        invariance_outcome = selection_invariance_audit(
            evidence, attempt1, settings=executor.settings
        )
        invariance = invariance_outcome.audit
        partial["recovery_phase"] = "invariance_verified"
        b2._write_state(
            paths, "invariance_verified", experiment=E16_BATCH,
            arm_id=arm.arm_id, recovery=True,
        )

        # --- validation of the corrected trajectory -----------------------
        phase = "finalize"
        generations = invariance_outcome.generations
        if len(generations) != arm.spec.generations:
            raise RecoveryRefused("Recovery did not produce every generation.")
        for generation in generations:
            if arm.spec.record_diversity and generation.diversity is None:
                raise RecoveryRefused(
                    "Diversity recording requested but a generation has "
                    "no diversity value."
                )
            if arm.spec.record_lineage and not generation.lineage:
                raise RecoveryRefused(
                    "Lineage recording requested but a generation has no "
                    "lineage records."
                )

        fitness_progression = _fitness_progression(generations)
        lineage = _lineage_summary(generations)
        best = max(entry["best_fitness"] for entry in fitness_progression)
        final = fitness_progression[-1]["best_fitness"]
        mean_last = fitness_progression[-1]["average_fitness"]
        combined = b2._combined_study_stats(stats, evidence.prior)

        # --- preservation (fail closed) -----------------------------------
        if _md5_file(paths.failure_path) != failure_md5_before:
            raise RecoveryRefused("failure.json was modified during recovery.")
        if _md5_file(paths.config_path) != config_md5_before:
            raise RecoveryRefused("config.json was modified during recovery.")
        cache_after = json.loads(paths.cache_path.read_text(encoding="utf-8"))
        for key, value in cache_before.items():
            if cache_after.get(key) != value:
                raise RecoveryRefused(
                    f"A preserved cache entry changed: {key[:16]}..."
                )
        added = set(cache_after) - set(cache_before)
        expected_added = {miss.cache_key for miss in plan.unique_missing}
        if added != expected_added:
            raise RecoveryRefused(
                f"Cache gained {len(added)} entries, expected exactly the "
                f"{len(expected_added)} recovered responses."
            )
        partial["recovery_phase"] = "preservation_verified"

        provenance = recovery_provenance(
            evidence,
            attempt1,
            plan,
            invariance={
                "invariant": invariance.invariant,
                "evidence": invariance.evidence,
            },
        )

        report = {
            "experiment": E16_BATCH,
            "batch": E16_AUTHORIZATION_BATCH,
            "arm_id": arm.arm_id,
            "arm_label": arm.spec.label,
            "status": RECOVERY_STATUS,
            "experiment_id": str(uuid.uuid4()),
            "timestamp": _now(),
            "authorization": authorization,
            "sheet": sheet,
            "arm": arm.spec.as_dict(),
            "control_fingerprint": control_fingerprint(
                arm.spec, model=arm.model
            ),
            "benchmark": benchmark_identifier(BENCHMARK_PATH),
            "configuration": {
                "model": arm.model,
                "endpoint": ENDPOINT,
                "endpoint_policy": "local_ollama_only_loopback",
                "task_set": "T6",
                "task_ids": list(T6_TASK_IDS),
                "task_count": len(tasks),
                "population": arm.spec.population,
                "generations": arm.spec.generations,
                "seed": arm.spec.seed,
                "tournament_size": DEFAULT_TOURNAMENT_SIZE,
                "mutation_strategy": arm.spec.mutation_strategy,
                "mutation_rate": arm.spec.mutation_rate,
                "frozen_genes": None,
                "crossover": arm.spec.crossover,
                "record_diversity": arm.spec.record_diversity,
                "diversity_preservation": arm.spec.diversity_preservation,
                "diversity_threshold": (
                    arm.spec.diversity_threshold
                    if arm.spec.diversity_threshold is not None else 0.5
                ),
                "immigrant_rate": (
                    arm.spec.immigrant_rate
                    if arm.spec.immigrant_rate is not None else 0.25
                ),
                "record_lineage": arm.spec.record_lineage,
                "elite_count": arm.spec.elite_count,
                "temperature_min": DEFAULT_TEMPERATURE_MIN,
                "temperature_max": DEFAULT_TEMPERATURE_MAX,
                "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "max_retries": DEFAULT_MAX_RETRIES,
                "cache": (
                    "ON (preserved attempt-1 cache, extended by exactly "
                    "the recovered responses)"
                ),
                "cache_path": arm.cache_path,
            },
            "fitness_progression": fitness_progression,
            "fitness": {
                "best": best,
                "final_generation_best": final,
                "final_generation_mean": mean_last,
                "mean_over_generations": sum(
                    entry["average_fitness"]
                    for entry in fitness_progression
                )
                / len(fitness_progression),
            },
            "diversity": [
                {
                    "generation": entry["generation"],
                    "diversity": entry["diversity"],
                    "diversity_population_size": entry[
                        "diversity_population_size"
                    ],
                }
                for entry in fitness_progression
            ],
            "lineage": lineage,
            "llm_guided_mutation": None,
            "llm_guardrails": guardrails.model_dump(),
            "llm_execution": stats,
            "llm_execution_combined": combined,
            "recovery": {
                "status": "EXECUTED",
                "sheet": RECOVERY_SHEET,
                "attempt_1": {
                    "failure_file": paths.failure_path.name,
                    "failure_md5_before": failure_md5_before,
                    "failure_md5_after": _md5_file(paths.failure_path),
                    "preserved_unchanged": True,
                    "config_md5_before": config_md5_before,
                    "config_md5_after": _md5_file(paths.config_path),
                    "recorded_at": evidence.failure_payload.get(
                        "recorded_at"
                    ),
                    "phase": evidence.failure_payload.get("phase"),
                    "error_type": evidence.failure_payload.get("error_type"),
                    "error": evidence.failure_payload.get("error"),
                    "llm_execution": evidence.failure_payload.get(
                        "llm_execution"
                    ),
                    "partial": evidence.failure_payload.get("partial"),
                    "is_completed_result": False,
                },
                "offline_replay_audit": attempt1.model_dump(),
                "plan": plan.model_dump(),
                "selection_invariance": invariance.model_dump(
                    exclude={"corrected_audit"}
                ),
                "corrected_replay_audit": invariance.corrected_audit.model_dump(
                    exclude={"progression"}
                ),
                "historical_block": historical_block,
                "phase_a_execution": execution_block,
                "provenance": provenance,
                "recovery_run": {
                    "successful_calls": stats["recovery_run_successful_calls"],
                    "failed_calls": stats["failed_calls"],
                    "cache_hits": stats["cache_hits"],
                    "cache_misses": stats["cache_misses"],
                    "budget_used_calls": stats["budget_used_calls"],
                    "budget_remaining": stats["budget_remaining"],
                },
                "preservation": {
                    "failure_json_unchanged": True,
                    "config_json_unchanged": True,
                    "original_cache_entries_preserved": len(cache_before),
                    "cache_entries_after": len(cache_after),
                    "cache_entries_added": sorted(added),
                },
                "combined_accounting": {
                    "successful_calls": combined["successful_calls"],
                    "failed_calls": combined["failed_calls"],
                    "historical_failed_calls": plan.prior_failed_calls,
                    "recovery_run_failed_calls": 0,
                    "budget_used_calls": combined["budget_used_calls"],
                    "budget_max_calls": combined["budget_max_calls"],
                    "latency_scope": combined["latency_scope"],
                    "attempt_1_latency": combined["attempt_1_latency"],
                },
                "notes": [
                    "Recovered by replaying every cached evaluation and "
                    "executing only the missing provider work.",
                    "The three missing evaluations sit in generations 0, 1 "
                    "and 2, so selection invariance was proven after "
                    "execution instead of assumed from a final-generation "
                    "miss.",
                    "Historical failure preserved in failure.json and in "
                    "this block; recovery-run failures would land in "
                    "recovery_failure.json and never in failure.json.",
                    "Attempt-1 latency/token aggregates are never merged "
                    "with recovery-run aggregates.",
                ],
            },
            "cost_convention": {
                "provider_monetary_cost": "not_applicable_local_ollama",
                "local_execution_cost": "not_measured",
            },
            "notes": [
                "E16 arm recovery: identical model, evaluator, fitness "
                "definition, task set and telemetry as the qwen1_5b arm "
                "and as E1/E2/E4.",
                "Status COMPLETED_VIA_RECOVERY distinguishes this "
                "recovered result from a fresh COMPLETED run; attempt 1 "
                "remains INCOMPLETE_NOT_COMPLETED in failure.json.",
                "Single seed (42): descriptive comparisons only, no "
                "significance claim.",
                "Never compared against historical mock data.",
            ],
        }

        partial["recovery_phase"] = "completed"
        b2.atomic_write_json(paths.result_path, report)
        b2._write_state(
            paths, "completed", experiment=E16_BATCH,
            arm_id=arm.arm_id, recovery=True,
        )
        return report

    except BaseException as error:
        # Historical records are never rewritten: a failed recovery is
        # recorded in its own file, carrying the attempt-1 payload
        # unchanged for auditability.
        recovery_failure_path = paths.output_dir / RECOVERY_FAILURE_NAME
        payload = {
            "experiment": E16_BATCH,
            "arm_id": arm.arm_id,
            "status": "RECOVERY_INCOMPLETE_NOT_COMPLETED",
            "phase": phase,
            "error_type": type(error).__name__,
            "error": str(error),
            "recorded_at": _now(),
            "llm_execution": b2._executor_stats(executor),
            "partial": dict(partial),
            "result_written": paths.result_path.exists(),
            "cache_path": str(paths.cache_path),
            "prior_attempt": evidence.failure_payload,
            "recovery_failure_record": True,
            "note": (
                "The recovery attempt did not complete. failure.json and "
                "config.json from attempt 1 are preserved unchanged; the "
                "complete attempt-1 record is carried under "
                "'prior_attempt'. The arm is never marked COMPLETED by a "
                "failed recovery, and a failed recovery is terminal (the "
                "cache may already contain recovered responses, so "
                "attempt-1's cache==successful invariant no longer "
                "holds)."
            ),
        }
        b2.atomic_write_json(recovery_failure_path, payload)
        if _md5_file(paths.failure_path) != failure_md5_before:
            raise RuntimeError(
                "failure.json changed during a failed recovery"
            ) from error
        if _md5_file(paths.config_path) != config_md5_before:
            raise RuntimeError(
                "config.json changed during a failed recovery"
            ) from error
        b2._write_state(
            paths, "failed", experiment=E16_BATCH,
            failure_phase=phase, error_type=type(error).__name__,
            recovery_failure=True,
        )
        raise


def recovery_confirmation_facts() -> dict:
    """Exact length and sha256 of the §25 confirmation string."""

    return {
        "length": len(E16_RECOVERY_CONFIRMATION),
        "sha256": hashlib.sha256(
            E16_RECOVERY_CONFIRMATION.encode("utf-8")
        ).hexdigest(),
    }
