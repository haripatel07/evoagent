"""E14 gene-ablation preparation: control + 4 frozen-gene arms (batch B5).

E14 ablates the four mutable genome dimensions (A13: ``planning_strategy``,
``reasoning_strategy``, ``verification_strategy``, ``temperature``;
``model``/``system_prompt`` are fixed experiment attributes, never
ablatable) by running five evolutionary arms that are identical except
for the frozen-gene treatment:

    control            frozen_genes = None            (all four unfrozen)
    freeze_planning    {"planning_strategy": "direct"}
    freeze_reasoning   {"reasoning_strategy": "concise"}
    freeze_verification {"verification_strategy": "self_check"}
    freeze_temperature {"temperature": 0.24}

Status: **PREPARED / UNPERFORMED**. Nothing here executes anything: no
provider calls, no model pulls, no writes under ``results/``. The exact
authorization string (§20 in ``docs/authorization.md``) is on file but
has never been typed; the driver gate (``scripts/run_e14.py``) stays
closed.

Design record (all decisions recorded 2026-09-29, BEFORE any E14 run):

* **Matrix literal.** The E14 plan row (``docs/experiment.md``) is
  executed as written: T6, population 4, generations 4, seed 42, one
  fresh control arm plus four frozen-gene arms. The row's estimate
  ("+4 arms ≈ 248") is recorded as **stale**: 248 fits only 4 arms at
  generations 3 with a reused control, while the row specifies
  generations 4 and no gens-4 control exists anywhere — the budget is
  therefore recomputed from current source as **5 fresh arms:
  495 maximum / 390 expected** (99 / 78 per arm).
* **Frozen values = E1's seed-42 selected configuration.** Each arm
  pins its one gene to that gene's value in E1's completed seed-42
  selected configuration (the reconstructed seed-42 primary evolved
  elite ``direct/concise/self_check/0.24`` recorded in
  ``docs/experiment.md`` and ``docs/authorization.md`` §19 before any
  E14 run). Values are verified offline by
  ``e14_frozen_values_evidence()``; they are never invented or tuned.
* **Only-field divergence.** Every arm starts from the same control
  fields (population, generations, seed, mutation strategy/rate,
  crossover, elitism, tournament, diversity/lineage recording, model,
  endpoint, benchmark, guardrails). Each ablation arm differs from the
  control **only** in its single ``frozen_genes`` entry plus its own
  isolated output directory and cache path and its execution metadata —
  proven offline by ``e14_assert_only_field_divergence()``.
* **Independence from E13.** E13's outcome (R = 0.9358) plays **no
  role** in this design: the frozen values come from E1's selected
  configuration as documented before E13 executed, and the control/
  generations/task-set choices come from the E14 matrix row.
* **No pre-execution gene claims.** No gene may be described as
  "important", "best" or "worst" during preparation; empirical
  conclusions exist only after execution (``E14_NO_CLAIM_NOTE``).

Task set is T6 exactly (one task per category; validity rule: never mix
T6 and T18 within a comparison). Cache is ON, one isolated file per arm,
never shared across compared arms. The shared crash-safe runner
(``b3_batch.run_b3_arm``) executes each arm: config.json before any
call, honest failure.json (never result.json) for an incomplete arm,
result.json only for a validated COMPLETED arm.

E1, E2, E4, E8, E13, E0 and every historical artifact/cache are never
modified, overwritten or reused.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from evoagent.evolution.factory import PopulationFactory
from evoagent.evolution.mutation import ABLATION_GENES, validate_frozen_genes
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

E14_BATCH = "E14"
E14_AUTHORIZATION_BATCH = "B5"
E14_SHEET_SECTION = "docs/authorization.md §20"
E14_EXPERIMENT_ID = "e14_ablation"


class E14Error(RuntimeError):
    """Fail-closed error for E14 preparation/execution checks."""


# --- Protocol constants (recomputed from current source where possible) -----

E14_TASK_SET = "T6"
E14_TASK_IDS: tuple[str, ...] = tuple(T6_TASK_IDS)
E14_TASK_COUNT = TASK_COUNT  # 6, verified == len(E14_TASK_IDS) below

E14_POPULATION = 4
E14_GENERATIONS = 4
E14_SEED = 42
E14_ELITE = 1
E14_TOURNAMENT_SIZE = DEFAULT_TOURNAMENT_SIZE  # 3
E14_MUTATION_STRATEGY = "independent"
E14_MUTATION_RATE = 0.2
E14_CROSSOVER = False
E14_RECORD_DIVERSITY = True
E14_DIVERSITY_PRESERVATION = False
E14_RECORD_LINEAGE = True
E14_TEMPERATURE_MIN = DEFAULT_TEMPERATURE_MIN  # 0.0
E14_TEMPERATURE_MAX = DEFAULT_TEMPERATURE_MAX  # 1.0
E14_TIMEOUT_SECONDS = DEFAULT_TIMEOUT_SECONDS  # 60
E14_MAX_RETRIES = DEFAULT_MAX_RETRIES  # 2

# Budget, recomputed from current source (runner_support +
# b3_batch.expected_provider_calls), never carried over from any plan:
#   ceiling/arm = population x tasks x generations + probe 1 + headroom 2
#               = 4 x 6 x 4 + 1 + 2 = 99
#   expected/arm (cache ON; probe absorbed by the generation-0 cache key)
#               = 4 x 6 + (4 - 1) x (4 - 1) x 6 = 24 + 54 = 78
#   batch (5 fresh arms: control + 4 ablations) = 495 / 390.
# The docs matrix estimate "+4 arms ≈ 248" is stale (see module
# docstring) and is never used as a budget.
E14_ARM_COUNT = 5
E14_MAX_CALLS_PER_ARM = 99
E14_EXPECTED_CALLS_PER_ARM = 78
E14_MAX_CALLS_TOTAL = 495
E14_EXPECTED_CALLS_TOTAL = 390

# --- Frozen values: E1's seed-42 selected configuration ---------------------

E14_FROZEN_VALUES: dict = {
    "planning_strategy": "direct",
    "reasoning_strategy": "concise",
    "verification_strategy": "self_check",
    "temperature": 0.24,
}

E14_FROZEN_VALUES_SOURCE = (
    "E1's completed seed-42 selected configuration (the reconstructed "
    "seed-42 primary evolved elite direct/concise/self_check/0.24, "
    "recorded in docs/experiment.md and docs/authorization.md §19 "
    "before any E14 run); verified offline by "
    "e14_frozen_values_evidence()"
)

E14_NO_CLAIM_NOTE = (
    "No gene may be described as important, best or worst during "
    "preparation: E14 comparisons are descriptive (single seed 42) and "
    "empirical conclusions about any gene exist only after execution."
)

# --- Fresh, isolated output --------------------------------------------------

E14_OUTPUT_ROOT = "results/final/e14_ablation"

E14_ARM_IDS: tuple[str, ...] = (
    "control",
    "freeze_planning",
    "freeze_reasoning",
    "freeze_verification",
    "freeze_temperature",
)

# Frozen-gene treatment per arm (control: nothing frozen).
E14_FROZEN_BY_ARM: dict[str, dict | None] = {
    "control": None,
    "freeze_planning": {"planning_strategy": "direct"},
    "freeze_reasoning": {"reasoning_strategy": "concise"},
    "freeze_verification": {"verification_strategy": "self_check"},
    "freeze_temperature": {"temperature": 0.24},
}


@dataclass(frozen=True)
class E14Arm:
    """One E14 arm: a B3-spec executable arm plus its frozen-gene treatment."""

    spec: ArmSpec
    frozen_genes: dict | None
    frozen_gene: str | None  # the single ablated gene, None for the control

    @property
    def arm_id(self) -> str:
        return self.spec.arm_id

    @property
    def role(self) -> str:
        return "control" if self.frozen_genes is None else "ablation"

    @property
    def output_dir(self) -> str:
        return self.spec.output_dir

    @property
    def cache_name(self) -> str | None:
        return self.spec.cache_name

    @property
    def cache_path(self) -> str | None:
        return self.spec.cache_path


def _build_arm(arm_id: str, label: str, purpose: str) -> E14Arm:
    frozen = E14_FROZEN_BY_ARM[arm_id]
    if frozen is not None:
        validate_frozen_genes(frozen)
        if set(frozen) - ABLATION_GENES:  # pragma: no cover - guarded above
            raise E14Error(f"{arm_id}: non-ablation gene in frozen set")
    return E14Arm(
        spec=ArmSpec(
            experiment=E14_BATCH,
            arm_id=arm_id,
            label=label,
            population=E14_POPULATION,
            generations=E14_GENERATIONS,
            seed=E14_SEED,
            mutation_strategy=E14_MUTATION_STRATEGY,
            mutation_rate=E14_MUTATION_RATE,
            crossover=E14_CROSSOVER,
            record_diversity=E14_RECORD_DIVERSITY,
            diversity_preservation=E14_DIVERSITY_PRESERVATION,
            record_lineage=E14_RECORD_LINEAGE,
            elite_count=E14_ELITE,
            status=STATUS_EXECUTABLE,
            purpose=purpose,
            output_dir=f"{E14_OUTPUT_ROOT}/{arm_id}",
            cache_name=f"{arm_id}_cache.json",
        ),
        frozen_genes=dict(frozen) if frozen else None,
        frozen_gene=next(iter(frozen)) if frozen else None,
    )


# Execution order: the control runs first, then the four ablation arms.
E14_ARMS: tuple[E14Arm, ...] = (
    _build_arm(
        "control",
        "control (all four mutable genes unfrozen)",
        "E14 control: standard evolution with nothing frozen — the "
        "reference every frozen-gene arm is compared against",
    ),
    _build_arm(
        "freeze_planning",
        "planning_strategy frozen to direct",
        "E14 ablation: planning dimension pinned to E1's seed-42 "
        "selected value; all other genes mutate as in the control",
    ),
    _build_arm(
        "freeze_reasoning",
        "reasoning_strategy frozen to concise",
        "E14 ablation: reasoning dimension pinned to E1's seed-42 "
        "selected value; all other genes mutate as in the control",
    ),
    _build_arm(
        "freeze_verification",
        "verification_strategy frozen to self_check",
        "E14 ablation: verification dimension pinned to E1's seed-42 "
        "selected value; all other genes mutate as in the control",
    ),
    _build_arm(
        "freeze_temperature",
        "temperature frozen to 0.24",
        "E14 ablation: temperature dimension pinned to E1's seed-42 "
        "selected value; all other genes mutate as in the control",
    ),
)


def e14_arm(arm_id: str) -> E14Arm:
    """Look up one E14 arm; fail closed on unknown ids."""

    for arm in E14_ARMS:
        if arm.arm_id == arm_id:
            return arm
    raise E14Error(
        f"unknown E14 arm {arm_id!r}; known: {', '.join(E14_ARM_IDS)}"
    )


# --- Output directories every E14 run must never touch -----------------------

E14_PROTECTED_OUTPUT_DIRS: tuple[str, ...] = (
    B3_PROTECTED_OUTPUT_DIRS
    + tuple(
        dict.fromkeys(
            arm.output_dir for arm in ALL_ARMS if arm.output_dir
        )
    )
    + (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
        "results/final/e13_robustness",
    )
)


# --- Fingerprints (only-field divergence, offline) ---------------------------


def e14_fingerprint(arm: E14Arm) -> dict:
    """
    Every scientific field of one arm, including its frozen-gene
    treatment. Output/cache paths are excluded on purpose: per-arm
    isolated paths are required by design and never part of the
    scientific configuration.
    """

    fingerprint = control_fingerprint(arm.spec)
    fingerprint["frozen_genes"] = (
        dict(arm.frozen_genes) if arm.frozen_genes else None
    )
    return fingerprint


def e14_fingerprints() -> dict[str, dict]:
    return {arm.arm_id: e14_fingerprint(arm) for arm in E14_ARMS}


def e14_assert_only_field_divergence() -> dict[str, dict]:
    """
    Fail closed unless the five fingerprints differ **only** in
    ``frozen_genes``, exactly as the design requires, and unless the
    per-arm output/cache paths are pairwise disjoint.

    Returns the fingerprint table on success.
    """

    problems: list[str] = []
    fingerprints = e14_fingerprints()
    control = fingerprints.get("control")
    if control is None:
        raise E14Error("control fingerprint missing")

    for arm_id, fingerprint in fingerprints.items():
        for key, value in control.items():
            if key == "frozen_genes":
                continue
            if fingerprint.get(key) != value:
                problems.append(
                    f"{arm_id}.{key} = {fingerprint.get(key)!r} != "
                    f"control {value!r}"
                )
        if fingerprint.get("frozen_genes") != E14_FROZEN_BY_ARM[arm_id]:
            problems.append(
                f"{arm_id}.frozen_genes = "
                f"{fingerprint.get('frozen_genes')!r} != "
                f"{E14_FROZEN_BY_ARM[arm_id]!r}"
            )
        for path_key in ("output_dir", "cache_path", "cache_name"):
            if path_key in fingerprint:
                problems.append(
                    f"{arm_id} fingerprint exposes {path_key}; paths "
                    "must be excluded from the scientific fingerprint"
                )

    if control.get("frozen_genes") is not None:
        problems.append("control must have frozen_genes None")

    output_dirs = [arm.output_dir for arm in E14_ARMS]
    cache_paths = [arm.cache_path for arm in E14_ARMS]
    if len(set(output_dirs)) != E14_ARM_COUNT:
        problems.append(f"output dirs not unique: {output_dirs}")
    if len(set(cache_paths)) != E14_ARM_COUNT:
        problems.append(f"cache paths not unique: {cache_paths}")
    for arm in E14_ARMS:
        if not arm.output_dir.startswith(f"{E14_OUTPUT_ROOT}/"):
            problems.append(f"{arm.arm_id} output outside {E14_OUTPUT_ROOT}")
        if arm.cache_path != f"{arm.output_dir}/{arm.cache_name}":
            problems.append(f"{arm.arm_id} cache not inside its output dir")

    if problems:
        raise E14Error(
            "E14 only-field divergence check failed: " + "; ".join(problems)
        )
    return fingerprints


# --- Frozen-values evidence (offline, fail closed) ---------------------------


def e14_frozen_values_evidence(root: Path) -> dict:
    """
    Verify the frozen values against their documented source — offline,
    read-only, no provider access.

    Checks, fail-closed (``E14Error``):

    1. The deterministic ``PopulationFactory`` seed-42 stream's first
       genome (E1's generation-0 ``agent_001``, the reconstructed
       seed-42 primary evolved elite) carries exactly these four gene
       values — so freezing them changes no fabricated value.
    2. The same four values appear in the pre-E14 documentation
       (``docs/experiment.md`` and ``docs/authorization.md`` §19).
    3. Cross-check against the E13 target spec constant (E13's design
       input, the same E1 seed-42 values — E13's *outcome* plays no
       role here).
    """

    problems: list[str] = []

    population = PopulationFactory(
        seed=42,
        model=MODEL,
        temperature_min=0.0,
        temperature_max=1.0,
    ).create(size=4)
    seed42 = population.get("agent_001").genome
    reconstruction = {
        gene: getattr(seed42, gene) for gene in E14_FROZEN_VALUES
    }
    for gene, value in E14_FROZEN_VALUES.items():
        if reconstruction[gene] != value:
            problems.append(
                f"seed-42 agent_001 {gene} = {reconstruction[gene]!r} "
                f"!= declared frozen value {value!r}"
            )

    experiment_doc = root / "docs" / "experiment.md"
    authorization_doc = root / "docs" / "authorization.md"
    if not experiment_doc.exists():
        problems.append("docs/experiment.md missing")
    else:
        text = experiment_doc.read_text(encoding="utf-8")
        if "direct/concise/self_check/0.24" not in text:
            problems.append(
                "docs/experiment.md does not record "
                "direct/concise/self_check/0.24"
            )
        if "E14" not in text:
            problems.append("docs/experiment.md has no E14 plan row")
    if not authorization_doc.exists():
        problems.append("docs/authorization.md missing")
    else:
        text = authorization_doc.read_text(encoding="utf-8")
        if "planning direct, reasoning concise, verification self_check, " \
                "temperature 0.24" not in text:
            problems.append(
                "docs/authorization.md does not record the seed-42 "
                "selected configuration values"
            )

    # Read-only cross-check of the same E1 design input E13 recorded.
    # E13's robustness outcome (R) is deliberately not consulted.
    from evoagent.experiments.e13_robustness import E13_TARGET_GENOME_SPEC

    for gene, value in E14_FROZEN_VALUES.items():
        if E13_TARGET_GENOME_SPEC.get(gene) != value:
            problems.append(
                f"E13 target spec {gene} = "
                f"{E13_TARGET_GENOME_SPEC.get(gene)!r} != {value!r}"
            )

    if problems:
        raise E14Error(
            "E14 frozen-values evidence check failed: " + "; ".join(problems)
        )

    return {
        "evidence_status": "E1_SEED42_SELECTED_CONFIGURATION",
        "frozen_values": dict(E14_FROZEN_VALUES),
        "source": E14_FROZEN_VALUES_SOURCE,
        "reconstruction": {
            "method": (
                "PopulationFactory(seed=42, model=qwen2.5:1.5b, "
                "temperature 0.0-1.0).create(4)['agent_001'].genome "
                "(deterministic, no LLM calls)"
            ),
            "genes": reconstruction,
        },
        "documented_in": [
            "docs/experiment.md (E13 target clarification block, "
            "pre-E14)",
            "docs/authorization.md §19 (E13 design record, pre-E14)",
        ],
        "e13_outcome_influence": (
            "none — E13's outcome (R) is not consulted; only the same "
            "documented E1 design input"
        ),
        "invented_or_tuned": False,
    }


# --- Tasks, guardrails, budgets ---------------------------------------------


def load_e14_tasks() -> list[BenchmarkTask]:
    """Load the exact T6 task set (shared loader, fail closed)."""

    tasks = load_t6_tasks()
    ids = tuple(task.id for task in tasks)
    if ids != E14_TASK_IDS:
        raise E14Error(f"T6 resolved to {ids}, expected {E14_TASK_IDS}")
    if len(tasks) != E14_TASK_COUNT:
        raise E14Error(f"T6 resolved to {len(tasks)} tasks")
    return tasks


def e14_execution_config(arm: E14Arm) -> LLMExecutionConfig:
    """
    Exact per-arm guardrails, recomputed from current source.

    ``build_llm_guardrails(tasks=6, population=4, generations=4)``
    yields ``max_calls = 4 x 6 x 4 + 1 probe + 2 retry headroom = 99``;
    caching stays ON with the arm's own isolated cache file.
    """

    guardrails = arm_guardrails(arm.spec, arm.cache_path or "unused.json")
    recomputed = build_llm_guardrails(
        E14_TASK_COUNT,
        E14_POPULATION,
        E14_GENERATIONS,
        cache_path=arm.cache_path or "unused.json",
    )
    if guardrails.max_calls != recomputed.max_calls:
        raise E14Error(
            f"arm guardrail {guardrails.max_calls} != recomputed "
            f"{recomputed.max_calls}"
        )
    if guardrails.max_calls != E14_MAX_CALLS_PER_ARM:
        raise E14Error(
            f"recomputed guardrail {guardrails.max_calls} != "
            f"{E14_MAX_CALLS_PER_ARM}"
        )
    if guardrails.use_cache is not True:
        raise E14Error("E14 runs with cache ON")
    return guardrails


def e14_executor_guardrails(
    arm: E14Arm, paths: b2.RunPaths
) -> LLMExecutionConfig:
    """
    The guardrails an E14 executor must be built with: the arm's exact
    ``e14_execution_config`` with ``cache_path`` pinned to the arm's
    **absolute** isolated cache file.

    ``LLMExecutor`` resolves a relative cache path against the current
    working directory, which would write (or read) a cache outside the
    arm's directory — potentially sharing one cache across compared
    arms. Pinning the absolute path here makes the isolated cache
    invariant independent of where the driver is invoked from.
    """

    guardrails = e14_execution_config(arm)
    return guardrails.model_copy(
        update={"cache_path": str(paths.cache_path)}
    )


def e14_budget_summary() -> dict:
    """Exact budget numbers with their derivations (offline, from source)."""

    problems: list[str] = []
    per_arm: dict[str, dict] = {}

    for arm in E14_ARMS:
        guardrails = e14_execution_config(arm)
        expected = expected_provider_calls(arm.spec)
        if expected != E14_EXPECTED_CALLS_PER_ARM:
            problems.append(
                f"{arm.arm_id} expected {expected} != "
                f"{E14_EXPECTED_CALLS_PER_ARM}"
            )
        per_arm[arm.arm_id] = {
            "maximum_calls": guardrails.max_calls,
            "expected_calls": expected,
        }

    if len(per_arm) != E14_ARM_COUNT:
        problems.append(f"arm count {len(per_arm)} != {E14_ARM_COUNT}")
    total_max = sum(entry["maximum_calls"] for entry in per_arm.values())
    total_expected = sum(entry["expected_calls"] for entry in per_arm.values())
    if total_max != E14_MAX_CALLS_TOTAL:
        problems.append(f"batch maximum {total_max} != {E14_MAX_CALLS_TOTAL}")
    if total_expected != E14_EXPECTED_CALLS_TOTAL:
        problems.append(
            f"batch expected {total_expected} != {E14_EXPECTED_CALLS_TOTAL}"
        )
    if E14_POPULATION * E14_TASK_COUNT * E14_GENERATIONS + 1 + 2 != \
            E14_MAX_CALLS_PER_ARM:
        problems.append("ceiling arithmetic changed")
    if E14_POPULATION * E14_TASK_COUNT + (E14_GENERATIONS - 1) * (
        E14_POPULATION - E14_ELITE
    ) * E14_TASK_COUNT != E14_EXPECTED_CALLS_PER_ARM:
        problems.append("expected-call arithmetic changed")
    if problems:
        raise E14Error(
            "E14 budget check failed: " + "; ".join(problems)
        )

    return {
        "per_arm": per_arm,
        "arm_count": E14_ARM_COUNT,
        "maximum_calls_per_arm": E14_MAX_CALLS_PER_ARM,
        "expected_calls_per_arm": E14_EXPECTED_CALLS_PER_ARM,
        "batch_maximum_calls": E14_MAX_CALLS_TOTAL,
        "batch_expected_calls": E14_EXPECTED_CALLS_TOTAL,
        "maximum_derivation": (
            "per arm: population 4 x tasks 6 x generations 4 = 96 "
            "evaluations + 1 probe allowance + 2 retry headroom = 99 "
            "(runner_support.build_llm_guardrails recomputed from "
            "source); batch: 5 arms x 99 = 495"
        ),
        "expected_derivation": (
            "per arm, cache ON: generation 0 costs 4 x 6 = 24 "
            "evaluations, later generations cost (4 - 1) x (4 - 1) x 6 "
            "= 54 (elites re-evaluate identically and hit the cache; "
            "the probe shares generation 0's first cache key) -> 78; "
            "batch: 5 x 78 = 390"
        ),
        "stale_plan_estimate": (
            "docs matrix row estimate '+4 arms ≈ 248' is STALE: 248 fits "
            "only 4 arms at generations 3 with a reused control, while "
            "the row specifies generations 4 and a fresh control; the "
            "authoritative budget is 495 maximum / 390 expected "
            "(recomputed from source 2026-09-29)"
        ),
        "cache": "ON — one isolated cache file per arm, never shared "
                 "across compared arms",
        "retries": E14_MAX_RETRIES,
        "timeout_seconds": E14_TIMEOUT_SECONDS,
    }


# --- Paths, isolation, overwrite protection ---------------------------------


def e14_run_paths(root: Path, arm: E14Arm) -> b2.RunPaths:
    """Fresh isolated paths for one arm (dirs are created at execution)."""

    return b2.RunPaths.build(
        (root / arm.output_dir).resolve(), arm.cache_name or "unused.json"
    )


def e14_assert_isolation(root: Path) -> None:
    """
    Fail closed unless E14 writes only into its own fresh batch
    directory, with per-arm isolated caches, outside every protected
    E0/E1/E2/E4/B3/E8/E13 directory. The batch directory must not exist
    yet.
    """

    if (root / E14_OUTPUT_ROOT).exists():
        raise E14Error(
            f"E14 output root already exists: {root / E14_OUTPUT_ROOT} — "
            "E14 requires a fresh directory (refusing to overwrite)"
        )

    for arm in E14_ARMS:
        paths = e14_run_paths(root, arm)
        try:
            b2.assert_isolated_paths(
                paths, root=root, protected_dirs=E14_PROTECTED_OUTPUT_DIRS
            )
        except RuntimeError as exc:
            raise E14Error(f"{arm.arm_id}: {exc}") from exc
        if paths.output_dir.exists():
            raise E14Error(
                f"{arm.arm_id} output dir already exists: "
                f"{paths.output_dir} (refusing to overwrite)"
            )
        if paths.cache_path.exists():
            raise E14Error(
                f"{arm.arm_id} cache file already exists: "
                f"{paths.cache_path} (refusing to run against an existing "
                "cache)"
            )


def e14_assert_no_overwrite(root: Path) -> None:
    """Fail closed unless every E14 write target is still free."""

    problems: list[str] = []
    if (root / E14_OUTPUT_ROOT).exists():
        problems.append(f"batch dir exists: {root / E14_OUTPUT_ROOT}")
    for arm in E14_ARMS:
        paths = e14_run_paths(root, arm)
        if paths.output_dir.exists():
            problems.append(f"output dir exists: {paths.output_dir}")
        for path in (paths.result_path, paths.failure_path, paths.config_path):
            if path.exists():
                problems.append(f"exists: {path}")
    if problems:
        raise E14Error(
            "E14 overwrite check failed: " + "; ".join(problems)
        )


# --- Metrics and analysis plan (recorded before execution) ------------------


def e14_metrics_manifest() -> dict[str, str]:
    """Every required metric and exactly where an E14 run records it."""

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
        "per-task results where available": (
            "NOT RECORDED in E14 artifacts — the shared arm runner "
            "records generation-level fitness only "
            "(record_evaluations=false, same as E5–E11); recorded "
            "honestly as unavailable, never estimated"
        ),
        "comparison vs control": (
            "computed post-execution by comparing each frozen arm's "
            "result.json metrics against the control arm's result.json "
            "(same model, evaluator, task set, seed, guardrails); "
            "descriptive only — no significance claim"
        ),
        "frozen-gene treatment actually used": (
            "each arm's result.json: configuration.frozen_genes and "
            "sheet.frozen_genes (null for the control); config.json "
            "records it before the first call"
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
            "cache_misses (per-arm isolated cache file)"
        ),
        "budget usage": (
            "each arm's result.json: llm_execution.budget_used_calls / "
            "budget_max_calls / budget_remaining / budget_exhausted "
            "(ceiling 99 per arm; batch 495)"
        ),
        "limitations": (
            "each arm's result.json: notes (single seed 42, descriptive "
            "only, no significance) — plus the E14 report limitations "
        ),
    }


def e14_analysis_plan() -> list[str]:
    """
    The E14 analysis plan, recorded BEFORE any E14 execution. The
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
        "Per-task results where available: honestly recorded as "
        "unavailable in E14 artifacts (record_evaluations=false, the "
        "same generation-level recording as E5–E11).",
        "Comparison vs control: every frozen arm compared against the "
        "control arm on the metrics above — descriptive only, single "
        "seed 42, no significance tests, negative and 0.0 results stay "
        "in the record.",
        E14_NO_CLAIM_NOTE,
    ]


