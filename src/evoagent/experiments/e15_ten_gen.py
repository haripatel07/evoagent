"""E15 10-generation study preparation: one T6 run at generations 10 (batch B5).

E15 executes the pre-registered ``docs/experiment.md`` matrix row
literally: T6, population 4, generations 10, seed 42 — one single run
(no arms, no control re-run, no baseline re-billing) that exercises the
A14 10-generation readiness path against the real local provider.

Status: **PREPARED / UNPERFORMED**. Nothing here executes anything: no
provider calls, no model pulls, no writes under ``results/``. The exact
authorization string (§21 in ``docs/authorization.md``) is on file but
has never been typed; the driver gate (``scripts/run_e15.py``) stays
closed.

Design record (all decisions recorded 2026-09-29, BEFORE any E15 run):

* **Matrix literal.** The E15 plan row (``docs/experiment.md``) is
  executed as written: T6, population 4, generations 10, seed 42, one
  single run. The row's estimate ("~187 / ~243 guardrail (ESTIMATED)")
  is reconciled against current source: the ceiling **243** is exact
  (``build_llm_guardrails(6, 4, 10)`` = 4×6×10 + 1 probe + 2 retry
  headroom, the same arithmetic ``test_phase_d5_a14`` asserts), while
  expected calls are **186** (``b3_batch.expected_provider_calls`` =
  4×6 + 9×(4−1)×6; the probe shares generation 0's first cache key,
  measured at E0) versus the matrix's "~187", which counts the probe as
  a separate line item — a one-call presentation difference, both
  within the same 243 ceiling.
* **No tuning from prior results.** Every parameter comes from the
  pre-registered matrix row and the shared B3 defaults; E13's and
  E14's outcomes (and every other completed experiment) played no role
  in this design and are never consulted to adjust configuration.
* **Single run, honest limitation.** One run at one seed (42): results
  are descriptive only. There is no control arm inside E15, no
  significance testing, and no claim of convergence, superiority,
  efficiency or generalization before or after execution
  (``E15_NO_CLAIM_NOTE``).
* **Telemetry recorded as the current runner supports it.** Per-
  generation fitness progression, per-generation diversity, lineage
  summary (origin counts per generation; individual parent records are
  not persisted), fitness block, provider/cache/failure/latency
  telemetry in ``llm_execution``, token aggregates only when genuinely
  reported by the local provider (cache-ON totals carry the
  stale-duplicate-sample caveat documented in E12 — never estimated).
  Per-task evaluations and evolved genomes are honestly NOT recorded
  (``record_evaluations=false``).

Task set is T6 exactly (one task per category; validity rule: never mix
T6 and T18 within a comparison). Cache is ON, one isolated file for this
run, never shared with any other experiment or seed. The shared
crash-safe runner (``b3_batch.run_b3_arm``) executes: config.json
before any call, honest failure.json (never result.json) for an
incomplete run, result.json only for a validated COMPLETED run; an
incomplete run is never resumed under this sheet.

E0, E1, E2, E4, E5–E14 and every historical artifact/cache are never
modified, overwritten or reused.
"""

from __future__ import annotations

from pathlib import Path

from evoagent.benchmarks.task import BenchmarkTask
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    ALL_ARMS,
    B3_PROTECTED_OUTPUT_DIRS,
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
    PROVIDER_POLICY,
    STATUS_EXECUTABLE,
    T6_TASK_IDS,
    TASK_COUNT,
    ArmSpec,
    arm_guardrails,
    control_fingerprint,
    expected_provider_calls,
    load_t6_tasks,
    run_b3_arm,
)
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.config import LLMExecutionConfig

E15_BATCH = "E15"
E15_AUTHORIZATION_BATCH = "B5"
E15_SHEET_SECTION = "docs/authorization.md §21"
E15_EXPERIMENT_ID = "e15_ten_gen"


class E15Error(RuntimeError):
    """Fail-closed error for E15 preparation/execution checks."""


# --- Protocol constants (recomputed from current source where possible) -----

E15_TASK_SET = "T6"
E15_TASK_IDS: tuple[str, ...] = tuple(T6_TASK_IDS)
E15_TASK_COUNT = TASK_COUNT  # 6, verified == len(E15_TASK_IDS) below

