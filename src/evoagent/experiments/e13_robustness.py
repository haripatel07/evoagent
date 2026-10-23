"""E13 robustness preparation: one fixed target genome, k=3 x T18, cache OFF.

E13 (batch B5) measures how stable a single fixed genome's fitness is under
provider nondeterminism:

    R = max(0, 1 - 2 * SD(f_1 ... f_k)),  k = 3

Status: **PREPARED / UNPERFORMED**. Nothing here executes anything: no
provider calls, no model pulls, no writes under ``results/``. The exact
authorization string is on file but has never been typed in a session;
the driver gate (``scripts/run_e13.py``) stays closed.

Target design clarification (recorded 2026-09-29, BEFORE any E13 run):

* E1's artifact (``results/final/e1_research_fresh/result.json``) did
  **not** persist evolved genomes — only ``record_best_genomes: true``
  and the manual baseline genome.
* The three final evolved elites were **reconstructed offline** from
  lineage/elitism evidence + deterministic ``PopulationFactory``:
  seed 42 ``direct/concise/self_check/0.24``, seed 43
  ``plan_first/concise/self_check/0.6``, seed 44
  ``plan_first/concise/none/0.12``.
* All three **tie at final fitness 0.5556** (stdev 0.0) and no fitness
  tie-break rule exists in the record.
* E13's planned budget (~55 = 3 x 18 + 1 probe) specifies **one** genome
  re-evaluated k=3 times, so E13 pre-specifies the **seed-42 primary
  evolved elite** as its single deterministic target.

This is a pre-specified E13 design clarification — **not** an existing
rule in the earlier documentation and **not** a claim that seed 42 was
empirically superior (its fitness ties the other two; it only follows
E1's primary-run convention). The target genome is **reconstructed
evidence, not an original persisted E1 genome artifact**; that
limitation is repeated in ``docs/authorization.md`` §19, in the E13
artifact, and in any E13 report. The manual baseline (0.6111) is not
eligible: E13 targets the evolved E1 best genome.

E1 and E8 artifacts are never modified, overwritten or reused.
"""

from __future__ import annotations

import json
from pathlib import Path

from evoagent.agents.genome import AgentGenome
from evoagent.benchmarks.loader import load_research_benchmark
from evoagent.benchmarks.task import BenchmarkTask
from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.individual import Individual
from evoagent.evolution.population import Population
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3_PROTECTED_OUTPUT_DIRS,
    BENCHMARK_PATH,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROVIDER_POLICY,
)
from evoagent.experiments.research import benchmark_identifier
from evoagent.experiments.robustness import (
    ROBUSTNESS_K_MIN,
    compute_robustness,
    evaluate_robustness,
)
from evoagent.llm.config import LLMExecutionConfig
from evoagent.experiments.runner_support import (
    build_llm_guardrails,
    probe_provider,
    validate_execution_stats,
)
from evoagent.llm.client import LLMError  # noqa: F401  (re-exported for drivers)

E13_BATCH = "E13"
E13_AUTHORIZATION_BATCH = "B5"
E13_EXPERIMENT_ID = "e13_robustness"


class E13Error(RuntimeError):
    """Fail-closed error for E13 preparation/execution checks."""


# --- Protocol constants (recomputed from current source where possible) -----

E13_K = 3
E13_TASK_SET = "T18"
E13_TASK_IDS: tuple[str, ...] = (
    "instr_001", "instr_002", "instr_003",
    "reas_001", "reas_002", "reas_003",
    "struct_001", "struct_002", "struct_003",
    "ver_001", "ver_002", "ver_003",
    "plan_001", "plan_002", "plan_003",
    "code_001", "code_002", "code_003",
)
E13_TASK_COUNT = len(E13_TASK_IDS)

# Budget: required = k x tasks = 3 x 18 = 54 evaluations;
# ceiling = required + probe(1) + retry headroom(2) = 57
# (runner_support.build_llm_guardrails(tasks, k, 1) recomputes this).
# Expected = 54 evaluations + 1 probe = 55 (the plan's "~55").
E13_REQUIRED_CALLS = E13_K * E13_TASK_COUNT  # 54
E13_MAX_CALLS = 57
E13_EXPECTED_CALLS = 55