# --- The sheet (prepared, never granted) ------------------------------------

E14_CONFIRMATION = (
    "I authorize this exact E14 gene-ablation experiment (batch B5, "
    "control + 4 frozen-gene arms): Provider: local Ollama only; "
    "Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; "
    "Benchmark: T6 exactly (one task per category from "
    "benchmarks/research_tasks.yaml: instr_001, reas_001, struct_001, "
    "ver_001, plan_001, code_001). Identical configuration for all "
    "five arms: population 4, generations 4, seed 42, mutation "
    "strategy independent at rate 0.2, crossover OFF, elitism 1, "
    "tournament size 3, diversity recording ON with diversity "
    "preservation OFF, lineage recording ON, temperature range 0.0 to "
    "1.0, retries 2, timeout 60 seconds, cache ON with one isolated "
    "cache file per arm (never shared across arms or seeds). Arms, run "
    "sequentially: (1) control - all four mutable genes unfrozen "
    "(frozen_genes null); (2) freeze_planning - planning_strategy "
    "frozen to direct; (3) freeze_reasoning - reasoning_strategy "
    "frozen to concise; (4) freeze_verification - verification_strategy "
    "frozen to self_check; (5) freeze_temperature - temperature frozen "
    "to 0.24. The four frozen values are E1's seed-42 selected "
    "configuration (the reconstructed seed-42 primary evolved elite "
    "direct/concise/self_check/0.24 recorded in docs/experiment.md and "
    "docs/authorization.md §19 before any E14 run); each ablation arm "
    "differs from the control only in its single frozen gene plus its "
    "own isolated output directory and cache path; model and "
    "system_prompt are fixed experiment attributes and never ablatable "
    "(A13). Budgets recomputed from source: each arm maximum 99 "
    "provider calls (4 x 6 x 4 = 96 evaluations + 1 probe + 2 retry "
    "headroom), expected 78 per arm; batch maximum 495 (5 x 99), "
    "expected 390 (5 x 78); the docs matrix estimate '+4 arms ~ 248' "
    "is recorded as stale because the matrix row specifies "
    "generations 4 and a fresh control (5 fresh runs). Outputs: five "
    "fresh directories under results/final/e14_ablation/ (control/, "
    "freeze_planning/, freeze_reasoning/, freeze_verification/, "
    "freeze_temperature/; config.json before any call, then "
    "result.json; failure.json only for an incomplete arm; an "
    "incomplete batch is never resumed under this sheet - a fresh "
    "sheet is required). Analysis plan, recorded before execution: "
    "per-arm raw fitness, mean and best fitness as defined in each "
    "result.json, per-generation fitness progression, per-task results "
    "where available (not recorded by the shared arm runner), and each "
    "frozen arm compared against the control - descriptive only, "
    "single seed 42, no significance claims, and no gene may be "
    "described as important, best, or worst until after execution; "
    "E13's outcome did not influence this design. Cloud fallback "
    "FORBIDDEN; paid fallback FORBIDDEN; no model pulls. E1, E2, E4, "
    "E8, E13, E0 and every historical artifact and cache are never "
    "modified, overwritten or reused; all protected artifacts stay "
    "byte-identical. No E14 execution has occurred: this string has "
    "never been typed and gate E14_AUTHORIZATION_GRANTED stays False "
    "until it is confirmed verbatim in the session that executes."
)