E15_POPULATION = 4
E15_GENERATIONS = 10
E15_SEED = 42
E15_ELITE = 1
E15_TOURNAMENT_SIZE = DEFAULT_TOURNAMENT_SIZE  # 3
E15_MUTATION_STRATEGY = "independent"
E15_MUTATION_RATE = 0.2
E15_CROSSOVER = False
E15_RECORD_DIVERSITY = True
E15_DIVERSITY_PRESERVATION = False
E15_RECORD_LINEAGE = True
E15_TEMPERATURE_MIN = DEFAULT_TEMPERATURE_MIN  # 0.0
E15_TEMPERATURE_MAX = DEFAULT_TEMPERATURE_MAX  # 1.0
E15_TIMEOUT_SECONDS = DEFAULT_TIMEOUT_SECONDS  # 60
E15_MAX_RETRIES = DEFAULT_MAX_RETRIES  # 2

# Budget, recomputed from current source (runner_support +
# b3_batch.expected_provider_calls), never carried over from any plan:
#   ceiling = population x tasks x generations + probe 1 + headroom 2
#           = 4 x 6 x 10 + 1 + 2 = 243
#   expected (cache ON; probe absorbed by the generation-0 cache key)
#           = 4 x 6 + (10 - 1) x (4 - 1) x 6 = 24 + 162 = 186
# The docs matrix estimate "~187 / ~243 (ESTIMATED)" counts the probe as
# a separate line item (186 + 1 = 187); both figures stay under the 243
# ceiling (see e15_budget_summary()["estimate_reconciliation"]).
E15_MAX_CALLS = 243
E15_EXPECTED_CALLS = 186
E15_MATRIX_ESTIMATE = "~187 / ~243 guardrail (ESTIMATED)"

E15_NO_CLAIM_NOTE = (
    "E15 is a single 10-generation run at seed 42: descriptive only. No "
    "claim of convergence, superiority, efficiency or generalization "
    "exists before or after execution; empirical conclusions require "
    "the post-execution analysis of this run's recorded artifacts."
)

E15_SINGLE_RUN_LIMITATION = (
    "single run, single seed 42, no control arm inside E15, no "
    "significance testing — descriptive only (cross-experiment "
    "comparisons follow the docs/experiment.md validity rules)"
)

# --- Fresh, isolated output --------------------------------------------------

E15_OUTPUT_ROOT = "results/final/e15_ten_gen"
E15_ARM_ID = "ten_gen"
E15_CACHE_NAME = "ten_gen_cache.json"

# Output directories every E15 run must never touch: every protected
# B3/B2 directory, every B3 arm output, and every completed experiment
# directory (E8, E12, E13, E14 incl. its five arm subdirectories).
E15_PROTECTED_OUTPUT_DIRS: tuple[str, ...] = (
    B3_PROTECTED_OUTPUT_DIRS
    + tuple(
        dict.fromkeys(
            arm.output_dir for arm in ALL_ARMS if arm.output_dir
        )
    )
    + (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
        "results/final/e12_efficiency",
        "results/final/e13_robustness",
        "results/final/e14_ablation",
    )
)


E15_ARM = ArmSpec(
    experiment=E15_BATCH,
    arm_id=E15_ARM_ID,
    label="10-generation run (T6, population 4, generations 10, seed 42)",
    population=E15_POPULATION,
    generations=E15_GENERATIONS,
    seed=E15_SEED,
    mutation_strategy=E15_MUTATION_STRATEGY,
    mutation_rate=E15_MUTATION_RATE,
    crossover=E15_CROSSOVER,
    record_diversity=E15_RECORD_DIVERSITY,
    diversity_preservation=E15_DIVERSITY_PRESERVATION,
    record_lineage=E15_RECORD_LINEAGE,
    elite_count=E15_ELITE,
    status=STATUS_EXECUTABLE,
    purpose=(
        "E15: the pre-registered 10-generation study — one single run "
        "of the docs/experiment.md matrix row (T6, pop 4, gens 10, "
        "seed 42) exercising the A14 10-generation readiness path"
    ),
    output_dir=E15_OUTPUT_ROOT,
    cache_name=E15_CACHE_NAME,
)


# --- Fingerprints ------------------------------------------------------------


def e15_fingerprint() -> dict:
    """
    Every scientific field of the E15 run. Output/cache paths are
    excluded on purpose: the isolated path is required by design and
    never part of the scientific configuration.
    """

    return control_fingerprint(E15_ARM)


