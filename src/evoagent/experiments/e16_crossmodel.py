"""E16 cross-model preparation: two fresh arms, two local models (batch B6).

E16 answers the cross-model question by running the *same* experiment
twice, once per local model, and comparing the two arms:

    qwen1_5b     qwen2.5:1.5b    (the project's primary model, E0–E15)
    llama3_2     llama3.2:latest (the design's documented alternative)

Both arms are **fresh**: identical configuration (T6, population 4,
generations 4, seed 42, independent mutation at rate 0.2, crossover OFF,
elitism 1) differing **only** in the model plus each arm's own isolated
output directory and cache path. No existing artifact is reused as a
control, because no prior arm ever ran the second model.

Status: **PARTIALLY EXECUTED (§24, 2026-10-06)**. Importing this
module still executes nothing: no provider calls, no model pulls, no
writes under ``results/``. The exact §24 authorization string in
``docs/authorization.md`` was confirmed in-session on 2026-10-06 and
``scripts/run_e16.py`` ran batch B6 — ``qwen1_5b`` COMPLETED (48/99
calls), ``llama3_2`` INCOMPLETE (54/99 calls, 3 non-retryable
``TimeoutError``, no ``result.json``, exit 4). The gate is closed
again and ships ``False``; §24 never resumes an incomplete batch, so
the prepared-but-untyped §25 recovery
(``scripts/run_e16_llama3_recovery.py``) is the only remaining path.

Design record (all decisions recorded 2026-10-06, BEFORE any E16 run):

* **Matrix literal.** The E16 plan row (``docs/experiment.md``) is
  executed as written: T6, population 4, generations 4, seed 42, two
  arms (the row's "~2 arms"). Budgets are recomputed from current
  source as **2 arms: 198 maximum / 156 expected** (99 / 78 per arm —
  the same per-arm arithmetic as the E14/E15 pop-4 rows).
* **Second model = the design's alternative, actually installed.** The
  row specifies ``qwen2.5:3b`` preferred, ``llama3.2:3b`` alternative.
  ``qwen2.5:3b`` is not installed and is not pulled. ``llama3.2`` was
  pulled with explicit user approval on 2026-10-06 (2,019,393,189
  bytes ≈ 2.02 GB, the documented alternative) and is addressed by its
  installed tag ``llama3.2:latest`` — never by a bare or unpulled name,
  so no request can trigger a model pull. No arbitrary model is
  substituted.
* **Fresh pair (both arms run).** The primary-model arm is run fresh
  instead of reusing any completed qwen2.5:1.5b artifact: the two arms
  must be generated from the same seed, configuration, cache policy and
  runner in the same batch, so the only difference between them is the
  model. This was the recorded design choice (2026-10-06).
* **Only-field divergence.** Both arms start from the same fields
  (population, generations, seed, mutation strategy/rate, crossover,
  elitism, tournament, diversity/lineage recording, endpoint,
  benchmark, guardrails). The arms differ **only** in ``model`` plus
  their own isolated output directory and cache path — proven offline by
  ``e16_assert_only_model_divergence()``.
* **Caches cannot bleed across models.** The provider cache key includes
  the model (``evoagent.llm.cache.cache_key``) and each arm owns an
  isolated cache file, so one arm can never serve the other's
  responses.
* **No pre-execution claims.** No model may be called better, worse or
  more general during preparation; empirical conclusions exist only
  after execution (``E16_NO_CLAIM_NOTE``).

Task set is T6 exactly (one task per category; validity rule: never mix
T6 and T18 within a comparison). Cache is ON, one isolated file per arm,
never shared across arms or models. The shared crash-safe runner
(``b3_batch.run_b3_arm``) executes each arm with its own ``model``:
config.json before any call, honest failure.json (never result.json)
for an incomplete arm, result.json only for a validated COMPLETED arm.

E0, E1, E2, E4, E8, E12, E13, E14, E15 and every historical
artifact/cache are never modified, overwritten or reused.
"""

from __future__ import annotations

from dataclasses import dataclass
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

E16_BATCH = "E16"
E16_AUTHORIZATION_BATCH = "B6"
E16_SHEET_SECTION = "docs/authorization.md §24"
E16_EXPERIMENT_ID = "e16_crossmodel"


class E16Error(RuntimeError):
    """Fail-closed error for E16 preparation/execution checks."""


# --- Protocol constants (recomputed from current source where possible) -----

E16_TASK_SET = "T6"
E16_TASK_IDS: tuple[str, ...] = tuple(T6_TASK_IDS)
E16_TASK_COUNT = TASK_COUNT  # 6, verified == len(E16_TASK_IDS) below