def e14_sheet(arm: E14Arm | None = None) -> dict:
    """
    The complete prepared E14 authorization sheet, never abbreviated.

    With ``arm`` (the execution path) the top-level ``maximum_calls`` /
    ``expected_calls`` / ``cache_path`` / ``output`` fields describe
    that arm (the runner validates them per arm); the batch aggregates
    and the full five-arm table are always included. With ``arm=None``
    the top-level budget fields are the batch aggregates (used by the
    §20 document record).
    """

    budget = e14_budget_summary()
    fingerprints = e14_assert_only_field_divergence()

    arms_table = [
        {
            "arm_id": arm_entry.arm_id,
            "role": arm_entry.role,
            "label": arm_entry.spec.label,
            "frozen_genes": dict(arm_entry.frozen_genes)
            if arm_entry.frozen_genes else None,
            "frozen_gene": arm_entry.frozen_gene,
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
        for arm_entry in E14_ARMS
    ]

    sheet: dict = {
        "batch": E14_BATCH,
        "authorization_batch": E14_AUTHORIZATION_BATCH,
        "sheet_section": E14_SHEET_SECTION,
        "status": "PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "experiment_purpose": (
            "E14: gene ablation over the four mutable genome dimensions "
            "(planning/reasoning/verification/temperature) — one "
            "control arm plus four frozen-gene arms, compared "
            "descriptively (single seed 42, no significance claims)"
        ),
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "benchmark_path": BENCHMARK_PATH,
        "task_set": E14_TASK_SET,
        "tasks": list(E14_TASK_IDS),
        "task_count": E14_TASK_COUNT,
        "population": E14_POPULATION,
        "generations": E14_GENERATIONS,
        "seed": E14_SEED,
        "temperature_min": E14_TEMPERATURE_MIN,
        "temperature_max": E14_TEMPERATURE_MAX,
        "tournament_size": E14_TOURNAMENT_SIZE,
        "mutation_strategy": E14_MUTATION_STRATEGY,
        "mutation_rate": E14_MUTATION_RATE,
        "crossover": E14_CROSSOVER,
        "diversity_recording": E14_RECORD_DIVERSITY,
        "diversity_preservation": E14_DIVERSITY_PRESERVATION,
        "lineage_recording": E14_RECORD_LINEAGE,
        "elite_count": E14_ELITE,
        "timeout_seconds": E14_TIMEOUT_SECONDS,
        "max_retries": E14_MAX_RETRIES,
        "cache": True,
        "cache_policy": (
            "ON — one isolated cache file per arm, never shared across "
            "compared arms"
        ),
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
        "arm_count": E14_ARM_COUNT,
        "arms": arms_table,
        "only_field_divergence": (
            "verified offline by e14_assert_only_field_divergence(): "
            "all five fingerprints are identical except frozen_genes; "
            "output/cache paths are per-arm, isolated and excluded from "
            "the scientific fingerprint"
        ),
        "frozen_values_source": E14_FROZEN_VALUES_SOURCE,
        "design_record": {
            "matrix_literal": (
                "docs/experiment.md E14 row executed as written: T6, "
                "population 4, generations 4, seed 42, control + 4 "
                "frozen-gene arms"
            ),
            "stale_plan_estimate": budget["stale_plan_estimate"],
            "control": (
                "fresh control arm (frozen_genes null) with the same "
                "configuration as every ablation arm"
            ),
            "frozen_values": dict(E14_FROZEN_VALUES),
            "e13_outcome_influence": (
                "none — E13's robustness result plays no role in the "
                "E14 design; frozen values come from E1's documented "
                "seed-42 selected configuration and the run parameters "
                "from the E14 matrix row"
            ),
            "no_pre_execution_gene_claims": E14_NO_CLAIM_NOTE,
            "recorded_on": "2026-09-29 (before any E14 execution)",
        },
        "budget": budget,
        "batch_maximum_calls": budget["batch_maximum_calls"],
        "batch_expected_calls": budget["batch_expected_calls"],
        "metrics": e14_metrics_manifest(),
        "analysis_plan": e14_analysis_plan(),
        "no_claim_rule": E14_NO_CLAIM_NOTE,
        "confirmation": {
            "string": E14_CONFIRMATION,
            "typed_in_session": False,
            "granted": False,
        },
    }

    if arm is None:
        sheet["maximum_calls"] = budget["batch_maximum_calls"]
        sheet["expected_calls"] = budget["batch_expected_calls"]
        return sheet

    guardrails = e14_execution_config(arm)
    sheet["arm_id"] = arm.arm_id
    sheet["role"] = arm.role
    sheet["label"] = arm.spec.label
    sheet["purpose"] = arm.spec.purpose
    sheet["frozen_genes"] = (
        dict(arm.frozen_genes) if arm.frozen_genes else None
    )
    sheet["frozen_gene"] = arm.frozen_gene
    sheet["cache_path"] = arm.cache_path
    sheet["output"] = f"{arm.output_dir}/"
    sheet["maximum_calls"] = guardrails.max_calls
    sheet["expected_calls"] = budget["per_arm"][arm.arm_id]["expected_calls"]
    sheet["llm_guardrails"] = guardrails.model_dump()
    sheet["fingerprint"] = fingerprints[arm.arm_id]
    return sheet


