"""E8 follow-up 2 preparation: diversity preservation OFF vs ON — PREPARED / UNPERFORMED.

This module defines a second replication follow-up to the original E8 experiment
(§17, 2026-09-28) using seed 44 to assess whether the
diversity-preservation mechanism triggers under the same configuration.

The original E8 experiment (seed 42) completed with diversity = 0.75 in
generations 1–2, which did not cross the 0.5 threshold. The first follow-up
(seed 43) was prepared but remains unperformed. This second follow-up
uses seed 44 — a legitimate replication seed — to observe whether
stochastic variation in the evolutionary dynamics produces a triggering
event (diversity < 0.5).

Status: **PREPARED / UNPERFORMED**. Nothing here executes anything: no
provider calls, no model pulls, no writes under ``results/``. The exact
authorization string is on file but has never been typed in a session;
the driver gate stays closed. Research question **RQ-S4** and
experiment **EXP-D** remain **incomplete** pending actual triggering
evidence.

**Important**: This follow-up does NOT modify or overwrite the original
E8 results (``results/final/e8_preservation/control_off/`` and
``treatment_on/``). Those remain valid evidence of a non-triggering
condition. It also does not touch the first follow-up (seed 43) paths.
"""

from __future__ import annotations

from pathlib import Path

from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3_PROTECTED_OUTPUT_DIRS,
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

E8_FOLLOWUP2_BATCH = "E8_FOLLOWUP2"

# --- Research framing -------------------------------------------------------
E8_FOLLOWUP2_RESEARCH_QUESTION = (
    "RQ-S4: Does preserving population diversity improve evolutionary search?"
)
E8_FOLLOWUP2_EXPERIMENT_PURPOSE = (
    "EXP-D second follow-up: Diversity — does diversity affect convergence? "
    "(diversity preservation OFF vs ON, seed 44 replication of E8, "
    "descriptive only)"
)

# --- Fresh, isolated paths (no historical artifact is written or read) ------
E8_FOLLOWUP2_CONTROL_ID = "e8_followup2_ctrl_off"
E8_FOLLOWUP2_TREATMENT_ID = "e8_followup2_treat_on"

E8_FOLLOWUP2_CONTROL_DIR = "results/final/e8_preservation_followup2/control_off"
E8_FOLLOWUP2_TREATMENT_DIR = "results/final/e8_preservation_followup2/treatment_on"
E8_FOLLOWUP2_CONTROL_CACHE_NAME = "e8_followup2_control_off_cache.json"
E8_FOLLOWUP2_TREATMENT_CACHE_NAME = "e8_followup2_treatment_on_cache.json"
E8_FOLLOWUP2_OUTPUT_DIRS: tuple[str, ...] = (
    E8_FOLLOWUP2_CONTROL_DIR,
    E8_FOLLOWUP2_TREATMENT_DIR,
)
E8_FOLLOWUP2_CACHE_NAMES: tuple[str, ...] = (
    E8_FOLLOWUP2_CONTROL_CACHE_NAME,
    E8_FOLLOWUP2_TREATMENT_CACHE_NAME,
)

# Replication seed (different from original E8 seed 42 and first follow-up seed 43)
E8_FOLLOWUP2_SEED = 44


def _e8_followup2_arm(
    arm_id: str,
    label: str,
    purpose: str,
    output_dir: str,
    cache_name: str,
    **overrides,
) -> ArmSpec:
    return ArmSpec(
        experiment=E8_FOLLOWUP2_BATCH,
        arm_id=arm_id,
        label=label,
        status=STATUS_EXECUTABLE,
        purpose=purpose,
        output_dir=output_dir,
        cache_name=cache_name,
        **_control_fields(
            seed=E8_FOLLOWUP2_SEED,
            **overrides,
        ),
    )