# --- Tasks, guardrails, budgets ---------------------------------------------


def load_e15_tasks() -> list[BenchmarkTask]:
    """Load the exact T6 task set (shared loader, fail closed)."""

    tasks = load_t6_tasks()
    ids = tuple(task.id for task in tasks)
    if ids != E15_TASK_IDS:
        raise E15Error(f"T6 resolved to {ids}, expected {E15_TASK_IDS}")
    if len(tasks) != E15_TASK_COUNT:
        raise E15Error(f"T6 resolved to {len(tasks)} tasks")
    return tasks


def e15_execution_config() -> LLMExecutionConfig:
    """
    Exact guardrails for the E15 run, recomputed from current source.

    ``build_llm_guardrails(tasks=6, population=4, generations=10)``
    yields ``max_calls = 4 x 6 x 10 + 1 probe + 2 retry headroom = 243``;
    caching stays ON with this run's own isolated cache file.
    """

    guardrails = arm_guardrails(E15_ARM, E15_ARM.cache_path or "unused.json")
    recomputed = build_llm_guardrails(
        E15_TASK_COUNT,
        E15_POPULATION,
        E15_GENERATIONS,
        cache_path=E15_ARM.cache_path or "unused.json",
    )
    if guardrails.max_calls != recomputed.max_calls:
        raise E15Error(
            f"arm guardrail {guardrails.max_calls} != recomputed "
            f"{recomputed.max_calls}"
        )
    if guardrails.max_calls != E15_MAX_CALLS:
        raise E15Error(
            f"recomputed guardrail {guardrails.max_calls} != "
            f"{E15_MAX_CALLS}"
        )
    if guardrails.use_cache is not True:
        raise E15Error("E15 runs with cache ON")
    return guardrails


def e15_executor_guardrails(paths: b2.RunPaths) -> LLMExecutionConfig:
    """
    The guardrails an E15 executor must be built with: the exact
    ``e15_execution_config`` with ``cache_path`` pinned to this run's
    **absolute** isolated cache file.

    ``LLMExecutor`` resolves a relative cache path against the current
    working directory, which would write (or read) a cache outside the
    run's directory — potentially sharing one cache with another
    experiment. Pinning the absolute path here makes the isolated-cache
    invariant independent of where the driver is invoked from.
    """

    guardrails = e15_execution_config()
    return guardrails.model_copy(
        update={"cache_path": str(paths.cache_path)}
    )


def e15_budget_summary() -> dict:
    """Exact budget numbers with their derivations (offline, from source)."""

    problems: list[str] = []
    guardrails = e15_execution_config()
    expected = expected_provider_calls(E15_ARM)

    if guardrails.max_calls != E15_MAX_CALLS:
        problems.append(
            f"ceiling {guardrails.max_calls} != {E15_MAX_CALLS}"
        )
    if expected != E15_EXPECTED_CALLS:
        problems.append(f"expected {expected} != {E15_EXPECTED_CALLS}")
    if E15_POPULATION * E15_TASK_COUNT * E15_GENERATIONS + 1 + 2 != \
            E15_MAX_CALLS:
        problems.append("ceiling arithmetic changed")
    if E15_POPULATION * E15_TASK_COUNT + (E15_GENERATIONS - 1) * (
        E15_POPULATION - E15_ELITE
    ) * E15_TASK_COUNT != E15_EXPECTED_CALLS:
        problems.append("expected-call arithmetic changed")
    if E15_EXPECTED_CALLS + 1 != 187:
        problems.append("matrix-estimate reconciliation changed")
    if E15_MAX_CALLS <= E15_EXPECTED_CALLS:
        problems.append("ceiling must exceed expectation")
    if problems:
        raise E15Error("E15 budget check failed: " + "; ".join(problems))

    return {
        "maximum_calls": guardrails.max_calls,
        "expected_calls": expected,
        "maximum_derivation": (
            "population 4 x tasks 6 x generations 10 = 240 evaluations "
            "+ 1 probe allowance + 2 retry headroom = 243 "
            "(runner_support.build_llm_guardrails(6, 4, 10) recomputed "
            "from source; the same arithmetic asserted by "
            "test_phase_d5_a14.test_guardrail_scales_for_planned_"
            "ten_generation_config)"
        ),
        "expected_derivation": (
            "cache ON: generation 0 costs 4 x 6 = 24 evaluations, "
            "later generations cost 9 x (4 - 1) x 6 = 162 (elites "
            "re-evaluate identically and hit the cache; the probe "
            "shares generation 0's first cache key) -> 186"
        ),
        "matrix_estimate": E15_MATRIX_ESTIMATE,
        "estimate_reconciliation": (
            "docs matrix estimate '~187 / ~243 (ESTIMATED)': the "
            "ceiling 243 matches source exactly; expected 186 vs ~187 "
            "because the matrix line counts the probe as a separate "
            "item (186 + 1 probe = 187) while expected_provider_calls "
            "folds the probe into generation 0's shared cache key "
            "(E0 measured this absorption: 12 calls with 1 cache hit). "
            "Both figures are under the same 243 ceiling; the "
            "authoritative pre-execution budget is 243 maximum / 186 "
            "expected (recomputed from source 2026-09-29)"
        ),
        "cache": (
            "ON — one isolated cache file for this run, never shared "
            "with any other experiment, arm or seed"
        ),
        "retries": E15_MAX_RETRIES,
        "timeout_seconds": E15_TIMEOUT_SECONDS,
    }