# --- Execution (crash-safe; called only by the authorized driver) ------------


def run_e14_arm(
    *,
    arm: E14Arm,
    paths: b2.RunPaths,
    executor,
    tasks: list[BenchmarkTask],
    authorization: dict,
    root: Path,
) -> dict:
    """
    Execute one E14 arm via the shared crash-safe runner and persist a
    validated ``result.json``.

    The E14 sheet is rebuilt and validated here (arm identity, frozen
    treatment, guardrails) so a swapped sheet or arm can never execute
    under another arm's authorization. Any failure is recorded by
    ``b3_batch.run_b3_arm`` as ``failure.json`` without ``result.json``.
    """

    sheet = e14_sheet(arm)
    guardrails = e14_execution_config(arm)

    expected_paths = e14_run_paths(root, arm)
    if paths.output_dir != expected_paths.output_dir:
        raise E14Error(
            f"{arm.arm_id}: output dir {paths.output_dir} != expected "
            f"{expected_paths.output_dir} — an arm never writes into "
            "another arm's directory"
        )
    if paths.cache_path != expected_paths.cache_path:
        raise E14Error(
            f"{arm.arm_id}: cache path {paths.cache_path} != expected "
            f"{expected_paths.cache_path}"
        )
    if sheet["frozen_genes"] != arm.frozen_genes:
        raise E14Error(
            f"{arm.arm_id}: sheet frozen_genes {sheet['frozen_genes']!r} "
            f"!= arm frozen_genes {arm.frozen_genes!r}"
        )
    if sheet["frozen_genes"] != E14_FROZEN_BY_ARM[arm.arm_id]:
        raise E14Error(f"{arm.arm_id}: frozen treatment mismatch")
    if sheet["maximum_calls"] != guardrails.max_calls:
        raise E14Error(f"{arm.arm_id}: sheet maximum_calls mismatch")
    if sheet["expected_calls"] != E14_EXPECTED_CALLS_PER_ARM:
        raise E14Error(f"{arm.arm_id}: sheet expected_calls mismatch")
    if sheet["batch_maximum_calls"] != E14_MAX_CALLS_TOTAL:
        raise E14Error(f"{arm.arm_id}: sheet batch ceiling mismatch")

    # The executor's cache must resolve to this arm's isolated file and
    # nowhere else (fail closed before any call; ``LLMCache`` resolves
    # relative paths against the current working directory).
    execution = getattr(executor, "execution", None)
    if execution is None:
        raise E14Error(
            f"{arm.arm_id}: executor carries no execution guardrails"
        )
    if execution.use_cache is not True:
        raise E14Error(f"{arm.arm_id}: executor must run with cache ON")
    if execution.max_calls != E14_MAX_CALLS_PER_ARM:
        raise E14Error(
            f"{arm.arm_id}: executor ceiling {execution.max_calls} != "
            f"{E14_MAX_CALLS_PER_ARM}"
        )
    resolved_cache = Path(str(execution.cache_path or "")).resolve()
    if resolved_cache != paths.cache_path.resolve():
        raise E14Error(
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
        batch=E14_AUTHORIZATION_BATCH,
        frozen_genes=arm.frozen_genes,
    )