E16_POPULATION = 4
E16_GENERATIONS = 4
E16_SEED = 42
E16_ELITE = 1
E16_TOURNAMENT_SIZE = DEFAULT_TOURNAMENT_SIZE  # 3
E16_MUTATION_STRATEGY = "independent"
E16_MUTATION_RATE = 0.2
E16_CROSSOVER = False
E16_RECORD_DIVERSITY = True
E16_DIVERSITY_PRESERVATION = False
E16_RECORD_LINEAGE = True
E16_TEMPERATURE_MIN = DEFAULT_TEMPERATURE_MIN  # 0.0
E16_TEMPERATURE_MAX = DEFAULT_TEMPERATURE_MAX  # 1.0
E16_TIMEOUT_SECONDS = DEFAULT_TIMEOUT_SECONDS  # 60
E16_MAX_RETRIES = DEFAULT_MAX_RETRIES  # 2

# Budget, recomputed from current source (runner_support +
# b3_batch.expected_provider_calls), never carried over from any plan:
#   ceiling/arm = population x tasks x generations + probe 1 + headroom 2
#               = 4 x 6 x 4 + 1 + 2 = 99
#   expected/arm (cache ON; probe absorbed by the generation-0 cache key)
#               = 4 x 6 + (4 - 1) x (4 - 1) x 6 = 24 + 54 = 78
#   batch (2 fresh arms) = 198 / 156.
E16_ARM_COUNT = 2
E16_MAX_CALLS_PER_ARM = 99
E16_EXPECTED_CALLS_PER_ARM = 78
E16_MAX_CALLS_TOTAL = 198
E16_EXPECTED_CALLS_TOTAL = 156

# --- Models ------------------------------------------------------------------

# The project's primary model: every completed experiment (E0–E15).
E16_PRIMARY_MODEL = MODEL  # "qwen2.5:1.5b"

# The design's documented alternative model, installed with explicit user
# approval on 2026-10-06 (llama3.2:latest, 2,019,393,189 bytes ≈ 2.02 GB).
# It is addressed by the exact locally installed tag: a bare or unpulled
# name (e.g. "llama3.2:3b") could make the local server try to pull.
E16_SECONDARY_MODEL = "llama3.2:latest"

# Design-allowed second models (docs/experiment.md E16 row): the preferred
# qwen2.5:3b (never installed) or the llama3.2:3b alternative (installed
# as llama3.2:latest). Anything else is an arbitrary substitution.
E16_ALLOWED_SECONDARY_MODELS: tuple[str, ...] = (
    "qwen2.5:3b",
    "llama3.2:3b",
    "llama3.2:latest",
)

E16_MODELS: tuple[str, ...] = (E16_PRIMARY_MODEL, E16_SECONDARY_MODEL)

E16_MODEL_AVAILABILITY = (
    "verified on the local Ollama instance on 2026-10-06 via "
    "GET /api/tags: qwen2.5:1.5b (986,061,892 bytes) and "
    "llama3.2:latest (2,019,393,189 bytes, the documented llama3.2:3b "
    "alternative); qwen2.5:3b is NOT installed and is never pulled"
)

E16_NO_CLAIM_NOTE = (
    "No model may be described as better, worse, more general or more "
    "robust during preparation: E16 comparisons are descriptive (single "
    "seed 42) and empirical conclusions about either model exist only "
    "after execution."
)

# --- Fresh, isolated output --------------------------------------------------

E16_OUTPUT_ROOT = "results/final/e16_crossmodel"

E16_ARM_IDS: tuple[str, ...] = ("qwen1_5b", "llama3_2")

# The only field each arm changes relative to its pair.
E16_MODEL_BY_ARM: dict[str, str] = {
    "qwen1_5b": E16_PRIMARY_MODEL,
    "llama3_2": E16_SECONDARY_MODEL,
}


@dataclass(frozen=True)
class E16Arm:
    """One E16 arm: a B3-spec executable arm plus the model it runs."""

    spec: ArmSpec
    model: str
    role: str  # "primary" | "second"

    @property
    def arm_id(self) -> str:
        return self.spec.arm_id

    @property
    def output_dir(self) -> str:
        return self.spec.output_dir

    @property
    def cache_name(self) -> str | None:
        return self.spec.cache_name

    @property
    def cache_path(self) -> str | None:
        return self.spec.cache_path


def _build_arm(
    arm_id: str, label: str, purpose: str, role: str
) -> E16Arm:
    model = E16_MODEL_BY_ARM[arm_id]
    return E16Arm(
        spec=ArmSpec(
            experiment=E16_BATCH,
            arm_id=arm_id,
            label=label,
            population=E16_POPULATION,
            generations=E16_GENERATIONS,
            seed=E16_SEED,
            mutation_strategy=E16_MUTATION_STRATEGY,
            mutation_rate=E16_MUTATION_RATE,
            crossover=E16_CROSSOVER,
            record_diversity=E16_RECORD_DIVERSITY,
            diversity_preservation=E16_DIVERSITY_PRESERVATION,
            record_lineage=E16_RECORD_LINEAGE,
            elite_count=E16_ELITE,
            status=STATUS_EXECUTABLE,
            purpose=purpose,
            output_dir=f"{E16_OUTPUT_ROOT}/{arm_id}",
            cache_name=f"{arm_id}_cache.json",
        ),
        model=model,
        role=role,
    )