E13_ROBUSTNESS_FORMULA = "R = max(0, 1 - 2 * SD(f_i))"

# --- Fresh, isolated output (no historical artifact is written or read) -----

E13_OUTPUT_DIR = "results/final/e13_robustness"
# Declared only so path-isolation checks are uniform. Cache is OFF, so this
# file must never exist; preflight asserts that.
E13_CACHE_NAME = "e13_cache_off.json"
E13_CACHE_PATH = f"{E13_OUTPUT_DIR}/{E13_CACHE_NAME}"

# E1 evidence source (read-only).
E1_ARTIFACT = "results/final/e1_research_fresh/result.json"

# E1 primary run seed the target was reconstructed from (evidence only —
# E13 itself performs no evolution and draws no random stream).
E13_SOURCE_SEED = 42
E13_E1_TEMPERATURE_MIN = 0.0
E13_E1_TEMPERATURE_MAX = 1.0
E13_FINAL_EVOLVED_FITNESS = 0.5555555555555556
E13_BASELINE_FITNESS = 0.6111111111111112

# --- The single fixed target genome ----------------------------------------

E13_TARGET_GENOME_SPEC: dict = {
    "model": MODEL,
    "system_prompt": "You are a coding assistant.",
    "planning_strategy": "direct",
    "reasoning_strategy": "concise",
    "verification_strategy": "self_check",
    "temperature": 0.24,
    "max_tokens": None,
}

E13_TARGET_GENOME_SUMMARY = (
    "reconstructed seed-42 primary evolved elite from E1: "
    "model qwen2.5:1.5b, system_prompt \"You are a coding assistant.\", "
    "planning direct, reasoning concise, verification self_check, "
    "temperature 0.24 (final evolved fitness 0.5556)"
)

E13_TARGET_RECONSTRUCTED_ELITES: dict[int, dict] = {
    42: {"planning_strategy": "direct", "reasoning_strategy": "concise",
         "verification_strategy": "self_check", "temperature": 0.24},
    43: {"planning_strategy": "plan_first", "reasoning_strategy": "concise",
         "verification_strategy": "self_check", "temperature": 0.6},
    44: {"planning_strategy": "plan_first", "reasoning_strategy": "concise",
         "verification_strategy": "none", "temperature": 0.12},
}


def e13_target_genome() -> AgentGenome:
    """The single fixed E13 target genome (validates against AgentGenome)."""

    return AgentGenome(**E13_TARGET_GENOME_SPEC)


def e13_reconstruct_seed42_elite() -> AgentGenome:
    """Reconstruct E1 seed-42 generation-0 best individual offline.

    Deterministic: ``PopulationFactory`` performs no LLM calls. With
    E1's configuration (seed 42, temperature range 0.0-1.0, model
    qwen2.5:1.5b) generation 0's best agent was ``agent_001``, carried
    unchanged by elitism through the final generation.
    """

    population = PopulationFactory(
        seed=E13_SOURCE_SEED,
        model=MODEL,
        temperature_min=E13_E1_TEMPERATURE_MIN,
        temperature_max=E13_E1_TEMPERATURE_MAX,
    ).create(size=4)
    return population.get("agent_001").genome


