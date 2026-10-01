"""E8 preparation: diversity preservation OFF vs ON — PREPARED / UNPERFORMED.

This module defines the *fresh* E8 experiment that the Phase-B engineering
work (immigrant-based diversity preservation in ``EvolutionEngine`` +
``ExperimentConfig``) made possible:

* **control arm** — ``diversity_preservation=false``;
* **treatment arm** — ``diversity_preservation=true`` with
  ``diversity_threshold=0.5`` and ``immigrant_rate=0.25``.

Everything else (model, endpoint, benchmark, tasks, seed, population,
generations, mutation, crossover, elite count, evaluator, fitness
definition, timeout, retries) is identical by construction, and the
control fingerprints prove it: the two fingerprints differ in exactly one
field, ``diversity_preservation``.

Status: **PREPARED / UNPERFORMED**. Nothing here executes anything: no
provider calls, no model pulls, no writes under ``results/``. The exact
authorization string (``E8_CONFIRMATION``) is on file but has never been
typed in a session; the driver gate stays closed. Research question
**RQ-S4** ("Does preserving population diversity improve evolutionary
search?") and experiment **EXP-D** ("Diversity — does diversity affect
convergence?") therefore remain **unanswered**.

The blocked B3 arm ``e8_arm_b`` is a historical artifact of a world where
the mechanism did not exist; it is never reused as a research result, and
the E8 control is a fresh contemporaneous run rather than a substitute
reference to any B3/E5 artifact.
"""

from __future__ import annotations

from pathlib import Path

from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3_BATCH,
    BENCHMARK_PATH,
    CLOUD_FALLBACK,
    DEFAULT_ELITE,
    DEFAULT_GENERATIONS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_POPULATION,
    DEFAULT_SEED,
    DEFAULT_TEMPERATURE_MAX,
    DEFAULT_TEMPERATURE_MIN,
    DEFAULT_TIMEOUT_SECONDS,
    DEFAULT_TOURNAMENT_SIZE,
    ENDPOINT,
    E8_DIVERSITY_THRESHOLD,
    E8_IMMIGRANT_RATE,
    MODEL,
    PAID_FALLBACK,
    PROVIDER_POLICY,
    T6_TASK_IDS,
    TASK_COUNT,
    ArmSpec,
    STATUS_EXECUTABLE,
    _control_fields,
    arm_experiment_config,
    arm_guardrails,
    arm_sheet,
    control_fingerprint,
    expected_provider_calls,
    load_t6_tasks,
)
from evoagent.experiments.config import ExperimentConfig

E8_BATCH = "E8"

# --- Research framing -------------------------------------------------------
E8_RESEARCH_QUESTION = (
    "RQ-S4: Does preserving population diversity improve evolutionary search?"
)
E8_EXPERIMENT_PURPOSE = (
    "EXP-D: Diversity — does diversity affect convergence? "
    "(diversity preservation OFF vs ON, single seed 42, descriptive only)"
)

# --- Fresh, isolated paths (no historical artifact is written or read) ------
E8_CONTROL_ID = "e8_ctrl_off"
E8_TREATMENT_ID = "e8_treat_on"

E8_CONTROL_DIR = "results/final/e8_preservation/control_off"
E8_TREATMENT_DIR = "results/final/e8_preservation/treatment_on"
E8_CONTROL_CACHE_NAME = "e8_control_off_cache.json"
E8_TREATMENT_CACHE_NAME = "e8_treatment_on_cache.json"
E8_OUTPUT_DIRS: tuple[str, ...] = (E8_CONTROL_DIR, E8_TREATMENT_DIR)
E8_CACHE_NAMES: tuple[str, ...] = (
    E8_CONTROL_CACHE_NAME,
    E8_TREATMENT_CACHE_NAME,
)


def _e8_arm(
    arm_id: str,
    label: str,
    purpose: str,
    output_dir: str,
    cache_name: str,
    **overrides,
) -> ArmSpec:
    return ArmSpec(
        experiment=E8_BATCH,
        arm_id=arm_id,
        label=label,
        status=STATUS_EXECUTABLE,
        purpose=purpose,
        output_dir=output_dir,
        cache_name=cache_name,
        **_control_fields(**overrides),
    )


E8_CONTROL_ARM = _e8_arm(
    E8_CONTROL_ID,
    "diversity preservation OFF (fresh control)",
    (
        "E8 control arm: RQ-S4/EXP-D baseline — diversity preservation "
        "OFF, fresh run, nothing reused from B3/E5"
    ),
    E8_CONTROL_DIR,
    E8_CONTROL_CACHE_NAME,
)