E8_FOLLOWUP2_CONTROL_ARM = _e8_followup2_arm(
    E8_FOLLOWUP2_CONTROL_ID,
    "diversity preservation OFF (follow-up 2 control, seed 44)",
    (
        "E8 follow-up 2 control arm: RQ-S4/EXP-D second replication — diversity "
        "preservation OFF, fresh run, seed 44, nothing reused from E8, E8_FOLLOWUP or B3/E5"
    ),
    E8_FOLLOWUP2_CONTROL_DIR,
    E8_FOLLOWUP2_CONTROL_CACHE_NAME,
)

E8_FOLLOWUP2_TREATMENT_ARM = _e8_followup2_arm(
    E8_FOLLOWUP2_TREATMENT_ID,
    "diversity preservation ON (follow-up 2 treatment, seed 44)",
    (
        "E8 follow-up 2 treatment arm: diversity preservation ON "
        f"(threshold={E8_DIVERSITY_THRESHOLD}, "
        f"immigrant_rate={E8_IMMIGRANT_RATE}); second replication of E8 with "
        "seed 44; the only intended variable against the control"
    ),
    E8_FOLLOWUP2_TREATMENT_DIR,
    E8_FOLLOWUP2_TREATMENT_CACHE_NAME,
    diversity_preservation=True,
    diversity_threshold=E8_DIVERSITY_THRESHOLD,
    immigrant_rate=E8_IMMIGRANT_RATE,
)

E8_FOLLOWUP2_ARMS: tuple[ArmSpec, ...] = (
    E8_FOLLOWUP2_CONTROL_ARM,
    E8_FOLLOWUP2_TREATMENT_ARM,
)
E8_FOLLOWUP2_ARMS_BY_ID: dict[str, ArmSpec] = {
    arm.arm_id: arm for arm in E8_FOLLOWUP2_ARMS
}


def get_e8_followup2_arm(arm_id: str) -> ArmSpec:
    try:
        return E8_FOLLOWUP2_ARMS_BY_ID[arm_id]
    except KeyError:
        raise KeyError(
            f"Unknown E8 follow-up 2 arm {arm_id!r}. Known E8 follow-up 2 arms: "
            + ", ".join(sorted(E8_FOLLOWUP2_ARMS_BY_ID))
        ) from None


# ---------------------------------------------------------------------------
# Guardrails — recomputed from current source
# ---------------------------------------------------------------------------

E8_FOLLOWUP2_MAX_CALLS_PER_ARM = 75
E8_FOLLOWUP2_EXPECTED_CALLS_PER_ARM = 60
E8_FOLLOWUP2_COMBINED_MAX_CALLS = 150
E8_FOLLOWUP2_COMBINED_EXPECTED_CALLS = 120

E8_FOLLOWUP2_MAX_CALLS_DERIVATION = (
    "population 4 x tasks 6 x generations 3 = 72 evaluations "
    "+ 1 probe allowance + 2 retry headroom = 75 (recomputed from "
    "runner_support.build_llm_guardrails)"
)
E8_FOLLOWUP2_EXPECTED_CALLS_DERIVATION = (
    "4 x 6 (generation 0) + (3 - 1) x (4 - 1) x 6 (non-elite slots; "
    "elites hit cache) = 24 + 36 = 60 (recomputed from "
    "b3_batch.expected_provider_calls; preservation immigrants replace "
    "non-elite slots, so they add no extra calls)"
)