def e13_target_evidence(root: Path) -> dict:
    """
    Verify the target against E1's artifact — offline, read-only.

    Fails closed (``E13Error``) if any lineage/tie/reconstruction check
    does not hold, so a changed or misremembered target can never reach
    execution.

    Every returned item labels its evidence source; reconstructed genome
    fields are labeled RECONSTRUCTED, never persisted.
    """

    artifact_path = root / E1_ARTIFACT
    if not artifact_path.exists():
        raise E13Error(f"E1 artifact missing: {artifact_path}")

    payload = json.loads(artifact_path.read_text(encoding="utf-8"))
    metadata = payload.get("metadata") or {}
    config = metadata.get("configuration") or {}

    problems: list[str] = []

    if config.get("run_seeds") != [42, 43, 44]:
        problems.append(f"E1 run_seeds {config.get('run_seeds')}")
    if config.get("seed") != E13_SOURCE_SEED:
        problems.append(f"E1 primary seed {config.get('seed')}")
    if config.get("model") != MODEL:
        problems.append(f"E1 model {config.get('model')}")
    if config.get("temperature_min") != E13_E1_TEMPERATURE_MIN:
        problems.append(f"E1 temperature_min {config.get('temperature_min')}")
    if config.get("temperature_max") != E13_E1_TEMPERATURE_MAX:
        problems.append(f"E1 temperature_max {config.get('temperature_max')}")
    if config.get("record_best_genomes") is not True:
        problems.append("E1 record_best_genomes is not true")
    if "best_genomes" in metadata:
        problems.append("E1 metadata unexpectedly persists best_genomes")
    if "best_genome" in json.dumps(
        metadata.get("fitness_progression")
    ):
        problems.append("fitness_progression unexpectedly persists a genome")

    runs = {
        run["seed"]: run["generations"]
        for run in metadata.get("fitness_progression", [])
    }
    if sorted(runs) != [42, 43, 44]:
        problems.append(f"fitness_progression seeds {sorted(runs)}")

    seed42 = runs.get(42) or []
    if not seed42 or seed42[0].get("best_agent_id") != "agent_001":
        problems.append("seed 42 generation-0 best is not agent_001")
    for generation in seed42:
        if generation.get("best_agent_id") != "agent_001":
            problems.append(
                "seed 42 elite chain broken at generation "
                f"{generation.get('generation')}"
            )
        if generation.get("best_fitness") != E13_FINAL_EVOLVED_FITNESS:
            problems.append(
                "seed 42 best_fitness "
                f"{generation.get('best_fitness')} != 0.5556"
            )

    # The other two seeds tie: generation-0 best is agent_002 in both,
    # carried by elitism (renumbered to agent_001) to the final
    # generation. Every generation of every run must sit at 0.5556 —
    # the three final elites are indistinguishable by fitness.
    for seed in (43, 44):
        generations = runs.get(seed) or []
        if not generations or generations[0].get("best_agent_id") != "agent_002":
            problems.append(f"seed {seed} generation-0 best is not agent_002")
    for seed, generations in runs.items():
        for generation in generations:
            if generation.get("best_fitness") != E13_FINAL_EVOLVED_FITNESS:
                problems.append(
                    f"seed {seed} generation {generation.get('generation')} "
                    f"best_fitness {generation.get('best_fitness')} != 0.5556"
                )

    repeated = (payload.get("repeated_runs") or {}).get(
        "evolved_best_fitness"
    ) or {}
    if repeated.get("count") != 3 or repeated.get("stdev") != 0.0:
        problems.append(
            f"repeated_runs.evolved_best_fitness {repeated}"
        )
    if repeated.get("mean") != E13_FINAL_EVOLVED_FITNESS:
        problems.append(f"evolved_best_fitness mean {repeated.get('mean')}")

    baseline = payload.get("baseline") or {}
    if round(float(baseline.get("overall_mean_score", -1)), 4) != 0.6111:
        problems.append(
            f"baseline fitness {baseline.get('overall_mean_score')}"
        )

    target = e13_target_genome()
    reconstructed = e13_reconstruct_seed42_elite()
    if reconstructed.model_dump() != target.model_dump():
        problems.append(
            "reconstructed seed-42 elite "
            f"{reconstructed.model_dump()} != declared target "
            f"{target.model_dump()}"
        )

    if problems:
        raise E13Error(
            "E13 target evidence check failed: " + "; ".join(problems)
        )

    return {
        "evidence_status": "RECONSTRUCTED_FROM_E1_LINEAGE",
        "target_genome_persisted_in_e1": False,
        "e1_artifact": E1_ARTIFACT,
        "e1_configuration": {
            "run_seeds": [42, 43, 44],
            "model": MODEL,
            "temperature_range": [E13_E1_TEMPERATURE_MIN, E13_E1_TEMPERATURE_MAX],
            "record_best_genomes": True,
            "best_genomes_persisted": False,
        },
        "seed42_elite_chain": [
            {
                "generation": generation["generation"],
                "best_agent_id": generation["best_agent_id"],
                "best_fitness": generation["best_fitness"],
            }
            for generation in seed42
        ],
        "tie": {
            "seeds": [42, 43, 44],
            "final_evolved_fitness_mean": repeated["mean"],
            "final_evolved_fitness_stdev": repeated["stdev"],
            "reconstructed_elites": E13_TARGET_RECONSTRUCTED_ELITES,
            "documented_tie_break_rule": None,
        },
        "reconstruction_check": (
            "PopulationFactory(seed=42, model=qwen2.5:1.5b, "
            "temperature 0.0-1.0).create(4)['agent_001'].genome equals "
            "the declared target genome byte-for-byte"
        ),
        "selection_basis": (
            "E13 design clarification 2026-09-29: E13's ~55-call plan "
            "(3 x 18 + 1 probe) specifies one genome repeated k=3 times; "
            "seed 42 is E1's primary run. Not an earlier documented rule; "
            "not a claim seed 42 was empirically superior."
        ),
        "manual_baseline_not_eligible": {
            "genome": (baseline.get("genome") or {}),
            "fitness": baseline.get("overall_mean_score"),
            "reason": (
                "E13 targets the evolved E1 best genome; the manual "
                "baseline is not an evolved genome."
            ),
        },
    }