# --- Paths, isolation, overwrite protection ---------------------------------


def e15_run_paths(root: Path) -> b2.RunPaths:
    """Fresh isolated paths for the run (dirs are created at execution)."""

    return b2.RunPaths.build(
        (root / E15_ARM.output_dir).resolve(), E15_ARM.cache_name or "unused.json"
    )


def e15_assert_isolation(root: Path) -> None:
    """
    Fail closed unless E15 writes only into its own fresh directory,
    with its isolated cache, outside every protected
    E0/E1/E2/E4/B3/E8/E12/E13/E14 directory. The output root must not
    exist yet.
    """

    if (root / E15_OUTPUT_ROOT).exists():
        raise E15Error(
            f"E15 output root already exists: {root / E15_OUTPUT_ROOT} — "
            "E15 requires a fresh directory (refusing to overwrite)"
        )

    paths = e15_run_paths(root)
    try:
        b2.assert_isolated_paths(
            paths, root=root, protected_dirs=E15_PROTECTED_OUTPUT_DIRS
        )
    except RuntimeError as exc:
        raise E15Error(str(exc)) from exc
    if paths.output_dir.exists():
        raise E15Error(
            f"E15 output dir already exists: {paths.output_dir} "
            "(refusing to overwrite)"
        )
    if paths.cache_path.exists():
        raise E15Error(
            f"E15 cache file already exists: {paths.cache_path} "
            "(refusing to run against an existing cache)"
        )


def e15_assert_no_overwrite(root: Path) -> None:
    """Fail closed unless every E15 write target is still free."""

    problems: list[str] = []
    if (root / E15_OUTPUT_ROOT).exists():
        problems.append(f"output dir exists: {root / E15_OUTPUT_ROOT}")
    paths = e15_run_paths(root)
    for path in (paths.result_path, paths.failure_path, paths.config_path):
        if path.exists():
            problems.append(f"exists: {path}")
    if problems:
        raise E15Error(
            "E15 overwrite check failed: " + "; ".join(problems)
        )


# --- Metrics and analysis plan (recorded before execution) ------------------