# Execution order: the primary-model arm first, then the second model.
E16_ARMS: tuple[E16Arm, ...] = (
    _build_arm(
        "qwen1_5b",
        "primary model qwen2.5:1.5b (T6, population 4, generations 4, "
        "seed 42)",
        "E16 primary-model arm: the project's own model run fresh in "
        "the E16 batch so the two arms share one seed, one configuration "
        "and one runner",
        "primary",
    ),
    _build_arm(
        "llama3_2",
        "second model llama3.2:latest (T6, population 4, generations 4, "
        "seed 42)",
        "E16 second-model arm: the design's documented alternative "
        "local model, run with the identical configuration so the two "
        "arms differ only in the model",
        "second",
    ),
)


def e16_arm(arm_id: str) -> E16Arm:
    """Look up one E16 arm; fail closed on unknown ids."""

    for arm in E16_ARMS:
        if arm.arm_id == arm_id:
            return arm
    raise E16Error(
        f"unknown E16 arm {arm_id!r}; known: {', '.join(E16_ARM_IDS)}"
    )


# --- Output directories every E16 run must never touch -----------------------

E16_PROTECTED_OUTPUT_DIRS: tuple[str, ...] = (
    B3_PROTECTED_OUTPUT_DIRS
    + tuple(
        dict.fromkeys(
            arm.output_dir for arm in ALL_ARMS if arm.output_dir
        )
    )
    + (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
        "results/final/e8_preservation_followup2",
        "results/final/e12_efficiency",
        "results/final/e13_robustness",
        "results/final/e14_ablation",
        "results/final/e15_ten_gen",
    )
)


# --- Fingerprints (only-model divergence, offline) ---------------------------


def e16_fingerprint(arm: E16Arm) -> dict:
    """
    Every scientific field of one arm, including the model it runs.
    Output/cache paths are excluded on purpose: per-arm isolated paths
    are required by design and never part of the scientific
    configuration.
    """

    return control_fingerprint(arm.spec, model=arm.model)


def e16_fingerprints() -> dict[str, dict]:
    return {arm.arm_id: e16_fingerprint(arm) for arm in E16_ARMS}


def e16_assert_only_model_divergence() -> dict[str, dict]:
    """
    Fail closed unless the two fingerprints differ **only** in
    ``model``, exactly as the cross-model design requires, and unless
    the per-arm output/cache paths are pairwise disjoint.

    Returns the fingerprint table on success.
    """

    problems: list[str] = []
    fingerprints = e16_fingerprints()
    primary = fingerprints.get("qwen1_5b")
    if primary is None:
        raise E16Error("primary fingerprint missing")

    for arm_id, fingerprint in fingerprints.items():
        for key, value in primary.items():
            if key == "model":
                continue
            if fingerprint.get(key) != value:
                problems.append(
                    f"{arm_id}.{key} = {fingerprint.get(key)!r} != "
                    f"primary {value!r}"
                )
        if fingerprint.get("model") != E16_MODEL_BY_ARM[arm_id]:
            problems.append(
                f"{arm_id}.model = {fingerprint.get('model')!r} != "
                f"{E16_MODEL_BY_ARM[arm_id]!r}"
            )
        for path_key in ("output_dir", "cache_path", "cache_name"):
            if path_key in fingerprint:
                problems.append(
                    f"{arm_id} fingerprint exposes {path_key}; paths "
                    "must be excluded from the scientific fingerprint"
                )

    if primary.get("model") != E16_PRIMARY_MODEL:
        problems.append(f"primary model {primary.get('model')!r}")
    if fingerprints.get("llama3_2", {}).get("model") != (
        E16_SECONDARY_MODEL
    ):
        problems.append("second-model arm does not run the second model")
    if E16_PRIMARY_MODEL == E16_SECONDARY_MODEL:
        problems.append("both arms would run the same model")
    if E16_SECONDARY_MODEL not in E16_ALLOWED_SECONDARY_MODELS:
        problems.append(
            f"second model {E16_SECONDARY_MODEL!r} is not one of the "
            "design-allowed alternatives"
        )
    if len(set(E16_MODELS)) != E16_ARM_COUNT:
        problems.append(f"models not pairwise distinct: {E16_MODELS}")

    output_dirs = [arm.output_dir for arm in E16_ARMS]
    cache_paths = [arm.cache_path for arm in E16_ARMS]
    if len(set(output_dirs)) != E16_ARM_COUNT:
        problems.append(f"output dirs not unique: {output_dirs}")
    if len(set(cache_paths)) != E16_ARM_COUNT:
        problems.append(f"cache paths not unique: {cache_paths}")
    for arm in E16_ARMS:
        if not arm.output_dir.startswith(f"{E16_OUTPUT_ROOT}/"):
            problems.append(f"{arm.arm_id} output outside {E16_OUTPUT_ROOT}")
        if arm.cache_path != f"{arm.output_dir}/{arm.cache_name}":
            problems.append(f"{arm.arm_id} cache not inside its output dir")

    if problems:
        raise E16Error(
            "E16 only-model divergence check failed: " + "; ".join(problems)
        )
    return fingerprints