# --- Tasks, guardrails, isolation -------------------------------------------


def load_t18_tasks() -> list[BenchmarkTask]:
    """Load the full T18 research benchmark and fail closed unless exact."""

    tasks = load_research_benchmark()
    ids = [task.id for task in tasks]
    if tuple(ids) != E13_TASK_IDS:
        raise E13Error(f"T18 resolved to {ids}, expected {list(E13_TASK_IDS)}")
    return tasks


def e13_execution_config() -> LLMExecutionConfig:
    """
    Exact E13 guardrails, recomputed from current source.

    ``build_llm_guardrails(tasks=18, k=3, generations=1)`` yields
    ``max_calls = 3 * 18 + 1 probe + 2 retry headroom = 57``; E13 then
    turns caching OFF (the plan requires cache OFF / independent
    samples), so no cache file is ever read or written.
    """

    guardrails = build_llm_guardrails(
        E13_TASK_COUNT,
        E13_K,
        1,
        cache_path=E13_CACHE_PATH,
    )
    if guardrails.max_calls != E13_MAX_CALLS:
        raise E13Error(
            f"recomputed guardrail {guardrails.max_calls} != "
            f"{E13_MAX_CALLS}"
        )
    return LLMExecutionConfig(
        max_calls=guardrails.max_calls,
        max_retries=guardrails.max_retries,
        retry_delay_seconds=guardrails.retry_delay_seconds,
        use_cache=False,
        cache_path=None,
        timeout_seconds=guardrails.timeout_seconds,
    )


def e13_budget_summary() -> dict:
    """Exact budget numbers with their derivations (offline, from source)."""

    recomputed = build_llm_guardrails(
        E13_TASK_COUNT, E13_K, 1, cache_path=E13_CACHE_PATH
    )
    execution = e13_execution_config()
    if recomputed.max_calls != E13_MAX_CALLS:
        raise E13Error(f"recomputed {recomputed.max_calls} != {E13_MAX_CALLS}")
    if execution.max_calls != E13_MAX_CALLS:
        raise E13Error(f"execution config {execution.max_calls} != {E13_MAX_CALLS}")
    if execution.use_cache is not False or execution.cache_path is not None:
        raise E13Error("E13 must run with cache OFF (use_cache False, no path)")
    if E13_K * E13_TASK_COUNT != E13_REQUIRED_CALLS:
        raise E13Error("required-call arithmetic changed")
    if E13_REQUIRED_CALLS + 1 + 2 != E13_MAX_CALLS:
        raise E13Error("ceiling arithmetic changed")
    if E13_REQUIRED_CALLS + 1 != E13_EXPECTED_CALLS:
        raise E13Error("expected-call arithmetic changed")
    if E13_K != ROBUSTNESS_K_MIN:
        raise E13Error(f"k={E13_K} != ROBUSTNESS_K_MIN={ROBUSTNESS_K_MIN}")

    return {
        "required_evaluations": E13_REQUIRED_CALLS,
        "probe_allowance": 1,
        "retry_headroom": 2,
        "maximum_calls": E13_MAX_CALLS,
        "expected_calls": E13_EXPECTED_CALLS,
        "maximum_derivation": (
            "k 3 x tasks 18 = 54 evaluations + 1 probe allowance "
            "+ 2 retry headroom = 57 "
            "(runner_support.build_llm_guardrails recomputed from source)"
        ),
        "expected_derivation": (
            "54 evaluations (3 identical re-evaluations x 18 tasks, "
            "cache OFF so no hits) + 1 provider probe = 55 (the plan's "
            "~55 estimate)"
        ),
        "cache": "OFF (independent samples; no cache file exists)",
        "retries": execution.max_retries,
        "timeout_seconds": execution.timeout_seconds,
    }