def e8_followup2_guardrail_summary() -> dict:
    """Exact per-arm and combined budget, recomputed from current source."""

    per_arm: dict[str, dict] = {}
    for arm in E8_FOLLOWUP2_ARMS:
        guardrails = arm_guardrails(arm, arm.cache_path or "unused.json")
        expected = expected_provider_calls(arm)
        if guardrails.max_calls != E8_FOLLOWUP2_MAX_CALLS_PER_ARM:
            raise AssertionError(  # pragma: no cover - defensive
                f"{arm.arm_id} ceiling {guardrails.max_calls} != "
                f"documented {E8_FOLLOWUP2_MAX_CALLS_PER_ARM}"
            )
        if expected != E8_FOLLOWUP2_EXPECTED_CALLS_PER_ARM:
            raise AssertionError(  # pragma: no cover - defensive
                f"{arm.arm_id} expected {expected} != "
                f"documented {E8_FOLLOWUP2_EXPECTED_CALLS_PER_ARM}"
            )
        per_arm[arm.arm_id] = {
            "maximum_calls": guardrails.max_calls,
            "expected_calls": expected,
            "cache_path": arm.cache_path,
            "output_dir": arm.output_dir,
        }

    combined_max = sum(v["maximum_calls"] for v in per_arm.values())
    combined_expected = sum(v["expected_calls"] for v in per_arm.values())
    if combined_max != E8_FOLLOWUP2_COMBINED_MAX_CALLS:
        raise AssertionError(  # pragma: no cover - defensive
            f"combined ceiling {combined_max} != {E8_FOLLOWUP2_COMBINED_MAX_CALLS}"
        )
    if combined_expected != E8_FOLLOWUP2_COMBINED_EXPECTED_CALLS:
        raise AssertionError(  # pragma: no cover - defensive
            f"combined expected {combined_expected} != "
            f"{E8_FOLLOWUP2_COMBINED_EXPECTED_CALLS}"
        )

    return {
        "per_arm": per_arm,
        "combined_maximum_calls": combined_max,
        "combined_expected_calls": combined_expected,
        "maximum_calls_derivation": E8_FOLLOWUP2_MAX_CALLS_DERIVATION,
        "expected_calls_derivation": E8_FOLLOWUP2_EXPECTED_CALLS_DERIVATION,
        "charged": (
            "Each arm runs under its own ceiling; the combined figure is "
            "the worst case both arms can ever spend together."
        ),
    }


# ---------------------------------------------------------------------------
# Configurations and the "only intended variable" proof
# ---------------------------------------------------------------------------


def e8_followup2_configs() -> dict[str, ExperimentConfig]:
    """Validate both arms' ExperimentConfigs (offline, no provider)."""

    configs: dict[str, ExperimentConfig] = {}
    for arm in E8_FOLLOWUP2_ARMS:
        configs[arm.arm_id] = arm_experiment_config(
            arm, cache_path=arm.cache_path
        )
    return configs


def e8_followup2_control_differences() -> dict:
    """
    Prove the only intended variable is diversity preservation.

    Compares the two arms' 22-field control fingerprints and their full
    ``ExperimentConfig`` dumps; both must differ in exactly the fields
    listed here (and nothing else).
    """

    fingerprints = {
        arm.arm_id: control_fingerprint(arm) for arm in E8_FOLLOWUP2_ARMS
    }
    off_fp = fingerprints[E8_FOLLOWUP2_CONTROL_ID]
    on_fp = fingerprints[E8_FOLLOWUP2_TREATMENT_ID]
    fingerprint_diff = sorted(
        key
        for key in set(off_fp) | set(on_fp)
        if off_fp.get(key) != on_fp.get(key)
    )

    configs = e8_followup2_configs()
    off_cfg = configs[E8_FOLLOWUP2_CONTROL_ID].model_dump()
    on_cfg = configs[E8_FOLLOWUP2_TREATMENT_ID].model_dump()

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