def e15_metrics_manifest() -> dict[str, str]:
    """Every required metric and exactly where an E15 run records it."""

    return {
        "fitness by generation": (
            "result.json: fitness_progression[i].best_fitness and "
            "fitness_progression[i].average_fitness (raw, per "
            "generation, order = generation order)"
        ),
        "mean fitness as defined": (
            "result.json: fitness.final_generation_mean (mean of the "
            "final generation) and fitness.mean_over_generations (mean "
            "of the per-generation averages)"
        ),
        "best fitness as defined": (
            "result.json: fitness.best (maximum over all 10 "
            "generations) and fitness.final_generation_best"
        ),
        "per-generation fitness progression": (
            "result.json: fitness_progression (generation, "
            "best_fitness, average_fitness, best_agent_id, diversity)"
        ),
        "per-generation diversity": (
            "result.json: diversity[] (per generation, "
            "unique_genome_ratio with population size) plus "
            "fitness_progression[i].diversity (record_diversity=true)"
        ),
        "lineage information as recorded": (
            "result.json: lineage summary — per-generation "
            "origin_counts, parent_count_histogram, crossover origin "
            "records, immigrant events, plus the best_agent_id chain in "
            "fitness_progression; individual parent-id records and "
            "evolved genomes are NOT persisted by the shared runner "
            "(record_evaluations=false) — recorded honestly, never "
            "reconstructed"
        ),
        "per-task results where available": (
            "NOT RECORDED in E15 artifacts — the shared arm runner "
            "records generation-level fitness only "
            "(record_evaluations=false, same as E5–E11); recorded "
            "honestly as unavailable, never estimated"
        ),
        "provider calls and cache effects": (
            "result.json: llm_execution.budget_used_calls plus "
            "cache_hits and cache_misses (the run's isolated cache "
            "file)"
        ),
        "budget usage": (
            "result.json: llm_execution.budget_used_calls / "
            "budget_max_calls / budget_remaining / budget_exhausted "
            "(ceiling 243; expected 186)"
        ),
        "latency telemetry": (
            "result.json: llm_execution.latency (per-call aggregates "
            "recorded by LLMExecutor; latency count = real provider "
            "calls)"
        ),
        "token usage or honest unavailable state": (
            "result.json: llm_execution.tokens when the local provider "
            "reports usage; otherwise unavailable — never estimated or "
            "fabricated; cache-ON totals carry the E12 stale-duplicate-"
            "sample caveat and are never divided into per-call rates"
        ),
        "failures and retries": (
            "result.json: llm_execution.failed_calls, failure_events, "
            "failure_counts, retries; an incomplete run instead writes "
            "failure.json (INCOMPLETE_NOT_COMPLETED, "
            "result_written=false) and never result.json"
        ),
        "limitations": (
            "result.json: notes (single run, single seed 42, "
            "descriptive only) — plus E15_NO_CLAIM_NOTE and the "
            "E15 report limitations"
        ),
    }


def e15_analysis_plan() -> list[str]:
    """
    The E15 analysis plan, recorded BEFORE any E15 execution. The
    post-execution report must follow exactly these items.
    """

    return [
        "Fitness by generation: result.json fitness_progression "
        "(best_fitness and average_fitness for each of the 10 "
        "generations).",
        "Population mean and best progression: fitness.best, "
        "fitness.final_generation_best, fitness.final_generation_mean, "
        "fitness.mean_over_generations.",
        "Diversity by generation: diversity[] and "
        "fitness_progression[i].diversity over the 10 generations "
        "(recording ON, preservation OFF).",
        "Lineage information as recorded: the lineage summary "
        "(per-generation origin counts, parent-count histogram, "
        "crossover/immigrant counts) and the best_agent_id chain — "
        "individual parent records and genomes are honestly NOT "
        "persisted.",
        "Provider calls and cache effects: llm_execution budget usage "
        "against 243 maximum / 186 expected, cache hits and misses on "
        "the run's isolated cache.",
        "Latency and token telemetry when genuinely available: "
        "llm_execution.latency and llm_execution.tokens (tokens only "
        "when reported; cache-ON totals carry the E12 stale-duplicate "
        "caveat — never converted into per-call rates there).",
        "Failures and retries: llm_execution failure telemetry; an "
        "incomplete run recorded only as failure.json with its partial "
        "progression.",
        E15_NO_CLAIM_NOTE,
    ]


# --- The sheet (prepared, never granted) ------------------------------------