# --- Tasks, guardrails, budgets ---------------------------------------------


def load_e16_tasks() -> list[BenchmarkTask]:
    """Load the exact T6 task set (shared loader, fail closed)."""

    tasks = load_t6_tasks()
    ids = tuple(task.id for task in tasks)
    if ids != E16_TASK_IDS:
        raise E16Error(f"T6 resolved to {ids}, expected {E16_TASK_IDS}")
    if len(tasks) != E16_TASK_COUNT:
        raise E16Error(f"T6 resolved to {len(tasks)} tasks")
    return tasks


def e16_execution_config(arm: E16Arm) -> LLMExecutionConfig:
    """
    Exact per-arm guardrails, recomputed from current source.

    ``build_llm_guardrails(tasks=6, population=4, generations=4)``
    yields ``max_calls = 4 x 6 x 4 + 1 probe + 2 retry headroom = 99``;
    caching stays ON with the arm's own isolated cache file.
    """

    guardrails = arm_guardrails(arm.spec, arm.cache_path or "unused.json")
    recomputed = build_llm_guardrails(
        E16_TASK_COUNT,
        E16_POPULATION,
        E16_GENERATIONS,
        cache_path=arm.cache_path or "unused.json",
    )
    if guardrails.max_calls != recomputed.max_calls:
        raise E16Error(
            f"arm guardrail {guardrails.max_calls} != recomputed "
            f"{recomputed.max_calls}"
        )
    if guardrails.max_calls != E16_MAX_CALLS_PER_ARM:
        raise E16Error(
            f"recomputed guardrail {guardrails.max_calls} != "
            f"{E16_MAX_CALLS_PER_ARM}"
        )
    if guardrails.use_cache is not True:
        raise E16Error("E16 runs with cache ON")
    return guardrails


def e16_executor_guardrails(
    arm: E16Arm, paths: b2.RunPaths
) -> LLMExecutionConfig:
    """
    The guardrails an E16 executor must be built with: the arm's exact
    ``e16_execution_config`` with ``cache_path`` pinned to the arm's
    **absolute** isolated cache file.

    ``LLMExecutor`` resolves a relative cache path against the current
    working directory, which would write (or read) a cache outside the
    arm's directory — potentially sharing one cache across arms (and,
    worse here, across two models). Pinning the absolute path here makes
    the isolated-cache invariant independent of where the driver is
    invoked from.
    """

    guardrails = e16_execution_config(arm)
    return guardrails.model_copy(
        update={"cache_path": str(paths.cache_path)}
    )


def e16_budget_summary() -> dict:
    """Exact budget numbers with their derivations (offline, from source)."""

    problems: list[str] = []
    per_arm: dict[str, dict] = {}

    for arm in E16_ARMS:
        guardrails = e16_execution_config(arm)
        expected = expected_provider_calls(arm.spec)
        if expected != E16_EXPECTED_CALLS_PER_ARM:
            problems.append(
                f"{arm.arm_id} expected {expected} != "
                f"{E16_EXPECTED_CALLS_PER_ARM}"
            )
        per_arm[arm.arm_id] = {
            "maximum_calls": guardrails.max_calls,
            "expected_calls": expected,
            "model": arm.model,
        }

    if len(per_arm) != E16_ARM_COUNT:
        problems.append(f"arm count {len(per_arm)} != {E16_ARM_COUNT}")
    total_max = sum(entry["maximum_calls"] for entry in per_arm.values())
    total_expected = sum(entry["expected_calls"] for entry in per_arm.values())
    if total_max != E16_MAX_CALLS_TOTAL:
        problems.append(f"batch maximum {total_max} != {E16_MAX_CALLS_TOTAL}")
    if total_expected != E16_EXPECTED_CALLS_TOTAL:
        problems.append(
            f"batch expected {total_expected} != {E16_EXPECTED_CALLS_TOTAL}"
        )
    if E16_POPULATION * E16_TASK_COUNT * E16_GENERATIONS + 1 + 2 != \
            E16_MAX_CALLS_PER_ARM:
        problems.append("ceiling arithmetic changed")
    if E16_POPULATION * E16_TASK_COUNT + (E16_GENERATIONS - 1) * (
        E16_POPULATION - E16_ELITE
    ) * E16_TASK_COUNT != E16_EXPECTED_CALLS_PER_ARM:
        problems.append("expected-call arithmetic changed")
    if problems:
        raise E16Error(
            "E16 budget check failed: " + "; ".join(problems)
        )

    return {
        "per_arm": per_arm,
        "arm_count": E16_ARM_COUNT,
        "maximum_calls_per_arm": E16_MAX_CALLS_PER_ARM,
        "expected_calls_per_arm": E16_EXPECTED_CALLS_PER_ARM,
        "batch_maximum_calls": E16_MAX_CALLS_TOTAL,
        "batch_expected_calls": E16_EXPECTED_CALLS_TOTAL,
        "maximum_derivation": (
            "per arm: population 4 x tasks 6 x generations 4 = 96 "
            "evaluations + 1 probe allowance + 2 retry headroom = 99 "
            "(runner_support.build_llm_guardrails recomputed from "
            "source); batch: 2 arms x 99 = 198"
        ),
        "expected_derivation": (
            "per arm, cache ON: generation 0 costs 4 x 6 = 24 "
            "evaluations, later generations cost (4 - 1) x (4 - 1) x 6 "
            "= 54 (elites re-evaluate identically and hit the cache; "
            "the probe shares generation 0's first cache key) -> 78; "
            "batch: 2 x 78 = 156"
        ),
        "cache": "ON — one isolated cache file per arm and per model, "
                 "never shared across arms",
        "retries": E16_MAX_RETRIES,
        "timeout_seconds": E16_TIMEOUT_SECONDS,
    }