def e8_followup2_metrics_manifest() -> dict[str, str]:
    """
    Every required metric and exactly where an E8 follow-up 2 run records it.

    All locations are produced by ``b3_batch.run_b3_arm`` (the crash-safe
    B3 runner, which the driver reuses with ``batch="E8_FOLLOWUP2"``); values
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

E8_FOLLOWUP2_CONFIRMATION = (
    "I authorize this exact E8 follow-up 2 batch (diversity preservation "
    "OFF vs ON, both arms fresh runs, seed 44 replication): Provider: "
    "local Ollama only; Endpoint: http://localhost:11434/v1; Model: "
    "qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, "
    "struct_001, ver_001, plan_001, code_001) from "
    "benchmarks/research_tasks.yaml; Shared defaults for both arms: "
    "population 4, generations 3, seed 44, tournament 3, elite count 1, "
    "mutation strategy independent at rate 0.2, crossover false, diversity "
    "recording true, lineage recording true, timeout 60 seconds, retries 2, "
    "cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, "
    "cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Two arms, each "
    "with its own isolated output directory and cache, and no historical B3, "
    "E5, E8, or E8_FOLLOWUP artifact used as a substitute: E8 follow-up 2 control diversity "
    "preservation OFF -> results/final/e8_preservation_followup2/control_off/ (cache "
    "results/final/e8_preservation_followup2/control_off/"
    "e8_followup2_control_off_cache.json), maximum 75, expected 60; E8 "
    "follow-up 2 treatment diversity preservation ON with diversity_threshold "
    "0.5 and immigrant_rate 0.25 -> "
    "results/final/e8_preservation_followup2/treatment_on/ (cache "
    "results/final/e8_preservation_followup2/treatment_on/"
    "e8_followup2_treatment_on_cache.json), maximum 75, expected 60. "
    "Combined enforced maximum for E8 follow-up 2: 150 provider calls "
    "(expected 120); no arm may exceed its own ceiling. Research question "
    "RQ-S4: Does preserving population diversity improve evolutionary search? "
    "Experiment purpose EXP-D: Diversity — does diversity affect "
    "convergence? The only intended variable between the arms is diversity "
    "preservation (OFF vs ON); model, benchmark, tasks, seed, population, "
    "generations, mutation, crossover, elite count, evaluator, fitness "
    "definition, timeout and retries are identical. No cloud or paid "
    "fallback is permitted. E0, E1, E2 and E4 results and caches are never "
    "reused, modified or overwritten; the original E8 results "
    "(results/final/e8_preservation/control_off/ and treatment_on/) are "
    "never reused, modified or overwritten; the first E8 follow-up (seed 43) "
    "results (results/final/e8_preservation_followup/control_off/ and "
    "treatment_on/) are never reused, modified or overwritten; the blocked B3 e8_arm_b arm is "
    "never used as a research result."
)


def e8_followup2_sheet() -> dict:
    """The complete prepared E8 follow-up 2 authorization sheet (never abbreviated)."""

    arm_sheets = []
    for arm in E8_FOLLOWUP2_ARMS:
        sheet = arm_sheet(arm)
        sheet["batch"] = E8_FOLLOWUP2_BATCH
        arm_sheets.append(sheet)

    differences = e8_followup2_control_differences()
    guardrails = e8_followup2_guardrail_summary()

    return {
        "batch": E8_FOLLOWUP2_BATCH,
        "status": "PREPARED_UNPERFORMED",
        "authorization_state": (
            "PREPARED — NOT GRANTED, NOT TYPED, NOT EXECUTED"
        ),
        "research_question": E8_FOLLOWUP2_RESEARCH_QUESTION,
        "experiment_purpose": E8_FOLLOWUP2_EXPERIMENT_PURPOSE,
        "provider": PROVIDER_POLICY,
        "endpoint": ENDPOINT,
        "model": MODEL,
        "benchmark_path": "benchmarks/research_tasks.yaml",
        "task_set": "T6",
        "tasks": list(T6_TASK_IDS),
        "task_count": TASK_COUNT,
        "shared_defaults": {
            "population": DEFAULT_POPULATION,
            "generations": DEFAULT_GENERATIONS,
            "seed": E8_FOLLOWUP2_SEED,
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
            "Both arms are fresh runs under this sheet. The original E8 "
            "results (results/final/e8_preservation/control_off/ and "
            "treatment_on/) are never used as a substitute, copied, "
            "modified or overwritten. The first E8 follow-up (seed 43) "
            "results (results/final/e8_preservation_followup/control_off/ and "
            "treatment_on/) are never used as a substitute, copied, "
            "modified or overwritten. The blocked B3 e8_arm_b artifact is "
            "never used as a research result."
        ),
        "metrics": e8_followup2_metrics_manifest(),
        "confirmation": {
            "string": E8_FOLLOWUP2_CONFIRMATION,
            "typed_in_session": False,
            "granted": False,
        },
    }


# ---------------------------------------------------------------------------
# Overwrite protection (preparation-time check)
# ---------------------------------------------------------------------------


def e8_followup2_assert_no_overwrite(root: Path, arm_id: str | None = None) -> None:
    """
    Fail closed unless the specified E8 follow-up 2 arm's output path is free
    and no completed artifact would be overwritten.

    If ``arm_id`` is provided, only that arm is checked. If omitted,
    both arms are checked (pre-flight use).
    """

    from evoagent.experiments.e8_experiment import get_e8_arm
    from evoagent.experiments.e8_followup import get_e8_followup_arm
    from evoagent.experiments import b2_baselines as b2

    problems: list[str] = []

    arms_to_check = (
        E8_FOLLOWUP2_ARMS if arm_id is None else (get_e8_followup2_arm(arm_id),)
    )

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
            "E8 follow-up 2 overwrite check failed: " + "; ".join(problems)
        )


def assert_e8_followup2_isolation(root: Path) -> None:
    """
    Fail closed unless both E8 follow-up 2 arms write only to their own
    directory, with their own uniquely named cache, outside every
    protected directory and outside every B3/E8/E8_FOLLOWUP arm's output directory.
    """

    from evoagent.experiments.b3_batch import (
        ALL_ARMS,
        B3_PROTECTED_OUTPUT_DIRS,
    )
    from evoagent.experiments.e8_experiment import E8_ARMS
    from evoagent.experiments.e8_followup import E8_FOLLOWUP_ARMS

    root_resolved = root.resolve()
    seen_dirs: set[Path] = set()
    seen_caches: set[str] = set()
    b3_outputs = {
        (root_resolved / arm.output_dir).resolve()
        for arm in ALL_ARMS
        if arm.output_dir
    }
    e8_outputs = {
        (root_resolved / arm.output_dir).resolve()
        for arm in E8_ARMS
        if arm.output_dir
    }
    e8_followup_outputs = {
        (root_resolved / arm.output_dir).resolve()
        for arm in E8_FOLLOWUP_ARMS
        if arm.output_dir
    }

    for arm in E8_FOLLOWUP2_ARMS:
        if not arm.output_dir or not arm.cache_name:
            raise RuntimeError(
                f"Executable E8 follow-up 2 arm {arm.arm_id} is missing "
                "output/cache."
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
                    f"E8 follow-up 2 output {output_dir} is inside the "
                    f"protected directory {protected}; refusing to run."
                )

        if output_dir in b3_outputs:
            raise RuntimeError(
                f"E8 follow-up 2 output {arm.output_dir} collides with a "
                "B3 arm output directory."
            )

        if output_dir in e8_outputs:
            raise RuntimeError(
                f"E8 follow-up 2 output {arm.output_dir} collides with an "
                "E8 arm output directory."
            )

        if output_dir in e8_followup_outputs:
            raise RuntimeError(
                f"E8 follow-up 2 output {arm.output_dir} collides with an "
                "E8 follow-up arm output directory."
            )

        cache_path = (output_dir / arm.cache_name).resolve()
        if cache_path.parent != output_dir:
            raise RuntimeError(
                f"Cache must live inside the arm's own output dir; got "
                f"{cache_path}."
            )


def e8_followup2_validate_task_set() -> list[str]:
    """Load T6 and fail closed unless it is exactly the six E8 task ids."""

    tasks = load_t6_tasks()
    ids = [task.id for task in tasks]
    if ids != list(T6_TASK_IDS):
        raise RuntimeError(f"T6 resolved to {ids}, expected {list(T6_TASK_IDS)}")
    return ids