def e13_run_paths(root: Path) -> b2.RunPaths:
    """Fresh isolated E13 paths (output dir is created only at execution)."""

    return b2.RunPaths.build(
        (root / E13_OUTPUT_DIR).resolve(), E13_CACHE_NAME
    )


def e13_assert_isolation(root: Path) -> None:
    """
    Fail closed unless E13 writes only inside its own fresh directory.

    The output directory must not exist yet, the (never-written) cache
    path must not exist, and the directory must sit outside every
    protected E0/E1/E2/E4 directory and every B3/E8 arm directory.
    """

    from evoagent.experiments.b3_batch import ALL_ARMS

    paths = e13_run_paths(root)
    b2.assert_isolated_paths(
        paths, root=root, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
    )

    root_resolved = root.resolve()
    output_resolved = paths.output_dir.resolve()

    for arm in ALL_ARMS:
        if not arm.output_dir:
            continue
        arm_dir = (root_resolved / arm.output_dir).resolve()
        if output_resolved == arm_dir:
            raise E13Error(
                f"E13 output collides with B3 arm {arm.arm_id} "
                f"({arm.output_dir})"
            )

    for relative in (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
    ):
        foreign = (root_resolved / relative).resolve()
        if output_resolved == foreign or foreign in output_resolved.parents:
            raise E13Error(f"E13 output overlaps {relative}")

    if paths.output_dir.exists():
        raise E13Error(
            f"E13 output dir already exists: {paths.output_dir} — E13 "
            "requires a fresh directory (refusing to overwrite)"
        )
    if paths.cache_path.exists():
        raise E13Error(
            f"E13 cache file exists at {paths.cache_path} — cache is OFF; "
            "refusing to run against an existing cache"
        )


def e13_assert_no_overwrite(root: Path) -> None:
    """Fail closed unless every E13 write target is still free."""

    paths = e13_run_paths(root)
    problems: list[str] = []
    if paths.output_dir.exists():
        problems.append(f"output dir exists: {paths.output_dir}")
    for path in (paths.result_path, paths.failure_path, paths.config_path):
        if path.exists():
            problems.append(f"exists: {path}")
    if problems:
        raise E13Error(
            "E13 overwrite check failed: " + "; ".join(problems)
        )


# --- Metrics the run must preserve (never fabricated) -----------------------


def e13_metrics_manifest() -> dict[str, str]:
    """Every required metric and exactly where an E13 run records it."""

    return {
        "each repetition's raw fitness": (
            "result.json: robustness.raw_fitness (list of k floats, "
            "repetition order)"
        ),
        "per-task fitness": (
            "result.json: robustness.per_task_scores "
            "(task_id -> list of k scores) and "
            "robustness.per_task_correct (task_id -> list of k flags)"
        ),
        "mean fitness": "result.json: robustness.mean",
        "standard deviation": (
            "result.json: robustness.stdev (sample SD, statistics.stdev)"
        ),
        "robustness_R": (
            "result.json: robustness.robustness_R "
            f"({E13_ROBUSTNESS_FORMULA})"
        ),
        "per-task consistency": (
            "result.json: robustness.per_task_consistency "
            "(fraction of tasks with identical correct flags across k "
            "repetitions)"
        ),
        "failures and retries": (
            "result.json: llm_execution.failed_calls, "
            "llm_execution.failure_events, llm_execution.failure_counts, "
            "llm_execution.retries; any incomplete run instead writes "
            "failure.json (status INCOMPLETE_NOT_COMPLETED, "
            "result_written=false) and never result.json"
        ),
        "latency telemetry": (
            "result.json: llm_execution.latency (per-call aggregates "
            "recorded by LLMExecutor)"
        ),
        "token usage or honest unavailable state": (
            "result.json: llm_execution.tokens when the local provider "
            "reports usage; otherwise the field stays unavailable — "
            "never estimated or fabricated"
        ),
        "cache hits/misses": (
            "result.json: llm_execution.cache_hits and cache_misses — "
            "both must be 0 because cache is OFF"
        ),
        "provider calls": (
            "result.json: llm_execution.successful_calls + failed_calls "
            "(== budget_used_calls, must stay <= 57)"
        ),
        "budget usage": (
            "result.json: llm_execution.budget_used_calls / "
            "budget_max_calls / budget_remaining / budget_exhausted; "
            "llm_guardrails carries the authorized ceiling 57"
        ),
        "limitations": (
            "result.json: robustness.limitations (A7 list) + "
            "limitations (E13-specific: k=3, no statistical significance, "
            "single model, reconstructed target)"
        ),
    }