# --- Paths, isolation, overwrite protection ---------------------------------


def e16_run_paths(root: Path, arm: E16Arm) -> b2.RunPaths:
    """Fresh isolated paths for one arm (dirs are created at execution)."""

    return b2.RunPaths.build(
        (root / arm.output_dir).resolve(), arm.cache_name or "unused.json"
    )


def e16_assert_isolation(root: Path) -> None:
    """
    Fail closed unless E16 writes only into its own fresh batch
    directory, with per-arm isolated caches, outside every protected
    E0/E1/E2/E4/B3/E8/E12/E13/E14/E15 directory. The batch directory must
    not exist yet.
    """

    if (root / E16_OUTPUT_ROOT).exists():
        raise E16Error(
            f"E16 output root already exists: {root / E16_OUTPUT_ROOT} — "
            "E16 requires a fresh directory (refusing to overwrite)"
        )

    for arm in E16_ARMS:
        paths = e16_run_paths(root, arm)
        try:
            b2.assert_isolated_paths(
                paths, root=root, protected_dirs=E16_PROTECTED_OUTPUT_DIRS
            )
        except RuntimeError as exc:
            raise E16Error(f"{arm.arm_id}: {exc}") from exc
        if paths.output_dir.exists():
            raise E16Error(
                f"{arm.arm_id} output dir already exists: "
                f"{paths.output_dir} (refusing to overwrite)"
            )
        if paths.cache_path.exists():
            raise E16Error(
                f"{arm.arm_id} cache file already exists: "
                f"{paths.cache_path} (refusing to run against an existing "
                "cache)"
            )


def e16_assert_no_overwrite(root: Path) -> None:
    """Fail closed unless every E16 write target is still free."""

    problems: list[str] = []
    if (root / E16_OUTPUT_ROOT).exists():
        problems.append(f"batch dir exists: {root / E16_OUTPUT_ROOT}")
    for arm in E16_ARMS:
        paths = e16_run_paths(root, arm)
        if paths.output_dir.exists():
            problems.append(f"output dir exists: {paths.output_dir}")
        for path in (paths.result_path, paths.failure_path, paths.config_path):
            if path.exists():
                problems.append(f"exists: {path}")
    if problems:
        raise E16Error(
            "E16 overwrite check failed: " + "; ".join(problems)
        )


# --- Metrics and analysis plan (recorded before execution) ------------------


def e16_metrics_manifest() -> dict[str, str]:
    """Every required metric and exactly where an E16 run records it."""

    return {
        "per-arm raw fitness": (
            "each arm's result.json: fitness_progression[i].best_fitness "
            "and fitness_progression[i].average_fitness (raw, per "
            "generation, repetition order = generation order)"
        ),
        "mean fitness as defined": (
            "each arm's result.json: fitness.final_generation_mean (mean "
            "of the final generation) and fitness.mean_over_generations "
            "(mean of the per-generation averages)"
        ),
        "best fitness as defined": (
            "each arm's result.json: fitness.best (maximum over all "
            "generations) and fitness.final_generation_best"
        ),
        "per-generation fitness progression": (
            "each arm's result.json: fitness_progression "
            "(generation, best_fitness, average_fitness, diversity)"
        ),
        "model actually used per arm": (
            "each arm's result.json: configuration.model and sheet.model "
            "(qwen2.5:1.5b for qwen1_5b, llama3.2:latest for llama3_2); "
            "config.json records it before the first call"
        ),
        "per-task results where available": (
            "NOT RECORDED in E16 artifacts — the shared arm runner "
            "records generation-level fitness only "
            "(record_evaluations=false, same as E5–E15); recorded "
            "honestly as unavailable, never estimated"
        ),
        "comparison across models": (
            "computed post-execution by comparing the two arms' "
            "result.json metrics (identical seed, configuration, "
            "evaluator, task set, guardrails; only the model differs) — "
            "descriptive only, single seed 42, no significance claim"
        ),
        "failures and retries": (
            "each arm's result.json: llm_execution.failed_calls, "
            "failure_events, failure_counts, retries; an incomplete arm "
            "instead writes failure.json (INCOMPLETE_NOT_COMPLETED, "
            "result_written=false) and never result.json"
        ),
        "latency telemetry": (
            "each arm's result.json: llm_execution.latency (per-call "
            "aggregates recorded by LLMExecutor)"
        ),
        "token usage or honest unavailable state": (
            "each arm's result.json: llm_execution.tokens when the local "
            "provider reports usage; otherwise unavailable — never "
            "estimated or fabricated"
        ),
        "cache hits/misses": (
            "each arm's result.json: llm_execution.cache_hits and "
            "llm_execution.cache_misses (per-arm isolated cache file; "
            "cache keys include the model, so arms never share entries)"
        ),
        "budget usage": (
            "each arm's result.json: llm_execution.budget_used_calls / "
            "budget_max_calls / budget_remaining / budget_exhausted "
            "(ceiling 99 per arm; batch 198)"
        ),
        "limitations": (
            "each arm's result.json: notes (single seed 42, descriptive "
            "only, no significance, two local models only) — plus the "
            "E16 report limitations"
        ),
    }