E15_CONFIRMATION = (
    "I authorize this exact E15 10-generation experiment (batch B5, "
    "single run): Provider: local Ollama only; Endpoint: "
    "http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 "
    "exactly (one task per category from benchmarks/research_tasks.yaml: "
    "instr_001, reas_001, struct_001, ver_001, plan_001, code_001). "
    "Configuration (the pre-registered docs/experiment.md matrix row, "
    "executed as written and not tuned from any prior result): "
    "population 4, generations 10, seed 42, mutation strategy "
    "independent at rate 0.2, crossover OFF, elitism 1, tournament size "
    "3, diversity recording ON with diversity preservation OFF, lineage "
    "recording ON, temperature range 0.0 to 1.0, retries 2, timeout 60 "
    "seconds, cache ON with one isolated cache file "
    "results/final/e15_ten_gen/ten_gen_cache.json (never shared with "
    "any other experiment, arm or seed). Single run, no arms, no "
    "control re-run, no baseline re-billing. Budgets recomputed from "
    "source: maximum 243 provider calls (4 x 6 x 10 = 240 evaluations "
    "+ 1 probe + 2 retry headroom), expected 186 evaluation calls "
    "(generation 0 = 4 x 6 = 24, later generations = 9 x 3 x 6 = 162; "
    "the probe shares generation 0's first cache key); the docs matrix "
    "estimate '~187 / ~243' is reconciled as: ceiling 243 exact, "
    "expected 186 vs ~187 because the matrix line counts the probe as a "
    "separate item - both under the same ceiling. Output: one fresh "
    "directory results/final/e15_ten_gen/ (config.json before any "
    "call, then result.json; failure.json only for an incomplete run; "
    "an incomplete run is never resumed under this sheet - a fresh "
    "sheet is required). Telemetry recorded by the shared runner: "
    "per-generation fitness progression (best, average, best_agent_id), "
    "per-generation diversity, lineage summary (origin counts per "
    "generation, parent-count histogram, immigrant events), fitness "
    "best/final generation best/final generation mean/mean over "
    "generations, provider calls and cache hits/misses, failures and "
    "retries, latency aggregates, and token aggregates when genuinely "
    "reported by the local provider; per-task evaluations and evolved "
    "genomes are honestly NOT recorded (record_evaluations false), and "
    "cache-ON token totals carry the stale-duplicate-sample caveat "
    "documented in E12 - never estimated. Analysis plan, recorded "
    "before execution: fitness by generation, population mean and best "
    "progression, diversity by generation, lineage information as "
    "recorded, provider calls and cache effects, latency and token "
    "telemetry when genuinely available, failures and retries, and the "
    "explicit limitation of a single 10-generation run - descriptive "
    "only, single seed 42, no significance claims, and no claim of "
    "convergence, superiority, efficiency or generalization before or "
    "after the run. Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; "
    "no model pulls. E0, E1, E2, E4, E5 through E14 and every "
    "historical artifact and cache are never modified, overwritten or "
    "reused; all protected artifacts stay byte-identical. No E15 "
    "execution has occurred: this string has never been typed and gate "
    "E15_AUTHORIZATION_GRANTED stays False until it is confirmed "
    "verbatim in the session that executes."
)


def e15_sheet() -> dict:
    """
    The complete prepared E15 authorization sheet, never abbreviated.
    """

    budget = e15_budget_summary()
    guardrails = e15_execution_config()
    paths_cache_rel = (
        f"{E15_OUTPUT_ROOT}/{E15_CACHE_NAME}"
    )

    return {
        "batch": E15_BATCH,
        "authorization_batch": E15_AUTHORIZATION_BATCH,
        "sheet_section": E15_SHEET_SECTION,
        "status": "PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "experiment_purpose": (
            "E15: the pre-registered 10-generation study — one single "
            "T6 run (population 4, generations 10, seed 42) exercising "
            "the A14 10-generation readiness path; descriptive only"
        ),
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "benchmark_path": BENCHMARK_PATH,
        "task_set": E15_TASK_SET,
        "tasks": list(E15_TASK_IDS),
        "task_count": E15_TASK_COUNT,
        "population": E15_POPULATION,
        "generations": E15_GENERATIONS,
        "seed": E15_SEED,
        "temperature_min": E15_TEMPERATURE_MIN,
        "temperature_max": E15_TEMPERATURE_MAX,
        "tournament_size": E15_TOURNAMENT_SIZE,
        "mutation_strategy": E15_MUTATION_STRATEGY,
        "mutation_rate": E15_MUTATION_RATE,
        "crossover": E15_CROSSOVER,
        "diversity_recording": E15_RECORD_DIVERSITY,
        "diversity_preservation": E15_DIVERSITY_PRESERVATION,
        "lineage_recording": E15_RECORD_LINEAGE,
        "elite_count": E15_ELITE,
        "timeout_seconds": E15_TIMEOUT_SECONDS,
        "max_retries": E15_MAX_RETRIES,
        "cache": True,
        "cache_policy": (
            "ON — one isolated cache file for this run, never shared "
            "with any other experiment, arm or seed"
        ),
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
        "run_count": 1,
        "single_run": True,
        "output": f"{E15_OUTPUT_ROOT}/",
        "cache_path": paths_cache_rel,
        "maximum_calls": guardrails.max_calls,
        "expected_calls": budget["expected_calls"],
        "llm_guardrails": guardrails.model_dump(),
        "fingerprint": e15_fingerprint(),
        "design_record": {
            "matrix_literal": (
                "docs/experiment.md E15 row executed as written: T6, "
                "population 4, generations 10, seed 42, one single run"
            ),
            "estimate_reconciliation": budget["estimate_reconciliation"],
            "no_tuning_from_prior_results": (
                "every parameter comes from the pre-registered matrix "
                "row and the shared B3 defaults; no parameter was "
                "chosen or adjusted using the outcome of E13, E14 or "
                "any other completed experiment"
            ),
            "single_run_limitation": E15_SINGLE_RUN_LIMITATION,
            "telemetry_recorded_as_supported": (
                "per-generation fitness progression, diversity, "
                "lineage summary (origin counts; individual parent "
                "records and genomes NOT persisted), fitness block, "
                "provider/cache/failure/latency telemetry, tokens only "
                "when genuinely reported (E12 stale-duplicate caveat "
                "for cache-ON totals); per-task evaluations NOT "
                "recorded (record_evaluations=false)"
            ),
            "recorded_on": "2026-09-29 (before any E15 execution)",
        },
        "budget": budget,
        "metrics": e15_metrics_manifest(),
        "analysis_plan": e15_analysis_plan(),
        "no_claim_rule": E15_NO_CLAIM_NOTE,
        "confirmation": {
            "string": E15_CONFIRMATION,
            "typed_in_session": False,
            "granted": False,
        },
    }