# --- The sheet (prepared, never granted) ------------------------------------

E13_CONFIRMATION = (
    "I authorize this exact E13 robustness experiment (batch B5, single "
    "fixed target genome, k=3 re-evaluations): Provider: local Ollama "
    "only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; "
    "Benchmark: T18 exactly (all 18 tasks from "
    "benchmarks/research_tasks.yaml: instr_001, instr_002, instr_003, "
    "reas_001, reas_002, reas_003, struct_001, struct_002, struct_003, "
    "ver_001, ver_002, ver_003, plan_001, plan_002, plan_003, code_001, "
    "code_002, code_003). Target genome (fixed; identical across all "
    "repetitions; no tuning between repetitions): model qwen2.5:1.5b, "
    "system prompt \"You are a coding assistant.\", planning direct, "
    "reasoning concise, verification self_check, temperature 0.24 — the "
    "reconstructed seed-42 primary evolved elite from E1 (final evolved "
    "fitness 0.5556; the three seeds' evolved elites tie at 0.5556 with "
    "no documented tie-break; selected because E13's ~55-call estimate "
    "specifies one genome repeated k=3 times; recorded 2026-09-29 as a "
    "pre-specified E13 design clarification, not an existing earlier "
    "rule and not a claim that seed 42 was empirically superior; "
    "reconstructed evidence, not a persisted E1 genome artifact; the "
    "manual baseline 0.6111 is not eligible because E13 targets the "
    "evolved E1 best genome). Protocol: k=3 identical re-evaluations of "
    "that one genome over T18, cache OFF (independent samples, no cache "
    "file), same evaluator and executor configuration across "
    "repetitions, R = max(0, 1 - 2 x SD(f_i)), recording each "
    "repetition's raw fitness, per-task fitness, mean, standard "
    "deviation, robustness_R, per-task consistency, failures/retries "
    "telemetry and limitations (k=3, no statistical significance). "
    "Guardrails recomputed from source: maximum 57 provider calls "
    "(3 x 18 = 54 evaluations + 1 probe + 2 retry headroom), expected "
    "55 (54 + 1 probe), retries 2, timeout 60 seconds. Output: fresh "
    "results/final/e13_robustness/ (config.json before any call, then "
    "result.json; failure.json only on an incomplete run). Cloud "
    "fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls. E1, "
    "E2, E4, E8, E0 and every historical artifact and cache are never "
    "modified, overwritten or reused; E1's result.json and all "
    "protected artifacts stay byte-identical. No E13 execution has "
    "occurred: this string has never been typed and gate "
    "E13_AUTHORIZATION_GRANTED stays False until it is confirmed "
    "verbatim in the session that executes."
)