def e16_analysis_plan() -> list[str]:
    """
    The E16 analysis plan, recorded BEFORE any E16 execution. The
    post-execution report must follow exactly these comparisons.
    """

    return [
        "Per-arm raw fitness: each arm's result.json fitness_progression "
        "(best_fitness and average_fitness per generation).",
        "Mean and best fitness as defined by the shared runner: "
        "fitness.best, fitness.final_generation_best, "
        "fitness.final_generation_mean, fitness.mean_over_generations.",
        "Per-generation fitness progression (fitness_progression, "
        "including diversity per generation).",
        "Per-task results where available: honestly NOT recorded in "
        "E16 artifacts (record_evaluations=false, the same "
        "generation-level recording as E5–E15) — recorded as "
        "unavailable, never estimated.",
        "Cross-model comparison: qwen1_5b (qwen2.5:1.5b) vs llama3_2 "
        "(llama3.2:latest) on the metrics above — the arms differ only "
        "in model, so the difference is attributable to the model; "
        "descriptive only, single seed 42, no significance tests, "
        "negative and 0.0 results stay in the record.",
        "Model coverage limit: two local models on one endpoint; no "
        "claim generalizes beyond these two models.",
        E16_NO_CLAIM_NOTE,
    ]


# --- The sheet (prepared, never granted) ------------------------------------

E16_CONFIRMATION = (
    "I authorize this exact E16 cross-model experiment (batch B6, two "
    "fresh arms): Provider: local Ollama only; Endpoint: "
    "http://localhost:11434/v1; Models: qwen2.5:1.5b (primary, the "
    "model of E0-E15) and llama3.2:latest (the design's documented "
    "llama3.2:3b alternative, 2.02 GB, installed with user approval on "
    "2026-10-06; qwen2.5:3b is not installed and is not pulled); "
    "Benchmark: T6 exactly (one task per category from "
    "benchmarks/research_tasks.yaml: instr_001, reas_001, struct_001, "
    "ver_001, plan_001, code_001). Identical configuration for both "
    "arms: population 4, generations 4, seed 42, mutation strategy "
    "independent at rate 0.2, crossover OFF, elitism 1, tournament size "
    "3, diversity recording ON with diversity preservation OFF, lineage "
    "recording ON, temperature range 0.0 to 1.0, retries 2, timeout 60 "
    "seconds, cache ON with one isolated cache file per arm (never "
    "shared across arms or models; cache keys include the model). Two "
    "fresh arms, run sequentially: (1) qwen1_5b - qwen2.5:1.5b; (2) "
    "llama3_2 - llama3.2:latest. Neither arm reuses any completed "
    "artifact: this is a fresh pair generated from the same seed, "
    "configuration and runner in one batch, so the two arms differ only "
    "in the model plus their own isolated output directory and cache "
    "path (verified offline before execution). Budgets recomputed from "
    "source: each arm maximum 99 provider calls (4 x 6 x 4 = 96 "
    "evaluations + 1 probe + 2 retry headroom), expected 78 per arm "
    "(24 + 54); batch maximum 198 (2 x 99), expected 156 (2 x 78). "
    "Outputs: two fresh directories under "
    "results/final/e16_crossmodel/ (qwen1_5b/ and llama3_2/; "
    "config.json before any call, then result.json; failure.json only "
    "for an incomplete arm; an incomplete batch is never resumed under "
    "this sheet - a fresh sheet is required). Analysis plan, recorded "
    "before execution: per-arm raw fitness, mean and best fitness as "
    "defined in each result.json, per-generation fitness progression, "
    "per-task results where available (not recorded by the shared arm "
    "runner), and the two models compared on those metrics - "
    "descriptive only, single seed 42, no significance claims, no claim "
    "of superiority or generalization beyond these two local models "
    "until after execution. Cloud fallback FORBIDDEN; paid fallback "
    "FORBIDDEN; no model pulls. E0, E1, E2, E4, E8, E12, E13, E14, E15 "
    "and every historical artifact and cache are never modified, "
    "overwritten or reused; all protected artifacts stay "
    "byte-identical. No E16 execution has occurred: this string has "
    "never been typed and gate E16_AUTHORIZATION_GRANTED stays False "
    "until it is confirmed verbatim in the session that executes."
)