E8_TREATMENT_ARM = _e8_arm(
    E8_TREATMENT_ID,
    "diversity preservation ON (treatment)",
    (
        "E8 treatment arm: diversity preservation ON "
        f"(threshold={E8_DIVERSITY_THRESHOLD}, "
        f"immigrant_rate={E8_IMMIGRANT_RATE}); the only intended variable "
        "against the control"
    ),
    E8_TREATMENT_DIR,
    E8_TREATMENT_CACHE_NAME,
    diversity_preservation=True,
    diversity_threshold=E8_DIVERSITY_THRESHOLD,
    immigrant_rate=E8_IMMIGRANT_RATE,
)

E8_ARMS: tuple[ArmSpec, ...] = (E8_CONTROL_ARM, E8_TREATMENT_ARM)
E8_ARMS_BY_ID: dict[str, ArmSpec] = {arm.arm_id: arm for arm in E8_ARMS}


def get_e8_arm(arm_id: str) -> ArmSpec:
    try:
        return E8_ARMS_BY_ID[arm_id]
    except KeyError:
        raise KeyError(
            f"Unknown E8 arm {arm_id!r}. Known E8 arms: "
            + ", ".join(sorted(E8_ARMS_BY_ID))
        ) from None


# ---------------------------------------------------------------------------
# Guardrails — recomputed from current source, never carried over blindly
# ---------------------------------------------------------------------------

E8_MAX_CALLS_PER_ARM = 75
E8_EXPECTED_CALLS_PER_ARM = 60
E8_COMBINED_MAX_CALLS = 150
E8_COMBINED_EXPECTED_CALLS = 120

E8_MAX_CALLS_DERIVATION = (
    "population 4 x tasks 6 x generations 3 = 72 evaluations "
    "+ 1 probe allowance + 2 retry headroom = 75 (recomputed from "
    "runner_support.build_llm_guardrails)"
)
E8_EXPECTED_CALLS_DERIVATION = (
    "4 x 6 (generation 0) + (3 - 1) x (4 - 1) x 6 (non-elite slots; "
    "elites are re-evaluated identically and hit cache) = 24 + 36 = 60 "
    "(recomputed from b3_batch.expected_provider_calls; preservation "
    "immigrants replace non-elite slots, so they add no extra calls)"
)


def e8_guardrail_summary() -> dict:
    """Exact per-arm and combined budget, recomputed from current source."""

    per_arm: dict[str, dict] = {}
    for arm in E8_ARMS:
        guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
        expected = expected_provider_calls(arm)
        if guardrails.max_calls != E8_MAX_CALLS_PER_ARM:
            raise AssertionError(  # pragma: no cover - defensive
                f"{arm.arm_id} ceiling {guardrails.max_calls} != "
                f"documented {E8_MAX_CALLS_PER_ARM}"
            )
        if expected != E8_EXPECTED_CALLS_PER_ARM:
            raise AssertionError(  # pragma: no cover - defensive
                f"{arm.arm_id} expected {expected} != "
                f"documented {E8_EXPECTED_CALLS_PER_ARM}"
            )
        per_arm[arm.arm_id] = {
            "maximum_calls": guardrails.max_calls,
            "expected_calls": expected,
            "cache_path": arm.cache_path,
            "output_dir": arm.output_dir,
        }

    combined_max = sum(v["maximum_calls"] for v in per_arm.values())
    combined_expected = sum(v["expected_calls"] for v in per_arm.values())
    if combined_max != E8_COMBINED_MAX_CALLS:
        raise AssertionError(  # pragma: no cover - defensive
            f"combined ceiling {combined_max} != {E8_COMBINED_MAX_CALLS}"
        )
    if combined_expected != E8_COMBINED_EXPECTED_CALLS:
        raise AssertionError(  # pragma: no cover - defensive
            f"combined expected {combined_expected} != "
            f"{E8_COMBINED_EXPECTED_CALLS}"
        )

    return {
        "per_arm": per_arm,
        "combined_maximum_calls": combined_max,
        "combined_expected_calls": combined_expected,
        "maximum_calls_derivation": E8_MAX_CALLS_DERIVATION,
        "expected_calls_derivation": E8_EXPECTED_CALLS_DERIVATION,
        "charged": (
            "Each arm runs under its own ceiling; the combined figure is "
            "the worst case both arms can ever spend together."
        ),
    }


# ---------------------------------------------------------------------------
# Configurations and the "only intended variable" proof
# ---------------------------------------------------------------------------