def e13_sheet() -> dict:
    """The complete prepared E13 authorization sheet (never abbreviated)."""

    budget = e13_budget_summary()

    return {
        "batch": E13_BATCH,
        "authorization_batch": E13_AUTHORIZATION_BATCH,
        "status": "PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED — NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "experiment_purpose": (
            "E13: robustness of the E1 best evolved genome configuration — "
            "stability of fitness under provider nondeterminism "
            "(descriptive only)"
        ),
        "design_clarification": (
            "E13 target clarified 2026-09-29 before execution: E1 did not "
            "persist evolved genomes; three reconstructed final elites tie "
            "at 0.5556 with no documented tie-break; E13's ~55-call plan "
            "specifies one genome x k=3, so the seed-42 primary evolved "
            "elite is the pre-specified deterministic target. Not an "
            "earlier documented rule; not a claim seed 42 was empirically "
            "superior; reconstructed evidence, not a persisted artifact."
        ),
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "benchmark_path": BENCHMARK_PATH,
        "task_set": E13_TASK_SET,
        "tasks": list(E13_TASK_IDS),
        "task_count": E13_TASK_COUNT,
        "target_genome": E13_TARGET_GENOME_SPEC,
        "target_genome_summary": E13_TARGET_GENOME_SUMMARY,
        "target_reconstructed": True,
        "target_source_seed": E13_SOURCE_SEED,
        "protocol": {
            "k": E13_K,
            "formula": E13_ROBUSTNESS_FORMULA,
            "cache": "OFF (independent samples; no cache file)",
            "identical_configuration_across_repetitions": True,
            "parameter_tuning_between_repetitions": False,
            "evaluator": "benchmark partial-credit scoring (unchanged)",
            "executor": "LLMExecutor (same chain for all repetitions)",
            "population": "n/a (single fixed genome, no evolution)",
            "generations": "n/a (no evolution)",
        },
        "budget": budget,
        "maximum_calls": budget["maximum_calls"],
        "expected_calls": budget["expected_calls"],
        "timeout_seconds": budget["timeout_seconds"],
        "max_retries": budget["retries"],
        "cache_policy": budget["cache"],
        "output": E13_OUTPUT_DIR,
        "cache_path": E13_CACHE_PATH,
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
        "no_historical_substitute": (
            "E13 is a fresh run writing only to results/final/e13_robustness/. "
            "E1, E2, E4, E8 and all historical results/caches are never "
            "reused, modified or overwritten."
        ),
        "metrics": e13_metrics_manifest(),
        "confirmation": {
            "string": E13_CONFIRMATION,
            "typed_in_session": False,
            "granted": False,
        },
    }


# --- Execution (crash-safe; called only by an authorized driver) ------------