def e16_sheet(arm: E16Arm | None = None) -> dict:
    """
    The complete prepared E16 authorization sheet, never abbreviated.

    With ``arm`` (the execution path) the top-level ``maximum_calls`` /
    ``expected_calls`` / ``cache_path`` / ``output`` / ``model`` fields
    describe that arm (the runner validates them per arm); the batch
    aggregates and the full two-arm table are always included. With
    ``arm=None`` the top-level budget fields are the batch aggregates
    (used by the §24 document record).
    """

    budget = e16_budget_summary()
    fingerprints = e16_assert_only_model_divergence()

    arms_table = [
        {
            "arm_id": arm_entry.arm_id,
            "role": arm_entry.role,
            "label": arm_entry.spec.label,
            "model": arm_entry.model,
            "output": arm_entry.output_dir,
            "cache_path": arm_entry.cache_path,
            "maximum_calls": budget["per_arm"][arm_entry.arm_id][
                "maximum_calls"
            ],
            "expected_calls": budget["per_arm"][arm_entry.arm_id][
                "expected_calls"
            ],
            "fingerprint": fingerprints[arm_entry.arm_id],
        }
        for arm_entry in E16_ARMS
    ]

    sheet: dict = {
        "batch": E16_BATCH,
        "authorization_batch": E16_AUTHORIZATION_BATCH,
        "sheet_section": E16_SHEET_SECTION,
        "status": "PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "experiment_purpose": (
            "E16: cross-model comparison — the identical experiment run "
            "on two local models (qwen2.5:1.5b and llama3.2:latest), "
            "two fresh arms differing only in the model, compared "
            "descriptively (single seed 42, no significance claims)"
        ),
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "models": list(E16_MODELS),
        "primary_model": E16_PRIMARY_MODEL,
        "second_model": E16_SECONDARY_MODEL,
        "model_availability": E16_MODEL_AVAILABILITY,
        "benchmark_path": BENCHMARK_PATH,
        "task_set": E16_TASK_SET,
        "tasks": list(E16_TASK_IDS),
        "task_count": E16_TASK_COUNT,
        "population": E16_POPULATION,
        "generations": E16_GENERATIONS,
        "seed": E16_SEED,
        "temperature_min": E16_TEMPERATURE_MIN,
        "temperature_max": E16_TEMPERATURE_MAX,
        "tournament_size": E16_TOURNAMENT_SIZE,
        "mutation_strategy": E16_MUTATION_STRATEGY,
        "mutation_rate": E16_MUTATION_RATE,
        "crossover": E16_CROSSOVER,
        "diversity_recording": E16_RECORD_DIVERSITY,
        "diversity_preservation": E16_DIVERSITY_PRESERVATION,
        "lineage_recording": E16_RECORD_LINEAGE,
        "elite_count": E16_ELITE,
        "timeout_seconds": E16_TIMEOUT_SECONDS,
        "max_retries": E16_MAX_RETRIES,
        "cache": True,
        "cache_policy": (
            "ON — one isolated cache file per arm, never shared across "
            "arms or models (cache keys include the model)"
        ),
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
        "arm_count": E16_ARM_COUNT,
        "arms": arms_table,
        "fresh_pair": (
            "both arms are fresh: no completed artifact is reused as a "
            "control, because no prior arm ever ran the second model"
        ),
        "only_field_divergence": (
            "verified offline by e16_assert_only_model_divergence(): "
            "both fingerprints are identical except model; output/cache "
            "paths are per-arm, isolated and excluded from the "
            "scientific fingerprint"
        ),
        "design_record": {
            "matrix_literal": (
                "docs/experiment.md E16 row executed as written: T6, "
                "population 4, generations 4, seed 42, two arms"
            ),
            "second_model": (
                "the design's documented alternative "
                "(llama3.2:latest = llama3.2:3b, 2.02 GB) installed with "
                "explicit user approval on 2026-10-06; the preferred "
                "qwen2.5:3b is not installed and is not pulled; no "
                "arbitrary model substitution"
            ),
            "fresh_pair": (
                "user-recorded design choice 2026-10-06: run the fresh "
                "pair (both arms) so seed, configuration, runner and "
                "batch are shared and only the model differs"
            ),
            "no_tuning_from_prior_results": (
                "no parameter was chosen or adjusted from any prior "
                "result: population, generations, seed, mutation, "
                "elitism and the task set come from the E16 matrix row"
            ),
            "single_run_limitation": (
                "descriptive only: one seed (42) per model, no "
                "significance testing"
            ),
            "recorded_on": "2026-10-06 (before any E16 execution)",
        },
        "budget": budget,
        "batch_maximum_calls": budget["batch_maximum_calls"],
        "batch_expected_calls": budget["batch_expected_calls"],
        "metrics": e16_metrics_manifest(),
        "analysis_plan": e16_analysis_plan(),
        "no_claim_rule": E16_NO_CLAIM_NOTE,
        "confirmation": {
            "string": E16_CONFIRMATION,
            "typed_in_session": False,
            "granted": False,
        },
    }

    if arm is None:
        sheet["maximum_calls"] = budget["batch_maximum_calls"]
        sheet["expected_calls"] = budget["batch_expected_calls"]
        return sheet

    guardrails = e16_execution_config(arm)
    sheet["arm_id"] = arm.arm_id
    sheet["role"] = arm.role
    sheet["label"] = arm.spec.label
    sheet["purpose"] = arm.spec.purpose
    sheet["model"] = arm.model
    sheet["cache_path"] = arm.cache_path
    sheet["output"] = f"{arm.output_dir}/"
    sheet["maximum_calls"] = guardrails.max_calls
    sheet["expected_calls"] = budget["per_arm"][arm.arm_id]["expected_calls"]
    sheet["llm_guardrails"] = guardrails.model_dump()
    sheet["fingerprint"] = fingerprints[arm.arm_id]
    return sheet