def e8_configs() -> dict[str, ExperimentConfig]:
    """Validate both arms' ExperimentConfigs (offline, no provider)."""

    configs: dict[str, ExperimentConfig] = {}
    for arm in E8_ARMS:
        configs[arm.arm_id] = arm_experiment_config(
            arm, cache_path=arm.cache_path
        )
    return configs


def e8_control_differences() -> dict:
    """
    Prove the only intended variable is diversity preservation.

    Compares the two arms' 22-field control fingerprints and their full
    ``ExperimentConfig`` dumps; both must differ in exactly the fields
    listed here (and nothing else).
    """

    fingerprints = {
        arm.arm_id: control_fingerprint(arm) for arm in E8_ARMS
    }
    off_fp = fingerprints[E8_CONTROL_ID]
    on_fp = fingerprints[E8_TREATMENT_ID]
    fingerprint_diff = sorted(
        key
        for key in set(off_fp) | set(on_fp)
        if off_fp.get(key) != on_fp.get(key)
    )

    configs = e8_configs()
    off_cfg = configs[E8_CONTROL_ID].model_dump()
    on_cfg = configs[E8_TREATMENT_ID].model_dump()

    # The per-arm LLM block differs only by its cache path — caches are
    # isolated per arm by design (the same exclusion control_fingerprint
    # documents). Everything else must match exactly.
    off_llm = dict(off_cfg.get("llm") or {})
    on_llm = dict(on_cfg.get("llm") or {})
    off_llm.pop("cache_path", None)
    on_llm.pop("cache_path", None)
    llm_differs_only_by_cache_path = off_llm == on_llm and (
        off_cfg["llm"]["cache_path"] != on_cfg["llm"]["cache_path"]
    )

    config_diff = sorted(
        key
        for key in (set(off_cfg) | set(on_cfg)) - {"llm"}
        if off_cfg.get(key) != on_cfg.get(key)
    )

    return {
        "control_fingerprints": fingerprints,
        "fingerprint_differing_fields": fingerprint_diff,
        "config_differing_fields_excluding_per_arm_cache": config_diff,
        "llm_block_differs_only_by_cache_path": llm_differs_only_by_cache_path,
        "fingerprint_field_count": len(off_fp),
        "identical_fields": {
            key: off_fp[key]
            for key in sorted(off_fp)
            if key not in fingerprint_diff
        },
    }


# ---------------------------------------------------------------------------
# Metrics the run must preserve and report (never fabricated)
# ---------------------------------------------------------------------------


def e8_metrics_manifest() -> dict[str, str]:
    """
    Every required metric and exactly where an E8 run records it.

    All locations are produced by ``b3_batch.run_b3_arm`` (the crash-safe
    B3 runner, which the E8 driver reuses with ``batch="E8"``); values
    absent because a provider genuinely did not report them stay absent —
    an honest unavailable state, never a fabricated number.
    """

    return {
        "fitness progression by generation": (
            "result.json: fitness_progression[] "
            "(generation, best_fitness, average_fitness)"
        ),
        "mean fitness": (
            "result.json: fitness.mean_over_generations and "
            "fitness_progression[].average_fitness per generation"
        ),
        "best fitness": (
            "result.json: fitness.best and "
            "fitness_progression[].best_fitness"
        ),
        "diversity by generation": (
            "result.json: diversity[].diversity (== "
            "GenerationResult.diversity)"
        ),
        "diversity_population_size": (
            "result.json: diversity[].diversity_population_size"
        ),
        "preservation_triggered": (
            "result.json: diversity[].preservation_triggered "
            "(treatment arm; run_b3_arm fails closed if a "
            "preservation-enabled arm records no preservation metadata; "
            "control arm records preservation fields as null by design)"
        ),
        "immigrant_count": (
            "result.json: diversity[].immigrant_count"
        ),
        "diversity_before": (
            "result.json: diversity[].diversity_before"
        ),
        "diversity_after": (
            "result.json: diversity[].diversity_after"
        ),
        "lineage/origin data": (
            "result.json: lineage (origin counts including 'immigrant', "
            "per-agent records with parent_ids)"
        ),
        "latency": (
            "result.json: llm_execution.latency (per-call aggregates "
            "recorded by LLMExecutor)"
        ),
        "token usage or honest unavailable state": (
            "result.json: llm_execution token aggregates when the local "
            "provider reports them; otherwise the field stays absent and "
            "is reported as unavailable — never fabricated"
        ),
        "cache hits/misses": (
            "result.json: llm_execution.cache_hits / cache_misses"
        ),
        "provider calls": (
            "result.json: llm_execution.successful_calls + failed_calls "
            "(== budget_used_calls)"
        ),
        "retries": "result.json: llm_execution.retries",
        "failures": (
            "result.json: llm_execution.failed_calls, failure_events, "
            "failure_counts; any non-completed run instead writes "
            "failure.json (status INCOMPLETE_NOT_COMPLETED, "
            "result_written=false) and never result.json"
        ),
        "budget usage": (
            "result.json: llm_execution.budget_used_calls / "
            "budget_max_calls / budget_remaining / budget_exhausted; "
            "llm_guardrails carries the authorized ceiling"
        ),
    }