def run_e13(
    *,
    paths: b2.RunPaths,
    executor,
    tasks: list[BenchmarkTask],
    sheet: dict,
    authorization: dict,
    root: Path,
    target: AgentGenome | None = None,
    evidence: dict | None = None,
    k: int = E13_K,
) -> dict:
    """
    Execute E13 and persist a validated ``result.json``.

    Any failure records ``failure.json`` with the real in-process
    counters and re-raises without writing ``result.json``, so an
    incomplete run can never be marked COMPLETED. ``config.json`` is
    persisted before the first provider call. The declared cache path
    must not exist and must never be created (cache OFF).
    """

    target = target if target is not None else e13_target_genome()
    guardrails = e13_execution_config()

    if sheet.get("maximum_calls") != guardrails.max_calls:
        raise E13Error(
            f"sheet maximum_calls {sheet.get('maximum_calls')} != "
            f"computed guardrail {guardrails.max_calls}"
        )
    if sheet.get("expected_calls") != E13_EXPECTED_CALLS:
        raise E13Error(
            f"sheet expected_calls {sheet.get('expected_calls')} != "
            f"{E13_EXPECTED_CALLS}"
        )
    if k != E13_K:
        raise E13Error(f"k={k} != {E13_K}; E13 protocol is fixed at k=3")

    # Freshness/collision checks run BEFORE the try block so a refused
    # run never writes anything — not even failure.json — into a directory
    # it is not allowed to touch (a previous attempt's records stay intact).
    e13_assert_isolation(root)
    e13_assert_no_overwrite(root)

    phase = "config"
    partial: dict = {"repetitions_completed": 0}
    stats: dict = {}

    try:
        b2._persist_config(
            paths,
            sheet=sheet,
            authorization=authorization,
            guardrails=guardrails,
            benchmark=benchmark_identifier(BENCHMARK_PATH),
            payload_extra={
                "experiment": E13_BATCH,
                "batch": E13_AUTHORIZATION_BATCH,
                "experiment_id": E13_EXPERIMENT_ID,
                "expected_calls": E13_EXPECTED_CALLS,
                "target_genome": target.model_dump(),
                "target_evidence": evidence,
                "protocol": sheet.get("protocol"),
            },
        )
        b2.assert_isolated_paths(
            paths, root=root, protected_dirs=B3_PROTECTED_OUTPUT_DIRS
        )
        if paths.cache_path.exists():
            raise E13Error(
                f"cache is OFF but {paths.cache_path} exists; refusing"
            )

        # One cheap provider probe with the target genome itself.
        phase = "probe"
        population = Population(
            generation=0,
            individuals=[Individual(id="e13_probe", genome=target)],
        )
        probe_provider(executor, population, tasks, error_type=E13Error)
        b2._write_state(paths, "probe_completed", experiment=E13_BATCH)

        phase = "execution"
        robustness = evaluate_robustness(
            target,
            tasks,
            executor=executor,
            k=k,
            agent_id="e13_target",
        )
        partial["repetitions_completed"] = len(robustness["raw_fitness"])
        partial["robustness_R"] = robustness["robustness_R"]
        b2._write_state(
            paths, "robustness_completed", experiment=E13_BATCH, k=k
        )

        phase = "validation"
        stats = b2._executor_stats(executor)
        validate_execution_stats(stats, error_type=E13Error)
        if stats.get("cache_hits") or stats.get("cache_misses"):
            raise E13Error(
                "cache is OFF but the executor reported cache activity: "
                f"{stats.get('cache_hits')}/{stats.get('cache_misses')}"
            )
        if stats.get("budget_used_calls", 0) > E13_MAX_CALLS:
            raise E13Error(
                f"budget used {stats.get('budget_used_calls')} exceeds "
                f"ceiling {E13_MAX_CALLS}"
            )

        report = {
            "experiment_id": E13_EXPERIMENT_ID,
            "experiment": E13_BATCH,
            "authorization_batch": E13_AUTHORIZATION_BATCH,
            "status": "COMPLETED",
            "timestamp": b2._now(),
            "authorization": authorization,
            "sheet_status": sheet.get("status"),
            "target": {
                "genome": target.model_dump(),
                "reconstructed": True,
                "source": E13_TARGET_GENOME_SUMMARY,
                "evidence": evidence,
            },
            "protocol": {
                "k": k,
                "formula": E13_ROBUSTNESS_FORMULA,
                "task_set": E13_TASK_SET,
                "task_ids": [task.id for task in tasks],
                "cache": "OFF",
                "identical_configuration_across_repetitions": True,
                "parameter_tuning_between_repetitions": False,
            },
            "robustness": robustness,
            "llm_guardrails": guardrails.model_dump(),
            "llm_execution": stats,
            "provider": PROVIDER_POLICY,
            "endpoint": ENDPOINT,
            "model": MODEL,
            "cost_convention": "not_applicable_local_ollama",
            "limitations": list(robustness.get("limitations", [])) + [
                "Single fixed target genome; no evolution in E13 itself.",
                "Target genome is reconstructed evidence from E1, not a "
                "persisted E1 genome artifact.",
                "k=3 gives a coarse SD estimate; no statistical "
                "significance is claimed from one robustness run.",
            ],
            "notes": [
                "Pre-specified E13 design clarification (2026-09-29): the "
                "seed-42 primary evolved elite is the deterministic "
                "target because the seeds tie at 0.5556 and E13's budget "
                "specifies one genome x k=3; not a claim seed 42 was "
                "empirically superior.",
                "Cache OFF by design: every repetition is an independent "
                "sample under provider nondeterminism.",
            ],
        }
        b2.atomic_write_json(paths.result_path, report)
        b2._write_state(paths, "completed", experiment=E13_BATCH)
        return report

    except BaseException as exc:
        try:
            stats = b2._executor_stats(executor)
        except Exception:  # pragma: no cover - defensive
            stats = stats or {}
        b2._record_failure(
            paths,
            experiment=E13_BATCH,
            phase=phase,
            error=exc,
            stats=stats,
            partial=partial,
        )
        raise