# --- Execution (crash-safe; called only by the authorized driver) ------------


def run_e16_arm(
    *,
    arm: E16Arm,
    paths: b2.RunPaths,
    executor,
    tasks: list[BenchmarkTask],
    authorization: dict,
    root: Path,
) -> dict:
    """
    Execute one E16 arm via the shared crash-safe runner and persist a
    validated ``result.json``.

    The E16 sheet is rebuilt and validated here (arm identity, model,
    guardrails) so a swapped sheet or arm can never execute under
    another arm's authorization — in particular an arm can never run
    under a sheet that records a different model. Any failure is
    recorded by ``b3_batch.run_b3_arm`` as ``failure.json`` without
    ``result.json``.
    """

    sheet = e16_sheet(arm)
    guardrails = e16_execution_config(arm)

    expected_paths = e16_run_paths(root, arm)
    if paths.output_dir != expected_paths.output_dir:
        raise E16Error(
            f"{arm.arm_id}: output dir {paths.output_dir} != expected "
            f"{expected_paths.output_dir} — an arm never writes into "
            "another arm's directory"
        )
    if paths.cache_path != expected_paths.cache_path:
        raise E16Error(
            f"{arm.arm_id}: cache path {paths.cache_path} != expected "
            f"{expected_paths.cache_path}"
        )
    if sheet["model"] != arm.model:
        raise E16Error(
            f"{arm.arm_id}: sheet model {sheet['model']!r} != arm model "
            f"{arm.model!r} — an arm never runs under another model's "
            "sheet"
        )
    if sheet["model"] != E16_MODEL_BY_ARM[arm.arm_id]:
        raise E16Error(f"{arm.arm_id}: model does not match its design slot")
    if sheet["arm_id"] != arm.arm_id:
        raise E16Error(f"{arm.arm_id}: sheet arm_id mismatch")
    if sheet["maximum_calls"] != guardrails.max_calls:
        raise E16Error(f"{arm.arm_id}: sheet maximum_calls mismatch")
    if sheet["expected_calls"] != E16_EXPECTED_CALLS_PER_ARM:
        raise E16Error(f"{arm.arm_id}: sheet expected_calls mismatch")
    if sheet["batch_maximum_calls"] != E16_MAX_CALLS_TOTAL:
        raise E16Error(f"{arm.arm_id}: sheet batch ceiling mismatch")

    # The executor's cache must resolve to this arm's isolated file and
    # nowhere else (fail closed before any call; ``LLMCache`` resolves
    # relative paths against the current working directory).
    execution = getattr(executor, "execution", None)
    if execution is None:
        raise E16Error(
            f"{arm.arm_id}: executor carries no execution guardrails"
        )
    if execution.use_cache is not True:
        raise E16Error(f"{arm.arm_id}: executor must run with cache ON")
    if execution.max_calls != E16_MAX_CALLS_PER_ARM:
        raise E16Error(
            f"{arm.arm_id}: executor ceiling {execution.max_calls} != "
            f"{E16_MAX_CALLS_PER_ARM}"
        )
    resolved_cache = Path(str(execution.cache_path or "")).resolve()
    if resolved_cache != paths.cache_path.resolve():
        raise E16Error(
            f"{arm.arm_id}: executor cache_path "
            f"{execution.cache_path!r} resolves to {resolved_cache}, "
            f"not the arm's isolated cache {paths.cache_path.resolve()} "
            "— an arm never writes or shares a cache outside its own "
            "directory"
        )

    return run_b3_arm(
        paths=paths,
        arm=arm.spec,
        executor=executor,
        tasks=tasks,
        sheet=sheet,
        authorization=authorization,
        root=root,
        benchmark_path=BENCHMARK_PATH,
        batch=E16_AUTHORIZATION_BATCH,
        model=arm.model,
    )