# ---------------------------------------------------------------------------
# The sheet (prepared, never granted)
# ---------------------------------------------------------------------------

E8_CONFIRMATION = (
    "I authorize this exact E8 batch (diversity preservation OFF vs ON, "
    "both arms fresh runs): Provider: local Ollama only; Endpoint: "
    "http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 "
    "exactly (instr_001, reas_001, struct_001, ver_001, plan_001, "
    "code_001) from benchmarks/research_tasks.yaml; Shared defaults for "
    "both arms: population 4, generations 3, seed 42, tournament 3, "
    "elite count 1, mutation strategy independent at rate 0.2, crossover "
    "false, diversity recording true, lineage recording true, timeout 60 "
    "seconds, retries 2, cache ON at a fresh isolated per-arm file, "
    "temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback "
    "FORBIDDEN. Two arms, each with its own isolated output directory "
    "and cache, and no historical B3 or E5 artifact used as a "
    "substitute: E8 control diversity preservation OFF -> "
    "results/final/e8_preservation/control_off/ (cache "
    "results/final/e8_preservation/control_off/e8_control_off_cache."
    "json), maximum 75, expected 60; E8 treatment diversity preservation "
    "ON with diversity_threshold 0.5 and immigrant_rate 0.25 -> "
    "results/final/e8_preservation/treatment_on/ (cache "
    "results/final/e8_preservation/treatment_on/e8_treatment_on_cache."
    "json), maximum 75, expected 60. Combined enforced maximum for E8: "
    "150 provider calls (expected 120); no arm may exceed its own "
    "ceiling. Research question RQ-S4: Does preserving population "
    "diversity improve evolutionary search? Experiment purpose EXP-D: "
    "Diversity — does diversity affect convergence? The only intended "
    "variable between the arms is diversity preservation (OFF vs ON); "
    "model, benchmark, tasks, seed, population, generations, mutation, "
    "crossover, elite count, evaluator, fitness definition, timeout and "
    "retries are identical. No cloud or paid fallback is permitted. E0, "
    "E1, E2 and E4 results and caches are never reused, modified or "
    "overwritten; the blocked B3 e8_arm_b arm is never used as a "
    "research result."
)


def e8_sheet() -> dict:
    """The complete prepared E8 authorization sheet (never abbreviated)."""

    arm_sheets = []
    for arm in E8_ARMS:
        sheet = arm_sheet(arm)
        sheet["batch"] = E8_BATCH
        arm_sheets.append(sheet)

    differences = e8_control_differences()
    guardrails = e8_guardrail_summary()

    return {
        "batch": E8_BATCH,
        "status": "PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED — NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "research_question": E8_RESEARCH_QUESTION,
        "experiment_purpose": E8_EXPERIMENT_PURPOSE,
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "benchmark_path": BENCHMARK_PATH,
        "task_set": "T6",
        "tasks": list(T6_TASK_IDS),
        "task_count": TASK_COUNT,
        "shared_defaults": {
            "population": DEFAULT_POPULATION,
            "generations": DEFAULT_GENERATIONS,
            "seed": DEFAULT_SEED,
            "tournament_size": DEFAULT_TOURNAMENT_SIZE,
            "elite_count": DEFAULT_ELITE,
            "mutation_strategy": "independent",
            "mutation_rate": 0.2,
            "crossover": False,
            "diversity_recording": True,
            "lineage_recording": True,
            "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
            "max_retries": DEFAULT_MAX_RETRIES,
            "cache": "ON (fresh isolated per-arm file)",
            "temperature_min": DEFAULT_TEMPERATURE_MIN,
            "temperature_max": DEFAULT_TEMPERATURE_MAX,
            "evaluator": "benchmark partial-credit scoring (identical)",
            "fitness_definition": "identical across arms",
        },
        "arms": arm_sheets,
        "control": arm_sheets[0],
        "treatment": arm_sheets[1],
        "control_fingerprint_distinguishes_on_vs_off": (
            differences["fingerprint_differing_fields"]
            == ["diversity_preservation"]
        ),
        "only_intended_variable": differences,
        "budget": guardrails,
        "combined_maximum_calls": guardrails["combined_maximum_calls"],
        "combined_expected_calls": guardrails["combined_expected_calls"],
        "cloud_fallback": CLOUD_FALLBACK,
        "paid_fallback": PAID_FALLBACK,
        "no_historical_substitute": (
            "Both arms are fresh runs under this sheet. The blocked B3 "
            "e8_arm_b artifact is never used as a research result, and "
            "no B3/E5 result is reused, copied, modified or overwritten."
        ),
        "metrics": e8_metrics_manifest(),
        "confirmation": {
            "string": E8_CONFIRMATION,
            "typed_in_session": False,
            "granted": False,
        },
    }