# --- Execution (crash-safe; called only by the authorized driver) ------------


def run_e15(
    *,
    paths: b2.RunPaths,
    executor,
    tasks: list[BenchmarkTask],
    authorization: dict,
    root: Path,
) -> dict:
    """
    Execute the E15 run via the shared crash-safe runner and persist a
    validated ``result.json``.

    The E15 sheet is rebuilt and validated here (identity, guardrails,
    budget) so a swapped sheet can never execute under another
    configuration's authorization. Any failure is recorded by
    ``b3_batch.run_b3_arm`` as ``failure.json`` without ``result.json``.
    """

    sheet = e15_sheet()
    guardrails = e15_execution_config()

    expected_paths = e15_run_paths(root)
    if paths.output_dir != expected_paths.output_dir:
        raise E15Error(
            f"output dir {paths.output_dir} != expected "
            f"{expected_paths.output_dir} — E15 never writes outside "
            "its own directory"
        )
    if paths.cache_path != expected_paths.cache_path:
        raise E15Error(
            f"cache path {paths.cache_path} != expected "
            f"{expected_paths.cache_path}"
        )
    if sheet["maximum_calls"] != guardrails.max_calls:
        raise E15Error("sheet maximum_calls mismatch")
    if sheet["expected_calls"] != E15_EXPECTED_CALLS:
        raise E15Error("sheet expected_calls mismatch")

    # The executor's cache must resolve to this run's isolated file and
    # nowhere else (fail closed before any call; ``LLMCache`` resolves
    # relative paths against the current working directory).
    execution = getattr(executor, "execution", None)
    if execution is None:
        raise E15Error("executor carries no execution guardrails")
    if execution.use_cache is not True:
        raise E15Error("executor must run with cache ON")
    if execution.max_calls != E15_MAX_CALLS:
        raise E15Error(
            f"executor ceiling {execution.max_calls} != {E15_MAX_CALLS}"
        )
    resolved_cache = Path(str(execution.cache_path or "")).resolve()
    if resolved_cache != paths.cache_path.resolve():
        raise E15Error(
            f"executor cache_path {execution.cache_path!r} resolves to "
            f"{resolved_cache}, not this run's isolated cache "
            f"{paths.cache_path.resolve()} — E15 never writes or shares "
            "a cache outside its own directory"
        )

    return run_b3_arm(
        paths=paths,
        arm=E15_ARM,
        executor=executor,
        tasks=tasks,
        sheet=sheet,
        authorization=authorization,
        root=root,
        benchmark_path=BENCHMARK_PATH,
        batch=E15_AUTHORIZATION_BATCH,
    )
