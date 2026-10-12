"""
Batch B3: E5–E11 ablation studies (preparation module).

This module is the single source of truth for every B3 arm: its exact
configuration, its guardrail ceiling, its expected provider calls, its
isolated output directory and cache file, and whether it runs, reuses a
shared control, or is blocked.

Rules encoded here (never re-typed by hand):

* local Ollama only, endpoint ``http://localhost:11434/v1``,
  model ``qwen2.5:1.5b`` — no cloud, no paid API, no fallback;
* benchmark T6 exactly (``instr_001``, ``reas_001``, ``struct_001``,
  ``ver_001``, ``plan_001``, ``code_001``) from
  ``benchmarks/research_tasks.yaml``;
* defaults: population 4, generations 3, seed 42, elite 1, timeout 60 s,
  retries 2, cache ON;
* every independently compared arm gets its own output directory and its
  own cache file — never E0/E1/E2/E4 caches, never another arm's cache;
* guardrails are recomputed from the current source with
  ``build_llm_guardrails`` (population × tasks × generations + probe 1 +
  headroom 2, plus the documented LLM-guided allowance for E6), so no old
  Phase-B estimate is trusted;
* arms that are configuration-identical to an already-executed B3 control
  are **reused**, not silently re-run; reuse requires an exact control
  fingerprint match against the source artifact;
* ``e8_arm_b`` (diversity preservation ON) is **blocked**: immigrant-based
  diversity preservation is not implemented in ``EvolutionEngine`` /
  ``ExperimentConfig`` (see ``docs/architecture.md`` A4). It fails closed
  instead of silently running the OFF configuration twice.

Execution split (2026-09-28, see ``B3A_*`` constants): the executable
batch is **B3A = Group A** (the 9 arms above, ceiling ``B3A_MAX_CALLS``).
The 6 reuse arms are **Group B** — their E5 control artifacts do not
exist yet, so they are MISSING and never run inside the Group A ceiling.
E8 (``e8_arm_a`` + ``e8_arm_b``) is excluded from B3A altogether.

Crash safety follows the B2 contract: ``config.json`` is persisted
atomically before any provider call, ``state.json`` is rewritten at every
phase, ``result.json`` is written only after ``validate_execution_stats``
passes, and any failure writes an honest ``failure.json`` with the real
in-process counters. Protected E0/E1/E2/E4 artifacts are refused as output
destinations, and their checksums are pinned in ``PROTECTED_ARTIFACTS``.

Driver scripts hold the authorization gate; this module holds the
mechanics. Nothing here executes a provider call on import.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from evoagent.agents.executor import AgentExecutor
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark, validate_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.fitness import FitnessCalculator
from evoagent.evolution.crossover import GenomeCrossover
from evoagent.evolution.engine import EvolutionEngine
from evoagent.evolution.factory import PopulationFactory, immigrant_factory_builder
from evoagent.evolution.llm_mutation import LLGuidedMutator
from evoagent.evolution.mutation import GenomeMutator, MutationStrategy
from evoagent.evolution.result import EvolutionResult, GenerationResult
from evoagent.evolution.selection import TournamentSelector
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.config import ExperimentConfig
from evoagent.experiments.research import benchmark_identifier
from evoagent.experiments.runner_support import (
    build_llm_guardrails,
    validate_execution_stats,
)
from evoagent.llm.budget import BudgetedLLMClient
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMExecutionConfig
from evoagent.llm.retry import RetryingLLMClient

# ---------------------------------------------------------------------------
# Batch constants (B3 global rules)
# ---------------------------------------------------------------------------

B3_BATCH = "B3"
BENCHMARK_PATH = "benchmarks/research_tasks.yaml"
MODEL = "qwen2.5:1.5b"
ENDPOINT = "http://localhost:11434/v1"
PROVIDER_POLICY = "local Ollama only"

T6_TASK_IDS: tuple[str, ...] = (
    "instr_001",
    "reas_001",
    "struct_001",
    "ver_001",
    "plan_001",
    "code_001",
)
TASK_COUNT = len(T6_TASK_IDS)

DEFAULT_POPULATION = 4
DEFAULT_GENERATIONS = 3
DEFAULT_SEED = 42
DEFAULT_ELITE = 1
DEFAULT_TOURNAMENT_SIZE = 3
DEFAULT_TEMPERATURE_MIN = 0.0
DEFAULT_TEMPERATURE_MAX = 1.0
DEFAULT_TIMEOUT_SECONDS = 60
DEFAULT_MAX_RETRIES = 2

CLOUD_FALLBACK = "FORBIDDEN"
PAID_FALLBACK = "FORBIDDEN"

# ---------------------------------------------------------------------------
# The exact combined §13 confirmation string.
#
# Copied verbatim into docs/authorization.md §13 and checked byte-for-byte
# by the driver and by tests. Execution is impossible until the user types
# this exact string in the session that runs the batch.
# ---------------------------------------------------------------------------

B3_CONFIRMATION = (
    "I authorize this exact combined B3 batch (E5-E11): "
    "Provider: local Ollama only; Endpoint: http://localhost:11434/v1; "
    "Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, "
    "struct_001, ver_001, plan_001, code_001) from "
    "benchmarks/research_tasks.yaml; Shared defaults for every arm: "
    "population 4, generations 3, seed 42, tournament 3, elite 1, "
    "mutation strategy independent at rate 0.2 unless the arm says "
    "otherwise, crossover false unless the arm says otherwise, diversity "
    "recording true, diversity preservation false, lineage recording "
    "true, timeout 60 seconds, retries 2, cache ON at a fresh isolated "
    "per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, "
    "paid fallback FORBIDDEN. Executable arms (9), each with its own "
    "isolated output and cache: E5 arm A mutation rate 0.0 -> "
    "results/final/e5_mutation_arms/arm_a_rate_0_0/ (cache "
    "e5_arm_a_cache.json), maximum 75, expected 24 (its genomes never "
    "change, so later generations are served from cache); E5 arm B mutation "
    "rate 0.2 -> results/final/e5_mutation_arms/arm_b_rate_0_2/ (cache "
    "e5_arm_b_cache.json), maximum 75, expected 60; E6 LLM-guided "
    "mutation rate 0.2 -> results/final/e6_llm_guided/ (cache "
    "e6_llm_guided_cache.json), maximum 85 = 75 evaluations + 9 "
    "guided-mutation calls + 1 extra headroom, expected 69, and I "
    "understand LLM-guided mutation itself makes 9 additional real LLM "
    "calls charged to the same run budget with mutation caching OFF and "
    "retries 2; E7 arm B crossover true -> "
    "results/final/e7_crossover/arm_b_crossover/ (cache "
    "e7_arm_b_cache.json), maximum 75, expected 60; E9 mutation rate 0.4 "
    "-> results/final/e9_mutation_rate/rate_0_4/ (cache "
    "e9_rate_0_4_cache.json), maximum 75, expected 60; E10 elite count 0 "
    "-> results/final/e10_elitism/elite_0/ (cache "
    "e10_elite_0_cache.json), maximum 75, expected 72; E10 elite count 2 "
    "-> results/final/e10_elitism/elite_2/ (cache "
    "e10_elite_2_cache.json), maximum 75, expected 48; E11 population 2 "
    "-> results/final/e11_popsize/pop_2/ (cache e11_pop_2_cache.json), "
    "maximum 39, expected 24; E11 population 6 -> "
    "results/final/e11_popsize/pop_6/ (cache e11_pop_6_cache.json), "
    "maximum 111, expected 96. Combined enforced maximum for B3: 685 "
    "provider calls (expected 513); no arm may exceed its own ceiling. "
    "Shared controls (6 arms, 0 new calls): E7 arm A, E8 arm A, E9 rate "
    "0.2, E10 elite 1 and E11 population 4 reuse "
    "results/final/e5_mutation_arms/arm_b_rate_0_2/result.json; E9 rate "
    "0.0 reuses results/final/e5_mutation_arms/arm_a_rate_0_0/result.json; "
    "each reuse is refused unless the source result.json is COMPLETED "
    "with an exact control-fingerprint match, and a missing control "
    "stops that arm (contingency ceiling 1060 is NOT covered by this "
    "sheet). E8 arm B (diversity preservation ON, threshold 0.5, "
    "immigrant rate 0.25) is BLOCKED - not implemented - and will not "
    "run. No cloud or paid fallback is permitted. E0, E1, E2 and E4 "
    "results and caches are never reused, modified or overwritten."
)

# E8 arm B sheet parameters — recorded so the blocked arm is fully
# specified the day diversity preservation is implemented.
E8_DIVERSITY_THRESHOLD = 0.5
E8_IMMIGRANT_RATE = 0.25

# ---------------------------------------------------------------------------
# Protected artifacts (md5 snapshot taken at B3 preparation time)
# ---------------------------------------------------------------------------

PROTECTED_ARTIFACTS: dict[str, str] = {
    # E1 (COMPLETED_VIA_RECOVERY) — result, per-seed caches, baseline
    "results/final/e1_research_fresh/result.json":
        "b43932c36eaa3463ab0bc195977119ce",
    "results/final/e1_research_fresh/e1_cache_seed_42.json":
        "7eba3590ec76d1403ac512ef30ad5866",
    "results/final/e1_research_fresh/e1_cache_seed_43.json":
        "e0350e165f8bb2909f2ea89909bd4616",
    "results/final/e1_research_fresh/e1_cache_seed_44.json":
        "f3862dc01ba6d0cda9c85e4d0faff5f7",
    "results/final/e1_research_fresh/e1_cache_baseline.json":
        "8192e2a15dc1f88b708a3de101386264",
    "results/final/e1_research_fresh/e1_recovery_manifest.json":
        "13488e65f0a13d442ea1dec27c8d418b",
    # E0 calibration
    "results/final/e0_calibration/result.json":
        "ab26a63abfa62e9edb67106791d69642",
    "results/final/e0_calibration/config.json":
        "18edeaa8b569d21054e5bee807f66380",
    "results/final/e0_calibration/e0_cache.json":
        "5f4555fe3ed90e1524770b9c6986a2bc",
    # E2 static baseline (B2)
    "results/final/e2_static/result.json":
        "2a86137390cfcf0ee491e7c61ab6de43",
    "results/final/e2_static/config.json":
        "9db706be56304b99099f4c1ce4d6fdba",
    "results/final/e2_static/e2_cache.json":
        "64988456984f26e433654f8a4bbf3950",
    "results/final/e2_static/state.json":
        "bc01d2858f0b280a7e717d855b7c49cd",
    # E4 random search (B2, completed via §12 resume)
    "results/final/e4_random_search/result.json":
        "b03dc4fd3a10379b961983b23a081721",
    "results/final/e4_random_search/config.json":
        "2f3ed6df4687d941e98452e676cfa9df",
    "results/final/e4_random_search/e4_cache.json":
        "9abe9561e7d1a2edb55104d85d331ec4",
    "results/final/e4_random_search/state.json":
        "f8736adc2e763110ce047b232d5365f3",
    "results/final/e4_random_search/resume.json":
        "c9b41060a33b0d704c66acc95609f4a7",
    "results/final/e4_random_search/failure.json":
        "2c878deba08b37df289ce11b3638858b",
    # Frozen Review-1 / diagnostic / historical research records
    "results/review1_result.json":
        "930630393618d801032eec055f37b13f",
    "benchmarks/review1_tasks.yaml":
        "b0bf8ed6eddb84a22f02d5cdcbc6276b",
    "results/diagnostic_result.json":
        "00e0e2955d2d12950eb4d7380e947cf6",
    "results/research_result.json":
        "e65cc0736612e9c58ca2218264f51c1f",
    "results/phase12_opencode_pilot/result.json":
        "1f38298cf8df6cff30e05f882606937f",
}

# Output directories B3 must never write into.
B3_PROTECTED_OUTPUT_DIRS: tuple[str, ...] = (
    b2.PROTECTED_OUTPUT_DIRS
    + (
        "results/final/e2_static",
        "results/final/e4_random_search",
    )
)

CONTROL_ARM_ID = "e5_arm_b"


class B3BatchError(RuntimeError):
    """Raised for any B3 configuration, isolation or validation violation."""


class B3ArmNotExecutable(B3BatchError):
    """Raised when an arm may not run (blocked, reused, or misconfigured)."""


# ---------------------------------------------------------------------------
# Arm specification
# ---------------------------------------------------------------------------

STATUS_EXECUTABLE = "executable"
STATUS_REUSED = "reused_control"
STATUS_BLOCKED = "blocked"

BLOCKED_DIVERSITY_PRESERVATION = (
    "diversity preservation (immigrant injection at threshold) is now "
    "IMPLEMENTED + TESTED in EvolutionEngine/ExperimentConfig but "
    "EMPIRICALLY UNVERIFIED: no real E8 run has exercised it, and no "
    "immigrant event has ever been produced by a provider-backed run. "
    "This arm still fails closed and will not run: E8 is excluded from "
    "B3A and no authorization sheet covers it, so executing it today "
    "would be an unauthorized experiment — and before this engineering "
    "work it would additionally have silently executed the OFF "
    "configuration."
)


@dataclass(frozen=True)
class ArmSpec:
    """Exact, immutable configuration of one B3 arm."""

    experiment: str
    arm_id: str
    label: str
    population: int
    generations: int
    seed: int
    mutation_strategy: str
    mutation_rate: float
    crossover: bool
    record_diversity: bool
    diversity_preservation: bool
    record_lineage: bool
    elite_count: int
    status: str
    purpose: str
    output_dir: str = ""
    cache_name: str | None = None
    reuse_of: str | None = None
    blocked_reason: str | None = None
    diversity_threshold: float | None = None
    immigrant_rate: float | None = None

    @property
    def is_executable(self) -> bool:
        return self.status == STATUS_EXECUTABLE

    @property
    def is_reused(self) -> bool:
        return self.status == STATUS_REUSED

    @property
    def is_blocked(self) -> bool:
        return self.status == STATUS_BLOCKED

    @property
    def cache_path(self) -> str | None:
        if not self.output_dir or self.cache_name is None:
            return None
        return f"{self.output_dir}/{self.cache_name}"

    @property
    def result_path(self) -> str | None:
        if not self.output_dir:
            return None
        return f"{self.output_dir}/result.json"

    @property
    def guided_mutation_allowance(self) -> int:
        """Extra provider calls the LLM-guided mutation path may make.

        ``EvolutionEngine`` creates the next generation after *every*
        generation, including the last (those offspring are never
        evaluated, but the mutator still runs), so the guided mutator is
        invoked ``generations × (population − elite_count)`` times.
        """
        if self.mutation_strategy != "llm_guided":
            return 0
        return self.generations * (self.population - self.elite_count)

    def as_dict(self) -> dict:
        return {
            "experiment": self.experiment,
            "arm_id": self.arm_id,
            "label": self.label,
            "population": self.population,
            "generations": self.generations,
            "seed": self.seed,
            "mutation_strategy": self.mutation_strategy,
            "mutation_rate": self.mutation_rate,
            "crossover": self.crossover,
            "record_diversity": self.record_diversity,
            "diversity_preservation": self.diversity_preservation,
            "record_lineage": self.record_lineage,
            "elite_count": self.elite_count,
            "status": self.status,
            "purpose": self.purpose,
            "output_dir": self.output_dir,
            "cache_name": self.cache_name,
            "cache_path": self.cache_path,
            "reuse_of": self.reuse_of,
            "blocked_reason": self.blocked_reason,
            "diversity_threshold": self.diversity_threshold,
            "immigrant_rate": self.immigrant_rate,
        }


def _control_fields(**overrides) -> dict:
    """The B3 control configuration; every arm starts from these values."""

    base = {
        "population": DEFAULT_POPULATION,
        "generations": DEFAULT_GENERATIONS,
        "seed": DEFAULT_SEED,
        "mutation_strategy": "independent",
        "mutation_rate": 0.2,
        "crossover": False,
        "record_diversity": True,
        "diversity_preservation": False,
        "record_lineage": True,
        "elite_count": DEFAULT_ELITE,
    }
    base.update(overrides)
    return base


def _executable(experiment: str, arm_id: str, label: str, purpose: str,
                output_dir: str, cache_name: str, **overrides) -> ArmSpec:
    return ArmSpec(
        experiment=experiment,
        arm_id=arm_id,
        label=label,
        status=STATUS_EXECUTABLE,
        purpose=purpose,
        output_dir=output_dir,
        cache_name=cache_name,
        **_control_fields(**overrides),
    )


def _reused(experiment: str, arm_id: str, label: str, purpose: str,
            reuse_of: str, **overrides) -> ArmSpec:
    return ArmSpec(
        experiment=experiment,
        arm_id=arm_id,
        label=label,
        status=STATUS_REUSED,
        purpose=purpose,
        reuse_of=reuse_of,
        **_control_fields(**overrides),
    )


E5_A_DIR = "results/final/e5_mutation_arms/arm_a_rate_0_0"
E5_B_DIR = "results/final/e5_mutation_arms/arm_b_rate_0_2"
E6_DIR = "results/final/e6_llm_guided"
E7_B_DIR = "results/final/e7_crossover/arm_b_crossover"
E9_04_DIR = "results/final/e9_mutation_rate/rate_0_4"
E10_E0_DIR = "results/final/e10_elitism/elite_0"
E10_E2_DIR = "results/final/e10_elitism/elite_2"
E11_P2_DIR = "results/final/e11_popsize/pop_2"
E11_P6_DIR = "results/final/e11_popsize/pop_6"

ALL_ARMS: tuple[ArmSpec, ...] = (
    # --- E5: mutation none vs random -------------------------------------
    _executable(
        "E5", "e5_arm_a", "mutation OFF (rate 0.0, independent)",
        "E5 Arm A: mutation disabled — baseline for the mutation effect",
        E5_A_DIR, "e5_arm_a_cache.json", mutation_rate=0.0,
    ),
    _executable(
        "E5", "e5_arm_b", "mutation ON (rate 0.2, independent)",
        "E5 Arm B: random independent mutation at rate 0.2 — the B3 "
        "shared control arm",
        E5_B_DIR, "e5_arm_b_cache.json",
    ),
    # --- E6: random vs LLM-guided mutation --------------------------------
    _executable(
        "E6", "e6_llm_guided", "LLM-guided mutation (rate 0.2)",
        "E6: LLM-guided mutation at rate 0.2, compared against the E5 "
        "random-mutation arm as an analysis reference",
        E6_DIR, "e6_llm_guided_cache.json",
        mutation_strategy="llm_guided",
    ),
    # --- E7: crossover ----------------------------------------------------
    _reused(
        "E7", "e7_arm_a", "mutation ON, crossover OFF",
        "E7 Arm A: identical to the B3 shared control; reused, not re-run",
        CONTROL_ARM_ID,
    ),
    _executable(
        "E7", "e7_arm_b", "mutation ON, crossover ON",
        "E7 Arm B: uniform per-gene crossover before mutation",
        E7_B_DIR, "e7_arm_b_cache.json", crossover=True,
    ),
    # --- E8: diversity preservation ---------------------------------------
    _reused(
        "E8", "e8_arm_a", "diversity preservation OFF",
        "E8 Arm A: identical to the B3 shared control; reused, not re-run",
        CONTROL_ARM_ID,
    ),
    ArmSpec(
        experiment="E8",
        arm_id="e8_arm_b",
        label="diversity preservation ON",
        status=STATUS_BLOCKED,
        purpose=(
            "E8 Arm B: diversity preservation ON "
            f"(threshold={E8_DIVERSITY_THRESHOLD}, "
            f"immigrant_rate={E8_IMMIGRANT_RATE})"
        ),
        blocked_reason=BLOCKED_DIVERSITY_PRESERVATION,
        diversity_threshold=E8_DIVERSITY_THRESHOLD,
        immigrant_rate=E8_IMMIGRANT_RATE,
        **_control_fields(diversity_preservation=True),
    ),
    # --- E9: mutation rate -----------------------------------------------
    _reused(
        "E9", "e9_rate_0_0", "mutation rate 0.0",
        "E9 rate 0.0 arm: configuration-identical to E5 Arm A; reused",
        "e5_arm_a", mutation_rate=0.0,
    ),
    _reused(
        "E9", "e9_rate_0_2", "mutation rate 0.2",
        "E9 rate 0.2 arm: configuration-identical to the shared control; "
        "reused",
        CONTROL_ARM_ID,
    ),
    _executable(
        "E9", "e9_rate_0_4", "mutation rate 0.4",
        "E9 rate 0.4 arm — the only new E9 run",
        E9_04_DIR, "e9_rate_0_4_cache.json", mutation_rate=0.4,
    ),
    # --- E10: elitism -----------------------------------------------------
    _executable(
        "E10", "e10_elite_0", "elite_count 0",
        "E10 elite 0 arm — no individual survives unmodified",
        E10_E0_DIR, "e10_elite_0_cache.json", elite_count=0,
    ),
    _reused(
        "E10", "e10_elite_1", "elite_count 1",
        "E10 elite 1 arm: configuration-identical to the shared control; "
        "reused",
        CONTROL_ARM_ID,
    ),
    _executable(
        "E10", "e10_elite_2", "elite_count 2",
        "E10 elite 2 arm — two individuals survive unmodified",
        E10_E2_DIR, "e10_elite_2_cache.json", elite_count=2,
    ),
    # --- E11: population size --------------------------------------------
    _executable(
        "E11", "e11_pop_2", "population 2",
        "E11 population-2 arm",
        E11_P2_DIR, "e11_pop_2_cache.json", population=2,
    ),
    _reused(
        "E11", "e11_pop_4", "population 4",
        "E11 population-4 arm: configuration-identical to the shared "
        "control; reused",
        CONTROL_ARM_ID,
    ),
    _executable(
        "E11", "e11_pop_6", "population 6",
        "E11 population-6 arm",
        E11_P6_DIR, "e11_pop_6_cache.json", population=6,
    ),
)

ARMS_BY_ID: dict[str, ArmSpec] = {arm.arm_id: arm for arm in ALL_ARMS}

EXECUTABLE_ARMS: tuple[ArmSpec, ...] = tuple(
    arm for arm in ALL_ARMS if arm.is_executable
)
REUSED_ARMS: tuple[ArmSpec, ...] = tuple(
    arm for arm in ALL_ARMS if arm.is_reused
)
BLOCKED_ARMS: tuple[ArmSpec, ...] = tuple(
    arm for arm in ALL_ARMS if arm.is_blocked
)


def get_arm(arm_id: str) -> ArmSpec:
    try:
        return ARMS_BY_ID[arm_id]
    except KeyError:
        raise B3BatchError(
            f"Unknown B3 arm {arm_id!r}. Known arms: "
            + ", ".join(sorted(ARMS_BY_ID))
        ) from None


# ---------------------------------------------------------------------------
# Guardrails and expected calls (recomputed from current source)
# ---------------------------------------------------------------------------

def arm_guardrails(arm: ArmSpec, cache_path: str) -> LLMExecutionConfig:
    """
    Exact enforced ceiling for one arm.

    Base rule (shared with E1/E2/E4 via ``build_llm_guardrails``):
    ``population × tasks × generations + probe 1 + retry headroom 2``.

    LLM-guided arms add their mutation allowance and one extra unit of
    headroom (the documented "headroom 2; 3 if llm-guided" rule), because
    guided mutation calls are charged to the same run budget.
    """

    guardrails = build_llm_guardrails(
        TASK_COUNT,
        arm.population,
        arm.generations,
        cache_path=cache_path,
    )

    allowance = arm.guided_mutation_allowance
    if allowance == 0:
        return guardrails

    return guardrails.model_copy(
        update={"max_calls": guardrails.max_calls + allowance + 1}
    )


def expected_provider_calls(arm: ArmSpec) -> int:
    """
    Expected provider (cache-miss) calls for one arm, cache ON.

    Evaluations: ``population × tasks`` for generation 0 plus
    ``(generations − 1) × (population − elite) × tasks`` afterwards,
    because elites are re-evaluated identically and served from cache.
    The preflight probe shares the first individual's first-task cache key
    (same factory seed), so it is absorbed by generation 0 — the same
    arithmetic the E0 calibration measured (12 calls, 1 cache hit).

    Arms that never change a genome (mutation strategy ``independent``
    at rate ``0.0``) re-evaluate exact copies of genomes generation 0
    already produced, so every later evaluation is a cache hit: their
    expected total is only ``population × tasks``. Their ceiling is
    unchanged.

    Guided mutation adds one provider call per mutated child —
    ``generations × (population − elite)`` of them (see
    ``ArmSpec.guided_mutation_allowance``).

    This is a planning figure: a real run may use fewer calls (identical
    offspring hit the cache) but never more than the arm's ceiling.
    """

    evaluations = arm.population * TASK_COUNT

    genome_is_immutable = (
        arm.mutation_strategy == "independent" and arm.mutation_rate == 0.0
    )

    if not genome_is_immutable:
        evaluations += (
            (arm.generations - 1)
            * (arm.population - arm.elite_count)
            * TASK_COUNT
        )

    return evaluations + arm.guided_mutation_allowance


COMBINED_B3_MAX_CALLS = sum(
    arm_guardrails(arm, arm.cache_path).max_calls
    for arm in EXECUTABLE_ARMS
)

B3_EXPECTED_CALLS = sum(
    expected_provider_calls(arm) for arm in EXECUTABLE_ARMS
)

# If a shared-control artifact turns out to be missing or incompatible, the
# five arms that reuse it cannot run under §13 — they would each need a
# fresh authorization. This figure exists so the worst case is known
# before, not after, execution.
_REUSED_CONTROL_ARMS = tuple(
    arm for arm in REUSED_ARMS if arm.reuse_of == CONTROL_ARM_ID
)
B3_CONTINGENCY_MAX_CALLS = COMBINED_B3_MAX_CALLS + sum(
    arm_guardrails(arm, arm.cache_path or "unused.json").max_calls
    for arm in _REUSED_CONTROL_ARMS
)


# ---------------------------------------------------------------------------
# B3A split — execution-safety correction (2026-09-28)
#
# Two blockers were resolved *structurally*, never by widening a ceiling:
#
# 1. Budget determinism. Every reuse arm's control artifact lives in an
#    E5 output directory, and no B3 directory exists yet — so at
#    preparation time all six reuse controls are MISSING. They are moved
#    out of the executable batch into Group B, which is authorized
#    separately (0 new calls once a control is COMPLETED with an exact
#    fingerprint match; otherwise its own run). Group A therefore
#    authorizes exactly what it can deterministically execute, and its
#    ceiling is the worst case of everything it allows.
# 2. E8 is excluded from B3A entirely: ``e8_arm_b`` stays BLOCKED
#    (diversity preservation not implemented) and ``e8_arm_a`` leaves the
#    batch with it, so E8 can never degrade into an OFF-vs-OFF comparison.
# ---------------------------------------------------------------------------

B3A_GROUP_A_ARM_IDS: tuple[str, ...] = tuple(
    arm.arm_id for arm in EXECUTABLE_ARMS
)
B3A_GROUP_B_ARM_IDS: tuple[str, ...] = (
    "e7_arm_a",
    "e9_rate_0_0",
    "e9_rate_0_2",
    "e10_elite_1",
    "e11_pop_4",
)
B3A_EXCLUDED_ARM_IDS: tuple[str, ...] = ("e8_arm_a", "e8_arm_b")
B3A_ARM_IDS: tuple[str, ...] = B3A_GROUP_A_ARM_IDS + B3A_GROUP_B_ARM_IDS

B3A_GROUP_A_ARMS: tuple[ArmSpec, ...] = tuple(
    get_arm(arm_id) for arm_id in B3A_GROUP_A_ARM_IDS
)
B3A_GROUP_B_ARMS: tuple[ArmSpec, ...] = tuple(
    get_arm(arm_id) for arm_id in B3A_GROUP_B_ARM_IDS
)
B3A_EXCLUDED_ARMS: tuple[ArmSpec, ...] = tuple(
    get_arm(arm_id) for arm_id in B3A_EXCLUDED_ARM_IDS
)


def arm_group(arm: ArmSpec) -> str:
    """``"A"`` (executable now), ``"B"`` (needs its own authorization),
    or ``"excluded"`` (E8 — not part of B3A at all)."""

    if arm.arm_id in B3A_GROUP_A_ARM_IDS:
        return "A"
    if arm.arm_id in B3A_GROUP_B_ARM_IDS:
        return "B"
    return "excluded"


# The B3A authorization ceiling: the worst case of everything B3A can
# authorize. Group B contributes nothing because it is not authorized
# here, and E8 contributes nothing because it is excluded and blocked.
B3A_MAX_CALLS = sum(
    arm_guardrails(arm, arm.cache_path or "unused.json").max_calls
    for arm in B3A_GROUP_A_ARMS
)

B3A_EXPECTED_CALLS = sum(
    expected_provider_calls(arm) for arm in B3A_GROUP_A_ARMS
)

# Disclosed, NOT authorized by the B3A sheet: what Group B would cost if
# a future sheet ever had to run those arms fresh instead of reusing a
# completed control.
B3A_GROUP_B_FRESH_MAX_CALLS = sum(
    arm_guardrails(arm, arm.cache_path or "unused.json").max_calls
    for arm in B3A_GROUP_B_ARMS
)
B3A_CONTINGENCY_MAX_CALLS = B3A_MAX_CALLS + B3A_GROUP_B_FRESH_MAX_CALLS


def b3a_ceiling() -> dict:
    """The B3A budget statement used by the §14 authorization sheet."""

    return {
        "sheet": "B3A",
        "group_a_arm_ids": list(B3A_GROUP_A_ARM_IDS),
        "group_b_arm_ids": list(B3A_GROUP_B_ARM_IDS),
        "excluded_arm_ids": list(B3A_EXCLUDED_ARM_IDS),
        "group_a_arms": len(B3A_GROUP_A_ARMS),
        "group_b_arms": len(B3A_GROUP_B_ARMS),
        "excluded_arms": len(B3A_EXCLUDED_ARMS),
        "max_calls": B3A_MAX_CALLS,
        "expected_calls": B3A_EXPECTED_CALLS,
        "worst_case_of_authorized_work": B3A_MAX_CALLS,
        "group_b_fresh_max_calls_not_authorized": (
            B3A_GROUP_B_FRESH_MAX_CALLS
        ),
        "cumulative_if_group_b_ran_fresh_not_authorized": (
            B3A_CONTINGENCY_MAX_CALLS
        ),
        "contingency_note": (
            "B3A authorizes Group A only. Its ceiling (B3A_MAX_CALLS) is "
            "the worst case of every call B3A can make, so no authorized "
            "work can exceed it. Group B reuse arms are MISSING their "
            "controls and are authorized separately: 0 new calls after a "
            "completed control matches, or up to B3A_GROUP_B_FRESH_MAX_CALLS "
            "for fresh runs under a different sheet — never inside B3A."
        ),
        "e8": (
            "EXCLUDED and BLOCKED — the engineering prerequisite "
            "(diversity preservation) is now IMPLEMENTED + TESTED but "
            "EMPIRICALLY UNVERIFIED, and E8 has no authorization sheet, so "
            "the arm still fails closed; no OFF-vs-OFF substitution is "
            "permitted"
        ),
        "reuse_of_e1_e2_e4": "FORBIDDEN — B3 reuses only its own E5 controls",
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
    }


# ---------------------------------------------------------------------------
# The exact §14 (B3A) confirmation string — Group A only.
# ---------------------------------------------------------------------------

B3A_CONFIRMATION = (
    "I authorize this exact B3A batch (E5, E6, E7, E9, E10, E11 — "
    "Group A only; E8 excluded): "
    "Provider: local Ollama only; Endpoint: http://localhost:11434/v1; "
    "Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, "
    "struct_001, ver_001, plan_001, code_001) from "
    "benchmarks/research_tasks.yaml; Shared defaults for every arm: "
    "population 4, generations 3, seed 42, tournament 3, elite 1, "
    "mutation strategy independent at rate 0.2 unless the arm says "
    "otherwise, crossover false unless the arm says otherwise, diversity "
    "recording true, diversity preservation false, lineage recording "
    "true, timeout 60 seconds, retries 2, cache ON at a fresh isolated "
    "per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, "
    "paid fallback FORBIDDEN. Group A arms (9), each with its own "
    "isolated output and cache: E5 arm A mutation rate 0.0 -> "
    "results/final/e5_mutation_arms/arm_a_rate_0_0/ (cache "
    "e5_arm_a_cache.json), maximum 75, expected 24 (its genomes never "
    "change, so later generations are served from cache); E5 arm B "
    "mutation rate 0.2 -> results/final/e5_mutation_arms/arm_b_rate_0_2/ "
    "(cache e5_arm_b_cache.json), maximum 75, expected 60; E6 "
    "LLM-guided mutation rate 0.2 -> results/final/e6_llm_guided/ "
    "(cache e6_llm_guided_cache.json), maximum 85 = 75 evaluations + 9 "
    "guided-mutation calls + 1 extra headroom, expected 69, and I "
    "understand LLM-guided mutation itself makes 9 additional real LLM "
    "calls charged to the same run budget with mutation caching OFF and "
    "retries 2; E7 arm B crossover true -> "
    "results/final/e7_crossover/arm_b_crossover/ (cache "
    "e7_arm_b_cache.json), maximum 75, expected 60; E9 mutation rate 0.4 "
    "-> results/final/e9_mutation_rate/rate_0_4/ (cache "
    "e9_rate_0_4_cache.json), maximum 75, expected 60; E10 elite count 0 "
    "-> results/final/e10_elitism/elite_0/ (cache "
    "e10_elite_0_cache.json), maximum 75, expected 72; E10 elite count 2 "
    "-> results/final/e10_elitism/elite_2/ (cache "
    "e10_elite_2_cache.json), maximum 75, expected 48; E11 population 2 "
    "-> results/final/e11_popsize/pop_2/ (cache e11_pop_2_cache.json), "
    "maximum 39, expected 24; E11 population 6 -> "
    "results/final/e11_popsize/pop_6/ (cache e11_pop_6_cache.json), "
    "maximum 111, expected 96. Combined enforced B3A maximum: 685 "
    "provider calls (expected 513); this ceiling is the worst case of "
    "every call B3A can authorize and no arm may exceed its own ceiling. "
    "Group B is NOT authorized by this sheet: e7_arm_a, e9_rate_0_0, "
    "e9_rate_0_2, e10_elite_1 and e11_pop_4 are reuse arms whose control "
    "artifacts (results/final/e5_mutation_arms/arm_a_rate_0_0/result.json "
    "and results/final/e5_mutation_arms/arm_b_rate_0_2/result.json) do "
    "not exist yet and are therefore MISSING — each needs its own later "
    "authorization, 0 new calls if the control is COMPLETED with an "
    "exact control-fingerprint match, otherwise up to 375 (cumulative "
    "1060 with this sheet, which this sheet does NOT cover), and never a "
    "silent fresh run inside the 685. E8 is excluded entirely and stays "
    "BLOCKED: e8_arm_a is not authorized and e8_arm_b (diversity "
    "preservation ON, threshold 0.5, immigrant rate 0.25) is not "
    "implemented, so there is no OFF-vs-OFF substitution and no "
    "fabricated immigrant events; RQ-S4 / EXP-D remain unanswered until "
    "that engineering prerequisite exists. No E1, E2 or E4 result or "
    "cache is reused, modified or overwritten. No cloud or paid fallback "
    "is permitted."
)


def reuse_status(arm: ArmSpec, root: Path) -> dict:
    """
    Classify one reuse arm against the existing reuse contract.

    Returns ``status`` in ``REUSABLE | MISSING | NOT COMPLETED | INVALID``
    plus the control fingerprint and a human-readable ``detail``. Nothing
    is inferred from parameter similarity: only the artifact on disk
    decides.
    """

    import json

    if not arm.is_reused:
        raise B3BatchError(f"{arm.arm_id} is not a reuse arm.")

    source_rel = reuse_source_result_path(arm)
    source_path = root / source_rel
    fingerprint = control_fingerprint(arm)
    entry: dict = {
        "arm_id": arm.arm_id,
        "experiment": arm.experiment,
        "source": source_rel,
        "control_fingerprint": fingerprint,
        "status": "",
        "detail": "",
    }

    if not source_path.exists():
        entry["status"] = "MISSING"
        entry["detail"] = (
            f"{source_rel} does not exist yet — the control has never "
            "been executed, so this arm is not safely reusable."
        )
        return entry

    payload = json.loads(source_path.read_text(encoding="utf-8"))

    if payload.get("status") != "COMPLETED":
        entry["status"] = "NOT COMPLETED"
        entry["detail"] = (
            f"{source_rel} has status {payload.get('status')!r}, not "
            "COMPLETED."
        )
        return entry

    actual = payload.get("control_fingerprint")
    if actual != fingerprint:
        mismatches = sorted(
            key
            for key in set(fingerprint) | set(actual or {})
            if (actual or {}).get(key) != fingerprint.get(key)
        )
        entry["status"] = "INVALID"
        entry["detail"] = (
            "control fingerprint mismatch on "
            f"{', '.join(mismatches) or 'structure'} — reuse refused."
        )
        return entry

    stats = payload.get("llm_execution") or {}
    if stats.get("failed_calls", 0) > 0:
        entry["status"] = "INVALID"
        entry["detail"] = (
            f"control recorded {stats['failed_calls']} failed provider "
            "call(s); an incomplete run is never reused."
        )
        return entry
    if stats.get("budget_exhausted"):
        entry["status"] = "INVALID"
        entry["detail"] = "control exhausted its budget; reuse refused."
        return entry

    entry["status"] = "REUSABLE"
    entry["detail"] = (
        f"{source_rel} is COMPLETED, clean, and fingerprint-identical."
    )
    return entry


# ---------------------------------------------------------------------------
# Configuration building and validation
# ---------------------------------------------------------------------------

def arm_experiment_config(
    arm: ArmSpec,
    *,
    cache_path: str | None = None,
    frozen_genes: dict | None = None,
    model: str = MODEL,
    benchmark_path: str | None = None,
    task_ids: list[str] | None = None,
    llm_config: LLMExecutionConfig | None = None,
) -> ExperimentConfig:
    """
    Build the ``ExperimentConfig`` for an arm.

    Raises ``B3ArmNotExecutable`` for blocked arms: the configuration
    surface for diversity preservation exists now (E8 engineering), but
    ``e8_arm_b`` has no authorization, so it still fails closed here
    rather than ever being silently substituted or silently executed.

    ``frozen_genes`` (A13 ablation, optional) is the gene -> fixed-value
    mapping applied at population initialization and held through
    mutation. It defaults to ``None``: every historical B3 arm runs with
    nothing frozen, exactly as before this parameter existed.

    ``model`` (E16 cross-model) selects the model the arm's population,
    guided mutator and every provider request are built with. It defaults
    to the project model so every historical arm is configured exactly
    as before; only a caller that deliberately runs a second local model
    passes anything else, and it must pass the model its authorization
    sheet records.

    ``benchmark_path`` and ``task_ids`` (case study, optional) select an
    alternate benchmark and task subset. They default to the T6 research
    benchmark so every historical B3 arm is configured exactly as before;
    a case-study driver passes the case-study benchmark and its own task
    subset. When given, the caller is responsible for the corresponding
    authorization sheet (the B3 sheet's ceilings were computed for T6).

    ``llm_config`` (case study, optional) replaces the arm's recomputed
    guardrails wholesale — for alternate timeouts, per-phase token caps
    or max-calls ceilings that do not follow the ``population × tasks ×
    generations`` rule. When ``None`` the historical recomputed
    guardrails are used unchanged.
    """

    if arm.is_blocked:
        raise B3ArmNotExecutable(
            f"{arm.arm_id} is blocked: {arm.blocked_reason}"
        )

    path = cache_path or arm.cache_path
    if not path:
        raise B3BatchError(
            f"{arm.arm_id} has no cache path; only executable arms run."
        )

    guardrails = (
        llm_config if llm_config is not None
        else arm_guardrails(arm, path)
    )

    return ExperimentConfig(
        frozen_genes=frozen_genes,
        population_size=arm.population,
        generations=arm.generations,
        mutation_rate=arm.mutation_rate,
        tournament_size=DEFAULT_TOURNAMENT_SIZE,
        elite_count=arm.elite_count,
        seed=arm.seed,
        model=model,
        temperature_min=DEFAULT_TEMPERATURE_MIN,
        temperature_max=DEFAULT_TEMPERATURE_MAX,
        benchmark_path=benchmark_path or BENCHMARK_PATH,
        task_ids=list(task_ids) if task_ids is not None
        else list(T6_TASK_IDS),
        executor_name="llm",
        record_best_genomes=True,
        record_evaluations=False,
        record_diversity=arm.record_diversity,
        record_lineage=arm.record_lineage,
        crossover_enabled=arm.crossover,
        mutation_strategy=arm.mutation_strategy,
        diversity_preservation=arm.diversity_preservation,
        diversity_threshold=(
            arm.diversity_threshold
            if arm.diversity_threshold is not None else 0.5
        ),
        immigrant_rate=(
            arm.immigrant_rate if arm.immigrant_rate is not None else 0.25
        ),
        llm=guardrails,
    )


def validate_all_arms() -> dict[str, ExperimentConfig]:
    """
    Validate every runnable arm's configuration.

    Returns a mapping of ``arm_id -> ExperimentConfig`` for executable and
    reuse arms (reuse arms are validated even though they never run, so a
    control-fingerprint mismatch is caught at preparation time).

    Raises ``B3ArmNotExecutable`` if a blocked arm is asked to build a
    configuration, and ``B3BatchError`` if any arm fails validation.
    """

    configs: dict[str, ExperimentConfig] = {}

    for arm in ALL_ARMS:
        if arm.is_blocked:
            # Fail-closed by design; never a silent OFF substitution.
            continue
        try:
            configs[arm.arm_id] = arm_experiment_config(
                arm, cache_path=arm.cache_path or "results/final/_probe.json"
            )
        except B3ArmNotExecutable:
            raise
        except Exception as exc:  # pragma: no cover - surfaced as B3 error
            raise B3BatchError(
                f"Configuration for {arm.arm_id} failed validation: {exc}"
            ) from exc

    for arm in BLOCKED_ARMS:
        try:
            arm_experiment_config(arm, cache_path="results/final/_probe.json")
        except B3ArmNotExecutable:
            continue
        raise B3BatchError(  # pragma: no cover - defensive
            f"{arm.arm_id} is marked blocked but built a configuration; "
            "the blocked arm must fail closed."
        )

    return configs


def control_fingerprint(arm: ArmSpec, *, model: str = MODEL) -> dict:
    """
    Every field that must match for one arm's artifact to be reused as
    another arm's control. Cache path and output directory are excluded on
    purpose: caches are per-arm by design and never shared.

    ``model`` defaults to the project model so every historical
    fingerprint is unchanged; an E16 cross-model arm passes its own
    sheet's model, which is the one field the paired arms are designed
    to differ in (reuse across models is therefore refused).
    """

    return {
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": model,
        "benchmark_path": BENCHMARK_PATH,
        "task_ids": list(T6_TASK_IDS),
        "population": arm.population,
        "generations": arm.generations,
        "seed": arm.seed,
        "mutation_strategy": arm.mutation_strategy,
        "mutation_rate": arm.mutation_rate,
        "crossover": arm.crossover,
        "record_diversity": arm.record_diversity,
        "diversity_preservation": arm.diversity_preservation,
        "record_lineage": arm.record_lineage,
        "elite_count": arm.elite_count,
        "tournament_size": DEFAULT_TOURNAMENT_SIZE,
        "temperature_min": DEFAULT_TEMPERATURE_MIN,
        "temperature_max": DEFAULT_TEMPERATURE_MAX,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "max_retries": DEFAULT_MAX_RETRIES,
        "cache_policy": "ON_isolated_per_arm",
        "max_calls": arm_guardrails(arm, "unused.json").max_calls,
    }


def reuse_source_result_path(arm: ArmSpec) -> str:
    """Relative path of the artifact an arm reuses."""

    if not arm.reuse_of:
        raise B3BatchError(f"{arm.arm_id} does not reuse any control.")

    source = get_arm(arm.reuse_of)
    if not source.result_path:
        raise B3BatchError(
            f"{arm.arm_id} reuses {source.arm_id}, which has no output "
            "directory — the shared control must be an executable arm."
        )
    return source.result_path


def validate_reuse_artifact(arm: ArmSpec, root: Path) -> dict:
    """
    Fail closed unless the reused control artifact exists, completed
    cleanly, and carries a byte-identical control fingerprint.

    Returns the source result payload so callers can reference it.
    """

    import json

    if not arm.is_reused:
        raise B3BatchError(f"{arm.arm_id} is not a reuse arm.")

    source_path = root / reuse_source_result_path(arm)
    if not source_path.exists():
        raise B3ArmNotExecutable(
            f"{arm.arm_id} reuses {reuse_source_result_path(arm)}, which "
            "does not exist yet. Reuse is only valid after the shared "
            "control has completed; otherwise the arm needs a fresh "
            "authorization and its own run."
        )

    payload = json.loads(source_path.read_text(encoding="utf-8"))

    if payload.get("status") != "COMPLETED":
        raise B3ArmNotExecutable(
            f"{arm.arm_id}: source artifact {source_path} has status "
            f"{payload.get('status')!r}, not COMPLETED."
        )

    expected = control_fingerprint(arm)
    actual = payload.get("control_fingerprint")
    if actual != expected:
        mismatches = sorted(
            key
            for key in set(expected) | set(actual or {})
            if (actual or {}).get(key) != expected.get(key)
        )
        raise B3ArmNotExecutable(
            f"{arm.arm_id}: control fingerprint mismatch on "
            f"{', '.join(mismatches) or 'structure'} — reuse refused."
        )

    stats = payload.get("llm_execution") or {}
    if stats.get("failed_calls", 0) > 0:
        raise B3ArmNotExecutable(
            f"{arm.arm_id}: source artifact recorded "
            f"{stats['failed_calls']} failed provider call(s); an "
            "incomplete run is never reused as a control."
        )
    if stats.get("budget_exhausted"):
        raise B3ArmNotExecutable(
            f"{arm.arm_id}: source artifact exhausted its budget; reuse "
            "refused."
        )

    return payload


# ---------------------------------------------------------------------------
# Isolation
# ---------------------------------------------------------------------------

def assert_b3_isolation(root: Path) -> None:
    """
    Fail closed unless every B3 arm writes only to its own directory, with
    its own uniquely named cache, outside every protected directory.
    """

    root = root.resolve()
    seen_dirs: set[Path] = set()
    seen_caches: set[str] = set()

    for arm in ALL_ARMS:
        if arm.is_reused:
            if arm.output_dir or arm.cache_name:
                raise B3BatchError(
                    f"{arm.arm_id} reuses a control but also declares its "
                    "own output/cache; reuse arms never write."
                )
            continue

        if arm.is_blocked:
            if arm.output_dir or arm.cache_name:
                raise B3BatchError(
                    f"{arm.arm_id} is blocked but declares an output path."
                )
            continue

        if not arm.output_dir or not arm.cache_name:
            raise B3BatchError(
                f"Executable arm {arm.arm_id} is missing output/cache."
            )

        paths = b2.RunPaths.build(root / arm.output_dir, arm.cache_name)
        b2.assert_isolated_paths(
            paths,
            root=root,
            protected_dirs=B3_PROTECTED_OUTPUT_DIRS,
        )

        output = (root / arm.output_dir).resolve()
        if output in seen_dirs:
            raise B3BatchError(
                f"Duplicate B3 output directory: {arm.output_dir}"
            )
        for other in seen_dirs:
            if output == other or output in other.parents or other in output.parents:
                raise B3BatchError(
                    f"B3 output directories overlap: {arm.output_dir} and "
                    f"{other}"
                )
        seen_dirs.add(output)

        cache_rel = arm.cache_path or ""
        if cache_rel in seen_caches:
            raise B3BatchError(f"Duplicate B3 cache path: {cache_rel}")
        if cache_rel in b2.E1_CACHE_NAMES:
            raise B3BatchError(f"E1 cache name reused by B3: {cache_rel}")
        if any(cache_rel.endswith(f"/{name}") for name in b2.E1_CACHE_NAMES):
            raise B3BatchError(f"E1 cache name reused by B3: {cache_rel}")
        seen_caches.add(cache_rel)


def assert_outputs_absent(root: Path) -> list[str]:
    """
    Report which executable arms already have artifacts. An arm with a
    ``result.json`` is complete (never overwritten); an arm with a
    ``failure.json`` needs an authorized resume — both are refused by the
    driver, this just makes the state visible during preflight.
    """

    findings: list[str] = []
    for arm in EXECUTABLE_ARMS:
        output = root / arm.output_dir
        if not output.exists():
            continue
        for name in ("result.json", "failure.json", "config.json", "state.json"):
            if (output / name).exists():
                findings.append(f"{arm.arm_id}:{name}")
    return findings


# ---------------------------------------------------------------------------
# Authorization sheets
# ---------------------------------------------------------------------------

def arm_sheet(arm: ArmSpec) -> dict:
    """The full per-arm authorization sheet (§13 fields, never abbreviated)."""

    sheet: dict = {
        "batch": B3_BATCH,
        "experiment": arm.experiment,
        "arm_id": arm.arm_id,
        "label": arm.label,
        "status": arm.status,
        "b3a_group": arm_group(arm),
        "purpose": arm.purpose,
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "task_set": "T6",
        "benchmark_path": BENCHMARK_PATH,
        "tasks": list(T6_TASK_IDS),
        "task_count": TASK_COUNT,
        "population": arm.population,
        "generations": arm.generations,
        "seed": arm.seed,
        "temperature_min": DEFAULT_TEMPERATURE_MIN,
        "temperature_max": DEFAULT_TEMPERATURE_MAX,
        "tournament_size": DEFAULT_TOURNAMENT_SIZE,
        "mutation_strategy": arm.mutation_strategy,
        "mutation_rate": arm.mutation_rate,
        "crossover": arm.crossover,
        "diversity_recording": arm.record_diversity,
        "diversity_preservation": arm.diversity_preservation,
        "diversity_threshold": arm.diversity_threshold,
        "immigrant_rate": arm.immigrant_rate,
        "lineage_recording": arm.record_lineage,
        "elite_count": arm.elite_count,
        "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
        "max_retries": DEFAULT_MAX_RETRIES,
        "cache": True,
        "cache_path": arm.cache_path,
        "output": f"{arm.output_dir}/" if arm.output_dir else None,
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
    }

    if arm.is_executable:
        guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
        sheet["maximum_calls"] = guardrails.max_calls
        sheet["expected_calls"] = expected_provider_calls(arm)
        sheet["llm_guardrails"] = guardrails.model_dump()
        sheet["runs_new_provider_calls"] = True
    elif arm.is_reused:
        sheet["maximum_calls"] = 0
        sheet["expected_calls"] = 0
        sheet["runs_new_provider_calls"] = False
        sheet["reuses"] = reuse_source_result_path(arm)
        sheet["reuse_requires_exact_control_fingerprint"] = True
    else:
        sheet["maximum_calls"] = 0
        sheet["expected_calls"] = 0
        sheet["runs_new_provider_calls"] = False
        sheet["blocked_reason"] = arm.blocked_reason

    if arm.mutation_strategy == "llm_guided":
        sheet["llm_guided_mutation"] = {
            "calls_included_in_execution_budget": True,
            "mutation_allowance_calls": arm.guided_mutation_allowance,
            "expected_mutation_calls": arm.guided_mutation_allowance,
            "mutation_cache": "OFF (each guided mutation is an "
                              "independent stochastic sample)",
            "mutation_retries": DEFAULT_MAX_RETRIES,
            "mutation_sampling_temperature": 0.7,
            "mutation_max_tokens": 512,
            "authorization_gate": (
                "same per-session B3 authorization as evaluations — no "
                "separate approval, no execution without it"
            ),
            "recorded_separately": [
                "llm_guided_mutation_calls",
                "llm_guided_mutation_fallbacks",
                "random_mutation_calls",
                "evaluation_provider_calls",
                "mutation_provider_calls",
                "total_provider_calls",
                "budget_usage",
            ],
        }

    return sheet


def batch_ceiling() -> dict:
    """Combined B3 budget statement used by the authorization sheet.

    Historical (§13) view of the unsplit batch. The **execution** sheet is
    §14 / ``b3a_ceiling()``, which authorizes Group A only.
    """

    return {
        "executable_arms": len(EXECUTABLE_ARMS),
        "reused_arms": len(REUSED_ARMS),
        "blocked_arms": len(BLOCKED_ARMS),
        "total_arms": len(ALL_ARMS),
        "combined_max_calls": COMBINED_B3_MAX_CALLS,
        "expected_calls": B3_EXPECTED_CALLS,
        "contingency_max_calls_if_reuse_fails": B3_CONTINGENCY_MAX_CALLS,
        "contingency_note": (
            "Only COMBINED_B3_MAX_CALLS is covered by §13. If a shared "
            "control artifact is missing or incompatible, the arms that "
            "reuse it STOP and require a fresh authorization; the "
            "contingency figure is disclosed here so the worst case is "
            "known in advance."
        ),
        "superseded_by": "§14 B3A (b3a_ceiling) — the executable sheet",
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
    }


# ---------------------------------------------------------------------------
# Execution helpers
# ---------------------------------------------------------------------------

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def select_t6_tasks(tasks: list[BenchmarkTask]) -> list[BenchmarkTask]:
    """Restrict a loaded benchmark to exactly T6, in T6 order."""

    by_id = {task.id: task for task in tasks}
    missing = [task_id for task_id in T6_TASK_IDS if task_id not in by_id]
    if missing:
        raise B3BatchError(f"Missing T6 task ids: {missing}")
    return [by_id[task_id] for task_id in T6_TASK_IDS]


def load_t6_tasks(benchmark_path: str = BENCHMARK_PATH) -> list[BenchmarkTask]:
    tasks = load_benchmark(benchmark_path)
    selected = select_t6_tasks(tasks)
    validate_benchmark(tasks)
    if len(selected) != TASK_COUNT:
        raise B3BatchError(
            f"T6 resolved to {len(selected)} tasks, expected {TASK_COUNT}."
        )
    return selected


def build_mutation_client(executor: LLMExecutor) -> tuple[LLMClient, dict]:
    """
    Build the client chain the LLM-guided mutator calls through.

    The mutation chain shares the run's ``ExecutionBudget`` object, so
    guided-mutation calls are charged to the same ceiling as evaluations.
    It keeps its own ``BudgetedLLMClient`` (its own success/failure
    counters), retries under the run's retry policy, records latency and
    failures through the executor's instrumented raw client, and uses **no
    response cache** — every guided mutation is an independent sample.
    """

    budgeted = BudgetedLLMClient(
        executor._raw_client,
        budget=executor._budgeted_client.budget,
    )
    retrying = RetryingLLMClient(
        budgeted,
        max_retries=executor.execution.max_retries,
        retry_delay_seconds=executor.execution.retry_delay_seconds,
        sleep_fn=time.sleep,
        failure_recorder=executor._failure_recorder,
    )
    return retrying, {
        "budgeted": budgeted,
        "retrying": retrying,
    }


def _lineage_summary(generations: list[GenerationResult]) -> dict:
    """Per-generation origin counts, crossover records and parent counts."""

    per_generation = []
    total_origins: dict[str, int] = {}
    parent_count_hist: dict[str, int] = {}
    crossover_records = 0

    for generation in generations:
        records = generation.lineage or []
        origins: dict[str, int] = {}
        for record in records:
            origins[record.origin] = origins.get(record.origin, 0) + 1
            total_origins[record.origin] = total_origins.get(
                record.origin, 0
            ) + 1
            key = str(len(record.parent_ids))
            parent_count_hist[key] = parent_count_hist.get(key, 0) + 1
            if record.origin == "crossover":
                crossover_records += 1
        per_generation.append(
            {
                "generation": generation.generation,
                "lineage_count": len(records),
                "origin_counts": origins,
            }
        )

    return {
        "recorded": bool(generations and generations[0].lineage is not None),
        "total_records": sum(
            entry["lineage_count"] for entry in per_generation
        ),
        "origin_counts": total_origins,
        "parent_count_histogram": parent_count_hist,
        "crossover_origin_records": crossover_records,
        "immigrant_events": total_origins.get("immigrant", 0),
        "per_generation": per_generation,
    }


def _fitness_progression(
    generations: list[GenerationResult],
) -> list[dict]:
    return [
        {
            "generation": generation.generation,
            "best_fitness": generation.best_fitness,
            "average_fitness": generation.average_fitness,
            "best_agent_id": generation.best_agent_id,
            "diversity": generation.diversity,
            "diversity_population_size": generation.diversity_population_size,
            "preservation_triggered": generation.preservation_triggered,
            "immigrant_count": generation.immigrant_count,
            "diversity_before": generation.diversity_before,
            "diversity_after": generation.diversity_after,
        }
        for generation in generations
    ]


def _build_engine(
    arm: ArmSpec,
    config: ExperimentConfig,
    executor: AgentExecutor,
    *,
    mutator: GenomeMutator | LLGuidedMutator | None = None,
) -> EvolutionEngine:
    if mutator is None:
        mutator = GenomeMutator(
            mutation_rate=arm.mutation_rate,
            seed=arm.seed,
            strategy=MutationStrategy(arm.mutation_strategy),
            frozen_genes=config.frozen_genes,
        )

    crossover = None
    if arm.crossover:
        crossover = GenomeCrossover(seed=arm.seed)

    return EvolutionEngine(
        executor=executor,
        evaluator=Evaluator(),
        fitness_calculator=FitnessCalculator(),
        selector=TournamentSelector(
            tournament_size=config.tournament_size,
            seed=arm.seed,
        ),
        mutator=mutator,
        elite_count=arm.elite_count,
        record_best_genomes=True,
        record_evaluations=False,
        record_diversity=arm.record_diversity,
        record_lineage=arm.record_lineage,
        crossover_enabled=arm.crossover,
        crossover=crossover,
        # Preservation is wired from the arm spec, never defaulted to OFF
        # for an ON arm: an arm that declares diversity_preservation gets
        # the real immigrant path (the engine refuses to start without an
        # immigrant factory), so no silent OFF substitution is possible.
        diversity_preservation=arm.diversity_preservation,
        diversity_threshold=(
            arm.diversity_threshold
            if arm.diversity_threshold is not None else 0.5
        ),
        immigrant_rate=(
            arm.immigrant_rate if arm.immigrant_rate is not None else 0.25
        ),
        immigrant_factory_builder=immigrant_factory_builder(
            arm.seed,
            model=config.model,
            temperature_min=config.temperature_min,
            temperature_max=config.temperature_max,
            fixed_genes=config.frozen_genes,
        ),
    )


def _execute_evolution(
    arm: ArmSpec,
    config: ExperimentConfig,
    executor: AgentExecutor,
    tasks: list[BenchmarkTask],
    *,
    paths: b2.RunPaths,
    partial: dict,
    authorization: dict,
) -> tuple[EvolutionResult, LLGuidedMutator | None, dict | None]:
    """Run the engine generation by generation with honest progress."""

    population = PopulationFactory(
        seed=config.seed,
        model=config.model,
        temperature_min=config.temperature_min,
        temperature_max=config.temperature_max,
        fixed_genes=config.frozen_genes,
    ).create(size=config.population_size)

    guided_mutator: LLGuidedMutator | None = None
    mutation_instrumentation: dict | None = None

    if arm.mutation_strategy == "llm_guided":
        if not isinstance(executor, LLMExecutor):
            raise B3ArmNotExecutable(
                "LLM-guided mutation requires the real LLMExecutor so the "
                "guided-mutation calls share the run budget."
            )
        if not authorization.get("granted"):
            raise B3ArmNotExecutable(
                "LLM-guided mutation is fail-closed: it requires an "
                "explicitly granted per-session authorization."
            )
        mutation_client, instrumentation = build_mutation_client(executor)
        guided_mutator = LLGuidedMutator(
            mutation_client,
            authorized=True,
            seed=arm.seed,
            model=config.model,
        )
        mutation_instrumentation = instrumentation

    engine = _build_engine(arm, config, executor, mutator=guided_mutator or None)

    def _on_generation(generation: GenerationResult) -> None:
        partial["generations_completed"] = generation.generation + 1
        partial["fitness_progression"].append(
            {
                "generation": generation.generation,
                "best_fitness": generation.best_fitness,
                "average_fitness": generation.average_fitness,
                "diversity": generation.diversity,
            }
        )
        b2._write_state(
            paths,
            "execution_in_progress",
            experiment=arm.experiment,
            arm_id=arm.arm_id,
            generations_completed=partial["generations_completed"],
        )

    result = engine.run(
        population=population,
        tasks=tasks,
        generations=arm.generations,
        on_generation=_on_generation,
    )
    partial["generations_completed"] = len(result.generations)

    return result, guided_mutator, mutation_instrumentation


# ---------------------------------------------------------------------------
# The crash-safe runner
# ---------------------------------------------------------------------------

def run_b3_arm(
    *,
    paths: b2.RunPaths,
    arm: ArmSpec,
    executor: AgentExecutor,
    tasks: list[BenchmarkTask],
    sheet: dict,
    authorization: dict,
    root: Path,
    benchmark_path: str = BENCHMARK_PATH,
    batch: str = B3_BATCH,
    frozen_genes: dict | None = None,
    model: str = MODEL,
) -> dict:
    """
    Execute one arm and persist a validated ``result.json``.

    Any failure records ``failure.json`` with the real in-process
    counters and re-raises without writing ``result.json``, so an
    incomplete run can never be marked COMPLETED.

    ``batch`` labels the artifacts ("B3" by default; the future E8
    driver passes "E8") so no E8 run is ever mislabeled as B3 work.

    ``frozen_genes`` (A13 ablation; ``None`` for every historical B3
    arm) is recorded in ``config.json`` and in the result's
    ``configuration`` block and is applied at population initialization
    and held through mutation. It is the only scientific field an E14
    ablation arm may change relative to the control.

    ``model`` (E16 cross-model) is the model this arm runs: it is passed
    to the arm configuration (population, guided mutator, every provider
    request), to the probe, to the recorded control fingerprint and to
    the result's ``configuration.model``. It defaults to the project
    model, so every historical arm is recorded exactly as before. A
    caller running a second local model must pass the model its own
    sheet records — ``run_e16_arm`` refuses a mismatch before this
    function is reached.
    """

    if not arm.is_executable:
        raise B3ArmNotExecutable(
            f"{arm.arm_id} is {arm.status}: "
            f"{arm.blocked_reason or ('reuses ' + str(arm.reuse_of))}"
        )

    experiment = arm.experiment
    run_cache_path = str(paths.cache_path)
    guardrails = arm_guardrails(arm, run_cache_path)

    if sheet.get("maximum_calls") != guardrails.max_calls:
        raise B3BatchError(
            f"Sheet maximum_calls {sheet.get('maximum_calls')} != "
            f"computed guardrail {guardrails.max_calls}."
        )
    sheet_cache_path = Path(str(sheet.get("cache_path") or ""))
    if not sheet_cache_path.is_absolute():
        sheet_cache_path = root / sheet_cache_path
    if sheet_cache_path.resolve() != Path(run_cache_path).resolve():
        raise B3BatchError(
            f"Sheet cache_path {sheet.get('cache_path')} != run cache "
            f"{run_cache_path}."
        )

    partial: dict = {"generations_completed": 0, "fitness_progression": []}
    phase = "config"
    guided_mutator: LLGuidedMutator | None = None
    mutation_instrumentation: dict | None = None

    try:
        b2._persist_config(
            paths,
            sheet=sheet,
            authorization=authorization,
            guardrails=guardrails,
            benchmark=benchmark_identifier(benchmark_path),
            payload_extra={
                "experiment": experiment,
                "batch": batch,
                "arm": arm.as_dict(),
                "frozen_genes": frozen_genes,
                "control_fingerprint": control_fingerprint(
                    arm, model=model
                ),
                "expected_calls": expected_provider_calls(arm),
            },
        )
        b2.assert_isolated_paths(
            paths, root=root, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
        )

        config = arm_experiment_config(
            arm, frozen_genes=frozen_genes, model=model
        )

        phase = "probe"
        b2._probe(executor, sheet, model, tasks)
        b2._write_state(
            paths, "probe_completed", experiment=experiment, arm_id=arm.arm_id
        )

        phase = "execution"
        b2._write_state(
            paths, "execution_started", experiment=experiment, arm_id=arm.arm_id
        )
        result, guided_mutator, mutation_instrumentation = _execute_evolution(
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
        validate_execution_stats(stats, error_type=B3BatchError)

        if len(result.generations) != arm.generations:
            raise B3BatchError(
                f"{arm.arm_id} produced {len(result.generations)} "
                f"generations, expected {arm.generations}."
            )

        for generation in result.generations:
            if arm.record_diversity and generation.diversity is None:
                raise B3BatchError(
                    "Diversity recording requested but a generation has "
                    "no diversity value."
                )
            if arm.record_lineage and not generation.lineage:
                raise B3BatchError(
                    "Lineage recording requested but a generation has no "
                    "lineage records."
                )

        if arm.diversity_preservation:
            # Fail closed on missing preservation evidence: a preservation
            # arm must be able to show its per-generation metadata, or the
            # run is not honestly complete.
            for generation in result.generations[1:]:
                if generation.preservation_triggered is None:
                    raise B3BatchError(
                        f"{arm.arm_id}: diversity preservation is enabled "
                        f"but generation {generation.generation} recorded "
                        "no preservation metadata."
                    )

        mutation_block = None
        if guided_mutator is not None:
            if mutation_instrumentation is None:  # pragma: no cover
                raise B3BatchError("Missing mutation instrumentation.")
            budgeted = mutation_instrumentation["budgeted"]
            retrying = mutation_instrumentation["retrying"]
            guided = guided_mutator.stats()
            mutation_provider_calls = (
                budgeted.successful_calls + budgeted.failed_calls
            )
            evaluation_provider_calls = (
                stats["successful_calls"] + stats["failed_calls"]
            )

            if stats["budget_used_calls"] != (
                evaluation_provider_calls + mutation_provider_calls
            ):
                raise B3BatchError(
                    "Budget split invariant violated: total budget_used "
                    f"({stats['budget_used_calls']}) != evaluation "
                    f"({evaluation_provider_calls}) + mutation "
                    f"({mutation_provider_calls})."
                )

            mutation_block = {
                "llm_guided_mutation_calls": guided["llm_guided_mutation_calls"],
                "llm_guided_mutation_fallbacks": guided[
                    "llm_guided_mutation_fallbacks"
                ],
                "random_mutation_calls": guided["random_mutation_calls"],
                "mutation_provider_calls": mutation_provider_calls,
                "mutation_successful_calls": budgeted.successful_calls,
                "mutation_failed_calls": budgeted.failed_calls,
                "mutation_retries": retrying.retries,
                "mutation_cache": "OFF",
                "evaluation_provider_calls": evaluation_provider_calls,
                "total_provider_calls": stats["budget_used_calls"],
                "allowance": arm.guided_mutation_allowance,
            }

            if guided["llm_guided_mutation_calls"] != (
                arm.guided_mutation_allowance
            ):
                raise B3BatchError(
                    "Guided mutation attempt count "
                    f"({guided['llm_guided_mutation_calls']}) != expected "
                    f"allowance ({arm.guided_mutation_allowance})."
                )

        phase = "finalize"
        fitness_progression = _fitness_progression(result.generations)
        lineage = _lineage_summary(result.generations)
        best = max(entry["best_fitness"] for entry in fitness_progression)
        final = fitness_progression[-1]["best_fitness"]
        mean_last_generation = fitness_progression[-1]["average_fitness"]

        # The comparison note must stay true for every arm: a paired arm
        # running a different local model (E16) may not be described as
        # sharing the model with its pair.
        comparison_note = (
            f"{batch} arm run: identical model, evaluator, fitness "
            "definition, task set and telemetry as every other arm "
            "in the same comparison and as E1/E2/E4."
            if model == MODEL
            else f"{batch} arm run: this arm ran model {model} (the "
            "model recorded in configuration and in this arm's own "
            "sheet); evaluator, fitness definition, task set and "
            "telemetry are identical to every other arm in the same "
            "comparison and as E1/E2/E4."
        )

        report = {
            "experiment": experiment,
            "batch": batch,
            "arm_id": arm.arm_id,
            "arm_label": arm.label,
            "status": "COMPLETED",
            "experiment_id": str(uuid.uuid4()),
            "timestamp": _now(),
            "authorization": authorization,
            "sheet": sheet,
            "arm": arm.as_dict(),
            "control_fingerprint": control_fingerprint(arm, model=model),
            "benchmark": benchmark_identifier(benchmark_path),
            "configuration": {
                "model": model,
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
                "frozen_genes": frozen_genes,
                "crossover": arm.crossover,
                "record_diversity": arm.record_diversity,
                "diversity_preservation": arm.diversity_preservation,
                "diversity_threshold": (
                    arm.diversity_threshold
                    if arm.diversity_threshold is not None else 0.5
                ),
                "immigrant_rate": (
                    arm.immigrant_rate
                    if arm.immigrant_rate is not None else 0.25
                ),
                "record_lineage": arm.record_lineage,
                "elite_count": arm.elite_count,
                "temperature_min": DEFAULT_TEMPERATURE_MIN,
                "temperature_max": DEFAULT_TEMPERATURE_MAX,
                "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "max_retries": DEFAULT_MAX_RETRIES,
                "cache": "ON (fresh isolated file, never another arm's)",
                "cache_path": arm.cache_path,
            },
            "fitness_progression": fitness_progression,
            "fitness": {
                "best": best,
                "final_generation_best": final,
                "final_generation_mean": mean_last_generation,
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
                    "preservation_triggered": entry[
                        "preservation_triggered"
                    ],
                    "immigrant_count": entry["immigrant_count"],
                    "diversity_before": entry["diversity_before"],
                    "diversity_after": entry["diversity_after"],
                }
                for entry in fitness_progression
            ],
            "lineage": lineage,
            "llm_guided_mutation": mutation_block,
            "llm_guardrails": guardrails.model_dump(),
            "llm_execution": stats,
            "cost_convention": {
                "provider_monetary_cost": "not_applicable_local_ollama",
                "local_execution_cost": "not_measured",
            },
            "notes": [
                comparison_note,
                "Single seed (42): descriptive comparisons only, no "
                "significance claim.",
                "Never compared against historical mock data.",
            ],
        }

        b2.atomic_write_json(paths.result_path, report)
        b2._write_state(
            paths, "completed", experiment=experiment, arm_id=arm.arm_id
        )
        return report

    except BaseException as error:
        failure_partial = dict(partial)
        if guided_mutator is not None:
            failure_partial["llm_guided_mutation"] = guided_mutator.stats()
        b2._record_failure(
            paths,
            experiment=experiment,
            phase=phase,
            error=error,
            stats=b2._executor_stats(executor),
            partial=failure_partial,
        )
        raise