# ---------------------------------------------------------------------------
# Overwrite protection (preparation-time check)
# ---------------------------------------------------------------------------


def e8_assert_no_overwrite(root: Path, arm_id: str | None = None) -> None:
    """
    Fail closed unless the specified E8 arm's output path is free and
    no completed artifact would be overwritten.

    If ``arm_id`` is provided, only that arm is checked. If omitted,
    both arms are checked (pre-flight use).
    """

    from evoagent.experiments.e8_experiment import get_e8_arm
    from evoagent.experiments import b2_baselines as b2

    problems: list[str] = []

    arms_to_check = E8_ARMS if arm_id is None else (get_e8_arm(arm_id),)

    for arm in arms_to_check:
        if not arm.output_dir or not arm.cache_name:
            problems.append(f"{arm.arm_id}: missing output/cache declaration")
            continue

        output_dir = root / arm.output_dir
        if output_dir.exists():
            names = sorted(p.name for p in output_dir.iterdir())
            problems.append(
                f"{arm.arm_id}: output dir already exists "
                f"({arm.output_dir}: {names})"
            )

        paths = b2.RunPaths.build(output_dir, arm.cache_name)
        try:
            b2.refuse_if_result_exists(paths)
        except FileExistsError as exc:
            problems.append(str(exc))

    if problems:
        raise RuntimeError(
            "E8 overwrite check failed: " + "; ".join(problems)
        )


def assert_e8_isolation(root: Path) -> None:
    """
    Fail closed unless both E8 arms write only to their own directory,
    with their own uniquely named cache, outside every protected
    directory and outside every B3 arm's output directory.
    """

    from evoagent.experiments.b3_batch import (
        ALL_ARMS,
        B3_PROTECTED_OUTPUT_DIRS,
    )

    root_resolved = root.resolve()
    seen_dirs: set[Path] = set()
    seen_caches: set[str] = set()
    b3_outputs = {
        (root_resolved / arm.output_dir).resolve()
        for arm in ALL_ARMS
        if arm.output_dir
    }

    for arm in E8_ARMS:
        if not arm.output_dir or not arm.cache_name:
            raise RuntimeError(
                f"Executable E8 arm {arm.arm_id} is missing output/cache."
            )
        if arm.cache_name in seen_caches:
            raise RuntimeError(
                f"Cache name {arm.cache_name!r} used by more than one arm."
            )
        seen_caches.add(arm.cache_name)

        output_dir = (root_resolved / arm.output_dir).resolve()
        if output_dir in seen_dirs:
            raise RuntimeError(
                f"Output dir {arm.output_dir} used by more than one arm."
            )
        seen_dirs.add(output_dir)

        for relative in B3_PROTECTED_OUTPUT_DIRS:
            protected = (root_resolved / relative).resolve()
            if output_dir == protected or protected in output_dir.parents:
                raise RuntimeError(
                    f"E8 output {output_dir} is inside the protected "
                    f"directory {protected}; refusing to run."
                )

        if output_dir in b3_outputs:
            raise RuntimeError(
                f"E8 output {arm.output_dir} collides with a B3 arm "
                "output directory."
            )

        cache_path = (output_dir / arm.cache_name).resolve()
        if cache_path.parent != output_dir:
            raise RuntimeError(
                f"Cache must live inside the arm's own output dir; got "
                f"{cache_path}."
            )


def e8_validate_task_set() -> list[str]:
    """Load T6 and fail closed unless it is exactly the six E8 task ids."""

    tasks = load_t6_tasks()
    ids = [task.id for task in tasks]
    if ids != list(T6_TASK_IDS):
        raise RuntimeError(f"T6 resolved to {ids}, expected {list(T6_TASK_IDS)}")
    return ids
