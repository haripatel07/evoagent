"""
E11 ``e11_pop_6`` recovery audit and fail-closed recovery (engineering only).

Attempt 1 (B3A §14, executed 2026-09-28) recorded ``failure.json``:
71 successful / 1 failed / 72-of-111 provider calls used, all three
generations evaluated, and validation rejected the run because exactly
one provider call failed with a non-retryable 60 s ``TimeoutError``.
No ``result.json`` exists; the arm is INCOMPLETE.

This module does three things:

1. **Evidence audit** (``load_e11_pop6_evidence``): proves the attempt-1
   arithmetic from on-disk artifacts only — ``config.json``,
   ``failure.json`` and the preserved cache — with internal
   cross-checks (budget invariant, cache-entry count == successes,
   honest incomplete status, no result).
2. **Offline replay audit** (``offline_replay_audit``): replays the
   whole evolution deterministically against the preserved cache with
   **zero provider calls**, reproducing ``failure.json``'s recorded
   fitness progression exactly and pinning the single missing
   evaluation (generation / individual / task / cache key).
3. **Fail-closed recovery** (``run_e11_pop6_recovery``): refuses to run
   unless exact accounting can be established; otherwise pre-charges the
   prior usage (budget never reset), executes only the missing provider
   work under the original 111-call ceiling, validates this-run stats
   with the unchanged ``validate_execution_stats``, and writes a
   ``result.json`` with status ``COMPLETED_VIA_RECOVERY``.

Recovery is **PREPARED / NOT EXECUTED** here: ``scripts/
run_e11_pop6_recovery.py`` stays gated closed until a fresh in-session
confirmation of the exact §15 string in ``docs/authorization.md``.

Fail-closed rules:
  * ``failure.json`` and ``config.json`` are never rewritten; the 71
    original cache entries are never modified (the missing response may
    be *added*); a failed recovery writes ``recovery_failure.json`` only
  * prior usage is pre-charged via ``seed_prior_usage`` — the 111-call
    ceiling is never reset or extended
  * offline replay must reproduce the recorded progression bit-exactly;
    exactly one evaluation may be missing, and it must sit in the
    **final** generation (no selection is downstream of the corrected
    score), otherwise exact accounting cannot be established
  * ``validate_execution_stats`` is applied unchanged to this-run stats
    (this-run ``failed_calls`` must be 0)
  * historical failures stay separate from recovery-run failures
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from evoagent.agents.agent import Agent
from evoagent.agents.executor import AgentExecutionResult
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.agents.prompts import build_system_prompt, build_user_prompt
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.factory import PopulationFactory
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3_BATCH,
    BENCHMARK_PATH,
    CLOUD_FALLBACK,
    DEFAULT_MAX_RETRIES,
    DEFAULT_TEMPERATURE_MAX,
    DEFAULT_TEMPERATURE_MIN,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_TOURNAMENT_SIZE,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    T6_TASK_IDS,
    ArmSpec,
    _build_engine,
    _execute_evolution,
    _fitness_progression,
    _lineage_summary,
    _now,
    arm_experiment_config,
    arm_guardrails,
    arm_sheet,
    benchmark_identifier,
    control_fingerprint,
    get_arm,
    load_t6_tasks,
)
from evoagent.experiments.runner_support import validate_execution_stats
from evoagent.llm.cache import cache_key
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

E11_POP6_ARM_ID = "e11_pop_6"
RECOVERY_STATUS = "COMPLETED_VIA_RECOVERY"
RECOVERY_FAILURE_NAME = "recovery_failure.json"
RECOVERY_SHEET = "docs/authorization.md §15"

# Retry headroom planned for the recovery run: the missing evaluation
# plus the arm's max_retries allowance, all measured against the
# never-reset original ceiling.
RECOVERY_RETRY_HEADROOM = DEFAULT_MAX_RETRIES

# Exact confirmation string for §15; byte-identical text must appear in
# docs/authorization.md and be typed in the session that executes.
E11_POP6_RECOVERY_CONFIRMATION = (
    "I authorize this exact e11_pop_6 recovery execution described in "
    "docs/authorization.md §15. This is the recovery of the previously "
    "authorized B3A (§14) e11_pop_6 arm — not a new experiment, not a "
    "fresh 111-call rerun, and not an authorization for any other arm or "
    "batch. Provider: local Ollama only; Endpoint: "
    "http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 "
    "exactly (instr_001, reas_001, struct_001, ver_001, plan_001, "
    "code_001) from benchmarks/research_tasks.yaml; Population: 6; "
    "Generations: 3; Seed: 42; Tournament size: 3; Elite count: 1; "
    "Mutation: independent at rate 0.2; Crossover: false; Diversity "
    "recording: true; Diversity preservation: false; Lineage recording: "
    "true; Temperature range: 0.0-1.0; Timeout: 60 seconds; Max retries: "
    "2; Cache: ON at results/final/e11_popsize/pop_6/"
    "e11_pop_6_cache.json (71 preserved entries). Attempt 1 (§14) "
    "accounting from failure.json: successful calls 71; failed calls 1 "
    "(non-retryable TimeoutError, message \"timed out\", attempt 1, "
    "timestamp 2026-09-28T07:00:40.470156+00:00, preserved verbatim); "
    "retries 0; budget used 72 of the original maximum 111; remaining "
    "39; the 111-call ceiling never resets. Offline cache replay proves "
    "the trajectory exactly: 108 engine evaluations (6 population x 6 "
    "tasks x 3 generations) plus 1 probe, 107 engine cache hits plus 1 "
    "probe hit, and exactly one missing evaluation — generation 2 (the "
    "final generation), individual agent_002, task struct_001, cache key "
    "222e492bd3292bbe359eb9c84219b8d23ce1a06b37944b45efe48d186777de75 "
    "— and the recorded fitness progression in failure.json is "
    "reproduced bit-exactly. Recovery may: replay all cached evaluations "
    "and the probe from the preserved cache, execute only the missing "
    "provider work (expected 1 new call; planned maximum 3 with retry "
    "headroom), validate this-run statistics, and write the final "
    "result.json with status COMPLETED_VIA_RECOVERY. Preserved and never "
    "overwritten, rewritten or deleted: failure.json, config.json, and "
    "the 71 original cache entries (only the single missing response may "
    "be added to the cache); a failed recovery writes "
    "recovery_failure.json only and never marks the arm COMPLETED. "
    "validate_execution_stats is applied unchanged to this-run stats "
    "(this-run failed_calls must be 0); combined accounting after a "
    "successful recovery must equal 73 of 111 and may never exceed 111. "
    "Attempt-1 latency and token aggregates stay in failure.json, are "
    "never merged with recovery-run aggregates, and are never invented. "
    "Cloud fallback FORBIDDEN; paid API fallback FORBIDDEN; no fresh "
    "rerun; no budget reset; no Group B execution; no E8 execution; no "
    "B4 execution. I authorize this exact e11_pop_6 recovery execution."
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
    arm: ArmSpec
    paths: b2.RunPaths
    config_payload: dict
    failure_payload: dict
    prior: b2.PriorAttempt
    cache_entries: dict[str, str]


def _md5_file(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def load_e11_pop6_evidence(root: Path) -> RecoveryEvidence:
    """
    Fail-closed evidence load for the ``e11_pop_6`` attempt-1 artifacts.

    Every check is a cross-check between independent artifacts; any
    inconsistency raises :class:`RecoveryRefused` instead of guessing.
    """
    root = Path(root)
    arm = get_arm(E11_POP6_ARM_ID)
    paths = b2.RunPaths.build(root / arm.output_dir, arm.cache_name or "x")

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

    config_payload = json.loads(paths.config_path.read_text(encoding="utf-8"))
    if config_payload.get("status") != "PREPARED_NOT_EXECUTED":
        raise RecoveryRefused(
            "config.json must be the untouched pre-execution record; got "
            f"status {config_payload.get('status')!r}."
        )
    stored_guardrails = config_payload.get("llm_guardrails") or {}
    expected_guardrails = arm_guardrails(arm, str(paths.cache_path))
    if stored_guardrails.get("max_calls") != expected_guardrails.max_calls:
        raise RecoveryRefused(
            "config.json guardrail max_calls "
            f"{stored_guardrails.get('max_calls')} != arm ceiling "
            f"{expected_guardrails.max_calls}; the ceiling never changes."
        )
    stored_cache = Path(str(stored_guardrails.get("cache_path") or ""))
    if stored_cache.resolve() != paths.cache_path.resolve():
        raise RecoveryRefused(
            "config.json cache_path does not match the run cache path; "
            "recovery must target the preserved attempt-1 cache."
        )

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
            f"Expected validation-phase rejection, got {failure.get('phase')!r}."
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
            f"Expected 0 retries for the recorded non-retryable failure, "
            f"got {retries}."
        )
    if any(event.get("retryable") for event in events):
        raise RecoveryRefused(
            "Recorded failure event is retryable; attempt-1 accounting "
            "assumptions do not hold."
        )
    if events[0].get("error_class") != "TimeoutError":
        raise RecoveryRefused(
            "Attempt-1 failure event is not the recorded TimeoutError; "
            f"got {events[0].get('error_class')!r}."
        )

    partial = failure.get("partial") or {}
    if int(partial.get("generations_completed", -1)) != arm.generations:
        raise RecoveryRefused(
            "Attempt-1 did not complete every generation before the "
            "validation rejection; replay assumptions do not hold."
        )
    progression = partial.get("fitness_progression") or []
    if len(progression) != arm.generations:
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

    # Full PriorAttempt validation (status, invariant, ceiling, cache count).
    prior = b2.load_prior_attempt(
        paths, experiment=arm.experiment, expected_max=maximum
    )

    return RecoveryEvidence(
        root=root,
        arm=arm,
        paths=paths,
        config_payload=config_payload,
        failure_payload=failure,
        prior=prior,
        cache_entries=cache_entries,
    )


# ---------------------------------------------------------------------------
# Offline replay audit
# ---------------------------------------------------------------------------


class ReplayMiss(BaseModel):
    """One evaluation with no cached response."""

    model_config = ConfigDict(frozen=True)

    generation: int
    agent_id: str
    task_id: str
    cache_key: str = Field(min_length=64, max_length=64)


class ReplayAudit(BaseModel):
    """Result of the zero-provider-call trajectory replay."""

    model_config = ConfigDict(frozen=True)

    probe_key: str
    probe_cached: bool
    probe_equals_first_engine_key: bool
    engine_lookups: int
    expected_engine_lookups: int
    engine_hits: int
    misses: list[ReplayMiss]
    generations_replayed: int
    progression_exact_match: bool


class _CacheOnlyExecutor:
    """Answers every lookup from the preserved cache; never calls a provider."""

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
        # Reproduce the historical outcome of the timed-out call:
        # run_agent caught the exception -> success=False, output="".
        return AgentExecutionResult(
            agent_id=agent_id,
            task_id=task.id,
            output="",
            success=False,
            error="offline replay: no cached response for this key",
        )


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
    and the evaluation whose key has no cached response is the
    historical timeout.
    """
    arm = evidence.arm
    config = arm_experiment_config(arm)
    tasks = load_t6_tasks()
    if [task.id for task in tasks] != list(T6_TASK_IDS):
        raise RecoveryRefused("Replay task set is not exactly T6.")

    executor = _CacheOnlyExecutor(evidence.cache_entries, settings)

    # Probe key: same factory/slot the driver's probe used.
    probe_population = PopulationFactory(
        seed=int(config.seed),
        model=config.model,
        temperature_min=float(config.temperature_min),
        temperature_max=float(config.temperature_max),
    ).create(size=1)
    probe_agent = Agent.from_genome(
        "experiment_probe", probe_population.individuals[0].genome
    )
    probe_cfg = probe_agent.config
    probe_max_tokens = (
        probe_cfg.max_tokens
        if probe_cfg.max_tokens is not None
        else settings.default_max_tokens
    )
    probe_key = cache_key(
        model=probe_cfg.model,
        system_prompt=build_system_prompt(probe_cfg),
        user_prompt=build_user_prompt(tasks[0]),
        temperature=probe_cfg.temperature,
        max_tokens=probe_max_tokens,
    )

    engine = _build_engine(arm, config, executor)
    original_evaluate = engine._evaluate_population

    def _tagged_evaluate(population_, tasks_):
        executor.generation = population_.generation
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
        generations=arm.generations,
    )

    replay_progression = [
        {
            "generation": generation.generation,
            "best_fitness": generation.best_fitness,
            "average_fitness": generation.average_fitness,
            "diversity": generation.diversity,
        }
        for generation in result.generations
    ]
    recorded = evidence.failure_payload["partial"]["fitness_progression"]

    expected_lookups = (
        arm.population * len(tasks) * arm.generations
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

    return ReplayAudit(
        probe_key=probe_key,
        probe_cached=probe_key in evidence.cache_entries,
        probe_equals_first_engine_key=bool(executor.lookups)
        and executor.lookups[0]["cache_key"] == probe_key,
        engine_lookups=len(executor.lookups),
        expected_engine_lookups=expected_lookups,
        engine_hits=sum(1 for entry in executor.lookups if entry["hit"]),
        misses=misses,
        generations_replayed=len(result.generations),
        progression_exact_match=replay_progression == recorded,
    )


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
    missing_evaluations: int
    missing: ReplayMiss
    retry_headroom: int
    planned_new_calls: int
    engine_lookups: int
    engine_cache_hits_expected: int
    probe_cache_hit_expected: bool
    expected_budget_used_after: int


def check_recovery_safety(
    evidence: RecoveryEvidence,
    audit: ReplayAudit,
    *,
    retry_headroom: int = RECOVERY_RETRY_HEADROOM,
) -> RecoveryPlan:
    """
    Fail closed unless exact accounting can be established.

    Rules: the replay must reproduce the recorded progression; the probe
    must be cached; exactly one evaluation may be missing; it must sit
    in the final generation; and the planned calls (missing + retry
    headroom) must fit in the remaining budget under the original
    ceiling.
    """
    if not audit.progression_exact_match:
        raise RecoveryRefused(
            "Offline replay did not reproduce failure.json's fitness "
            "progression exactly; the trajectory is not provable, so "
            "recovery is refused."
        )
    if audit.generations_replayed != evidence.arm.generations:
        raise RecoveryRefused(
            "Replay generation count does not match the arm configuration."
        )
    if audit.engine_lookups != audit.expected_engine_lookups:
        raise RecoveryRefused("Replay lookup arithmetic is inconsistent.")
    if not audit.probe_cached:
        raise RecoveryRefused(
            "Attempt-1's probe response is missing from the preserved "
            "cache; more than one item of provider work is missing and "
            "exact accounting cannot be established."
        )
    if not audit.probe_equals_first_engine_key:
        raise RecoveryRefused(
            "Probe key does not match the first engine evaluation key; "
            "replay assumptions do not hold."
        )
    if len(audit.misses) != 1:
        raise RecoveryRefused(
            "Exact accounting requires exactly one missing evaluation; "
            f"replay found {len(audit.misses)}."
        )

    missing = audit.misses[0]
    final_generation = evidence.arm.generations - 1
    if missing.generation != final_generation:
        raise RecoveryRefused(
            f"The missing evaluation is in generation {missing.generation}, "
            f"not the final generation ({final_generation}). Correcting "
            "its score would change downstream selection, so exact "
            "accounting cannot be established; recovery is refused."
        )

    prior_successful = evidence.prior.successful_calls
    prior_failed = evidence.prior.failed_calls
    prior_used = evidence.prior.budget_used_calls
    maximum = evidence.prior.budget_max_calls
    remaining = maximum - prior_used
    if remaining <= 0:
        raise RecoveryRefused(
            "No remaining budget under the original ceiling; the budget "
            "is never reset to make room."
        )
    planned = len(audit.misses) + retry_headroom
    if planned > remaining:
        raise RecoveryRefused(
            f"Planned recovery calls ({planned} = {len(audit.misses)} "
            f"missing + {retry_headroom} retry headroom) exceed remaining "
            f"budget ({remaining} of {maximum})."
        )

    engine_hits = audit.engine_lookups - len(audit.misses)
    return RecoveryPlan(
        prior_successful_calls=prior_successful,
        prior_failed_calls=prior_failed,
        prior_budget_used=prior_used,
        budget_max_calls=maximum,
        budget_remaining_before=remaining,
        missing_evaluations=len(audit.misses),
        missing=missing,
        retry_headroom=retry_headroom,
        planned_new_calls=planned,
        engine_lookups=audit.engine_lookups,
        engine_cache_hits_expected=engine_hits,
        probe_cache_hit_expected=True,
        expected_budget_used_after=prior_used + len(audit.misses),
    )


def audit_answers(
    evidence: RecoveryEvidence,
    audit: ReplayAudit,
    plan: RecoveryPlan,
) -> dict:
    """
    The recovery-audit questions with explicit provenance labels.

    PROVEN        — directly observed in a preserved artifact
    RECONSTRUCTED — derived by a documented rule from proven inputs
                    (offline replay is a demonstration, not a guess)
    UNKNOWN       — not recoverable; never invented
    """
    stats = evidence.failure_payload["llm_execution"]
    event = stats["failure_events"][0]
    return {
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
                "failure.json failure_events: exactly 1 non-retryable "
                f"{event['error_class']} at {event['timestamp']}."
            ),
        },
        "3_retries": {
            "value": stats["retries"],
            "provenance": "PROVEN",
            "evidence": (
                "failure.json llm_execution.retries == 0; at attempt-1 "
                "time the client treated bare TimeoutError as "
                "non-retryable (the defect, later fixed), so the "
                "single failed call was never retried."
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
            "value": plan.missing.model_dump(),
            "provenance": "RECONSTRUCTED (offline replay demonstration)",
            "evidence": (
                "The key has no cached response (cache is successes-only), "
                "and a deterministic replay of all 108 engine evaluations "
                "against the preserved cache reproduces failure.json's "
                "progression bit-exactly with that single miss."
            ),
        },
        "6_only_missing_evaluation": {
            "value": plan.missing_evaluations,
            "provenance": "PROVEN + offline replay demonstration",
            "evidence": (
                "failure.json: exactly 1 failed call (never cached); "
                f"replay: {audit.engine_lookups} lookups, "
                f"{audit.engine_hits} hits, {len(audit.misses)} misses; "
                "probe key present."
            ),
        },
        "7_replayable": {
            "value": audit.progression_exact_match
            and audit.probe_cached
            and audit.engine_lookups == audit.expected_engine_lookups,
            "provenance": "PROVEN (offline replay demonstration)",
            "evidence": (
                "Zero-provider replay served every evaluation but the "
                "missing one from the preserved cache and reproduced the "
                "recorded fitness progression exactly."
            ),
        },
        "8_safe_recovery_feasible": {
            "value": True,
            "provenance": "RECONSTRUCTED",
            "evidence": (
                f"The single missing evaluation is in the final "
                f"generation (no selection downstream of the corrected "
                f"score); planned {plan.planned_new_calls} new calls fit "
                f"in {plan.budget_remaining_before} remaining under the "
                "original 111-call ceiling; this-run validation requires "
                "0 failed calls; failure.json/config.json stay untouched."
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
    rejects *new* failures; the historical failure is reported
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
    if not execution.use_cache:
        raise RecoveryRefused("Recovery requires the preserved cache (ON).")
    if Path(str(execution.cache_path or "")).resolve() != (
        evidence.paths.cache_path.resolve()
    ):
        raise RecoveryRefused(
            "Executor cache path does not match the preserved attempt-1 "
            "cache; recovery must reuse it unchanged."
        )

    executor.seed_prior_usage(
        prior_successful_calls=plan.prior_successful_calls,
        prior_failed_calls=plan.prior_failed_calls,
        prior_budget_used=plan.prior_budget_used,
        accounting_reserve_calls=0,
        reason=(
            "e11_pop_6 §15 recovery: attempt-1 usage pre-charged so the "
            "111-call ceiling is never reset."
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
        "historical_failure_event": (failure["llm_execution"][
            "failure_events"
        ]),
        "historical_partial": failure.get("partial"),
        "prior_successful_calls": plan.prior_successful_calls,
        "prior_failed_calls": plan.prior_failed_calls,
        "prior_budget_used": plan.prior_budget_used,
        "budget_max_calls": plan.budget_max_calls,
        "budget_remaining_before": plan.budget_remaining_before,
        "notes": [
            "Prior usage is pre-charged, never reset or decreased.",
            "Historical failure stays in failure.json and is reported "
            "separately from recovery-run failures.",
            "Recovery-run failed_calls must be 0 for validation; a new "
            "failure refuses the result.",
        ],
    }


# ---------------------------------------------------------------------------
# Recovery execution (gated by the driver)
# ---------------------------------------------------------------------------


def run_e11_pop6_recovery(
    *,
    root: Path,
    executor: LLMExecutor,
    authorization: dict,
) -> dict:
    """
    Execute the authorized recovery and persist ``result.json``.

    Fail-closed at every step: authorization, evidence, offline replay,
    safety plan, seeded budget, this-run validation, exact recovery-call
    accounting, artifact preservation. Any failure writes
    ``recovery_failure.json`` (never ``failure.json``) and re-raises
    without a result.
    """
    granted = bool(authorization.get("granted"))
    confirmation = str(authorization.get("confirmation_string") or "")
    received = str(authorization.get("user_confirmation_received") or "")
    if not granted:
        raise RecoveryRefused(
            "Recovery requires a granted §15 authorization "
            "(granted=True was not set)."
        )
    if confirmation != E11_POP6_RECOVERY_CONFIRMATION:
        raise RecoveryRefused(
            "authorization confirmation_string is not the exact §15 "
            "e11_pop_6 recovery string."
        )
    if received.strip() != E11_POP6_RECOVERY_CONFIRMATION:
        raise RecoveryRefused(
            "The exact §15 confirmation string was not received in this "
            "session."
        )

    evidence = load_e11_pop6_evidence(root)
    audit = offline_replay_audit(evidence, settings=executor.settings)
    plan = check_recovery_safety(evidence, audit)
    historical_block = seed_recovery_executor(executor, evidence, plan)

    arm = evidence.arm
    paths = evidence.paths
    sheet = arm_sheet(arm)
    guardrails = arm_guardrails(arm, str(paths.cache_path))

    failure_md5_before = _md5_file(paths.failure_path)
    config_md5_before = _md5_file(paths.config_path)
    cache_before = dict(evidence.cache_entries)

    partial: dict = {"generations_completed": 0, "fitness_progression": []}
    phase = "probe"
    try:
        config = arm_experiment_config(arm)
        tasks = load_t6_tasks()
        if [task.id for task in tasks] != list(T6_TASK_IDS):
            raise RecoveryRefused("Task set is not exactly T6.")

        # The probe key is preserved: this is a cache hit, no new call.
        b2._probe(executor, sheet, MODEL, tasks)
        b2._write_state(
            paths, "probe_completed", experiment=arm.experiment,
            arm_id=arm.arm_id, recovery=True,
        )

        phase = "execution"
        b2._write_state(
            paths, "execution_started", experiment=arm.experiment,
            arm_id=arm.arm_id, recovery=True,
        )
        result, _, _ = _execute_evolution(
            arm,
            config,
            executor,
            tasks,
            paths=paths,
            partial=partial,
            authorization=authorization,
        )

        phase = "validation"
        stats = b2._executor_stats(executor)
        validate_execution_stats(stats, error_type=RecoveryRefused)

        # --- exact recovery accounting (fail closed) ----------------------
        if stats.get("recovery_run_successful_calls") != (
            plan.missing_evaluations
        ):
            raise RecoveryRefused(
                "Recovery executed "
                f"{stats.get('recovery_run_successful_calls')} new "
                f"successful calls; exactly {plan.missing_evaluations} "
                "missing evaluation was expected."
            )
        if stats.get("cache_misses") != plan.missing_evaluations:
            raise RecoveryRefused(
                f"Replay was not cache-exact: {stats.get('cache_misses')} "
                f"cache misses, expected {plan.missing_evaluations}."
            )
        expected_hits = plan.engine_cache_hits_expected + 1  # + probe
        if stats.get("cache_hits") != expected_hits:
            raise RecoveryRefused(
                f"Recovery cache hits {stats.get('cache_hits')} != "
                f"expected {expected_hits}."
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
                "Recovery exceeded the original 111-call ceiling."
            )
        if stats.get("failed_calls", 0) != 0:
            raise RecoveryRefused("Recovery-run failed_calls must be 0.")
        if stats.get("prior_usage_seeded") is not True:
            raise RecoveryRefused("Executor prior usage was not seeded.")

        if len(result.generations) != arm.generations:
            raise RecoveryRefused("Recovery did not produce every generation.")
        for generation in result.generations:
            if arm.record_diversity and generation.diversity is None:
                raise RecoveryRefused(
                    "Diversity recording requested but a generation has "
                    "no diversity value."
                )
            if arm.record_lineage and not generation.lineage:
                raise RecoveryRefused(
                    "Lineage recording requested but a generation has no "
                    "lineage records."
                )

        # Attempt-1 generations 0..n-2 were fully cache-served: they must
        # replay bit-exactly; only the final generation's scores may change.
        this_progression = [
            {
                "generation": generation.generation,
                "best_fitness": generation.best_fitness,
                "average_fitness": generation.average_fitness,
                "diversity": generation.diversity,
            }
            for generation in result.generations
        ]
        historical = evidence.failure_payload["partial"]["fitness_progression"]
        if this_progression[:-1] != historical[:-1]:
            raise RecoveryRefused(
                "Cache-served generations did not replay exactly; the "
                "recovery trajectory diverged from attempt 1."
            )
        if this_progression[-1]["generation"] != historical[-1]["generation"]:
            raise RecoveryRefused("Final generation identity changed.")

        # --- preservation (fail closed) ----------------------------------
        if _md5_file(paths.failure_path) != failure_md5_before:
            raise RecoveryRefused("failure.json was modified during recovery.")
        if _md5_file(paths.config_path) != config_md5_before:
            raise RecoveryRefused("config.json was modified during recovery.")
        cache_after = json.loads(
            paths.cache_path.read_text(encoding="utf-8")
        )
        for key, value in cache_before.items():
            if cache_after.get(key) != value:
                raise RecoveryRefused(
                    f"A preserved cache entry changed: {key[:16]}..."
                )
        added = set(cache_after) - set(cache_before)
        if len(added) != plan.missing_evaluations:
            raise RecoveryRefused(
                f"Cache gained {len(added)} entries, expected "
                f"{plan.missing_evaluations}."
            )
        if plan.missing.cache_key not in added:
            raise RecoveryRefused(
                "The recovered response was not stored under the missing "
                "evaluation's key."
            )

        # --- finalize ------------------------------------------------------
        phase = "finalize"
        fitness_progression = _fitness_progression(result.generations)
        lineage = _lineage_summary(result.generations)
        best = max(entry["best_fitness"] for entry in fitness_progression)
        final = fitness_progression[-1]["best_fitness"]
        mean_last = fitness_progression[-1]["average_fitness"]
        combined = b2._combined_study_stats(stats, evidence.prior)

        report = {
            "experiment": arm.experiment,
            "batch": B3_BATCH,
            "arm_id": arm.arm_id,
            "arm_label": arm.label,
            "status": RECOVERY_STATUS,
            "experiment_id": str(uuid.uuid4()),
            "timestamp": _now(),
            "authorization": authorization,
            "sheet": sheet,
            "arm": arm.as_dict(),
            "control_fingerprint": control_fingerprint(arm),
            "benchmark": benchmark_identifier(BENCHMARK_PATH),
            "configuration": {
                "model": MODEL,
                "endpoint": ENDPOINT,
                "endpoint_policy": "local_ollama_only_loopback",
                "task_set": "T6",
                "task_ids": list(T6_TASK_IDS),
                "task_count": len(tasks),
                "population": arm.population,
                "generations": arm.generations,
                "seed": arm.seed,
                "tournament_size": DEFAULT_TOURNAMENT_SIZE,
                "mutation_strategy": arm.mutation_strategy,
                "mutation_rate": arm.mutation_rate,
                "crossover": arm.crossover,
                "record_diversity": arm.record_diversity,
                "diversity_preservation": arm.diversity_preservation,
                "record_lineage": arm.record_lineage,
                "elite_count": arm.elite_count,
                "temperature_min": DEFAULT_TEMPERATURE_MIN,
                "temperature_max": DEFAULT_TEMPERATURE_MAX,
                "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "max_retries": DEFAULT_MAX_RETRIES,
                "cache": (
                    "ON (preserved attempt-1 cache, extended by exactly "
                    "the recovered response)"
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
                "offline_replay_audit": audit.model_dump(),
                "plan": plan.model_dump(),
                "historical_block": historical_block,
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
                    "historical_failed_calls": 1,
                    "recovery_run_failed_calls": 0,
                    "budget_used_calls": combined["budget_used_calls"],
                    "budget_max_calls": combined["budget_max_calls"],
                    "latency_scope": combined["latency_scope"],
                    "attempt_1_latency": combined["attempt_1_latency"],
                },
                "notes": [
                    "Recovered by replaying every cached evaluation and "
                    "executing only the missing provider work.",
                    "Historical failure preserved in failure.json and "
                    "in this block; recovery-run failures would land in "
                    "recovery_failure.json and never in failure.json.",
                    "Attempt-1 latency/token aggregates are never merged "
                    "with recovery-run aggregates.",
                    "Only the final generation's scores changed; every "
                    "cache-served generation replayed bit-exactly.",
                ],
            },
            "cost_convention": {
                "provider_monetary_cost": "not_applicable_local_ollama",
                "local_execution_cost": "not_measured",
            },
            "notes": [
                "B3 arm recovery: identical model, evaluator, fitness "
                "definition, task set and telemetry as every other B3 arm "
                "and as E1/E2/E4.",
                "Status COMPLETED_VIA_RECOVERY distinguishes this "
                "recovered result from a fresh COMPLETED run; attempt 1 "
                "remains INCOMPLETE_NOT_COMPLETED in failure.json.",
                "Single seed (42): descriptive comparisons only, no "
                "significance claim.",
                "Never compared against historical mock data.",
            ],
        }

        b2.atomic_write_json(paths.result_path, report)
        b2._write_state(
            paths, "completed", experiment=arm.experiment,
            arm_id=arm.arm_id, recovery=True,
        )
        return report

    except BaseException as error:
        # Historical records are never rewritten: a failed recovery is
        # recorded in its own file, carrying the attempt-1 payload
        # unchanged for auditability.
        recovery_failure_path = paths.output_dir / RECOVERY_FAILURE_NAME
        payload = {
            "experiment": arm.experiment,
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
                "failed recovery."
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
            paths, "failed", experiment=arm.experiment,
            failure_phase=phase, error_type=type(error).__name__,
            recovery_failure=True,
        )
        raise
