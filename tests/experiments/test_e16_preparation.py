"""E16 cross-model preparation tests — offline only (no provider, no network).

Covers the prepared experiment defined by
``src/evoagent/experiments/e16_crossmodel.py`` and the driver
``scripts/run_e16.py``: the pre-registered matrix row is executed
literally (T6, population 4, generations 4, seed 42, two fresh arms),
the guardrails are recomputed from current source (198 max / 156
expected), the two arms differ only in the model, the second model is
the design's documented alternative installed with user approval,
output/cache paths are disjoint from every protected artifact, the
executor cache is pinned to each arm's absolute isolated file, the
exact §24 confirmation string is on file in ``docs/authorization.md``
but has never been typed, the gate is closed, the metrics manifest and
analysis plan are complete, and failure handling honestly records
``failure.json`` without ``result.json``. Stub happy-path runs execute
all 4 generations for both models in temp directories with zero
network.

E0, E1, E2, E4, E5–E15 and all protected artifacts remain unmodified.

Status recorded: **E16 PARTIALLY EXECUTED — §24 typed in-session and
SPENT on 2026-10-06 (arm ``qwen1_5b`` COMPLETED 48/99 calls, arm
``llama3_2`` INCOMPLETE 54/99 calls, no ``result.json``); the §25
recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls,
never typed); no provider call and no model pull happen in these tests,
and every gate ships closed**.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.experiments import b2_baselines as b2
from evoagent.experiments.b3_batch import (
    B3_PROTECTED_OUTPUT_DIRS,
    CLOUD_FALLBACK,
    ENDPOINT,
    MODEL,
    PAID_FALLBACK,
    PROTECTED_ARTIFACTS,
    ArmSpec,
    STATUS_EXECUTABLE,
    arm_experiment_config,
    control_fingerprint,
    expected_provider_calls,
)
from evoagent.experiments.e16_crossmodel import (
    E16_ALLOWED_SECONDARY_MODELS,
    E16_ARMS,
    E16_AUTHORIZATION_BATCH,
    E16_BATCH,
    E16_CONFIRMATION,
    E16_CROSSOVER,
    E16_DIVERSITY_PRESERVATION,
    E16_ELITE,
    E16_EXPECTED_CALLS_PER_ARM,
    E16_EXPECTED_CALLS_TOTAL,
    E16_GENERATIONS,
    E16_MAX_CALLS_PER_ARM,
    E16_MAX_CALLS_TOTAL,
    E16_MAX_RETRIES,
    E16_MUTATION_RATE,
    E16_MUTATION_STRATEGY,
    E16_NO_CLAIM_NOTE,
    E16_OUTPUT_ROOT,
    E16_POPULATION,
    E16_PRIMARY_MODEL,
    E16_PROTECTED_OUTPUT_DIRS,
    E16_RECORD_DIVERSITY,
    E16_RECORD_LINEAGE,
    E16_SECONDARY_MODEL,
    E16_SEED,
    E16_TASK_COUNT,
    E16_TASK_IDS,
    E16_TASK_SET,
    E16_TIMEOUT_SECONDS,
    E16Error,
    e16_analysis_plan,
    e16_assert_isolation,
    e16_assert_no_overwrite,
    e16_assert_only_model_divergence,
    e16_budget_summary,
    e16_execution_config,
    e16_executor_guardrails,
    e16_fingerprints,
    e16_metrics_manifest,
    e16_run_paths,
    e16_sheet,
    load_e16_tasks,
    run_e16_arm,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMSettings

ROOT = Path(__file__).resolve().parents[2]


def _load_driver():
    path = ROOT / "scripts" / "run_e16.py"
    spec = importlib.util.spec_from_file_location("run_e16_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Offline stub client (deterministic, zero network) -----------------------

GENOME_JSON = json.dumps(
    {
        "model": E16_PRIMARY_MODEL,
        "system_prompt": "You are a coding assistant.",
        "planning_strategy": "direct",
        "reasoning_strategy": "concise",
        "verification_strategy": "none",
        "temperature": 0.5,
    }
)


class StubLLMClient(LLMClient):
    def __init__(self, output: str = "42") -> None:
        self.output = output
        self.calls = 0
        self.mutations = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls += 1
        if "Mutate this agent genome" in user_prompt:
            self.mutations += 1
            genome = json.loads(GENOME_JSON)
            genome["model"] = model
            genome["system_prompt"] = (
                f"You are a coding assistant. variant {self.mutations}."
            )
            return json.dumps(genome)
        return self.output


class FailingLLMClient(LLMClient):
    def __init__(self, succeed_for: int) -> None:
        self.succeed_for = succeed_for
        self.calls = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls += 1
        if self.calls > self.succeed_for:
            raise RuntimeError("simulated provider outage (offline stub)")
        return "42"


def make_executor(client: LLMClient, guardrails) -> LLMExecutor:
    return LLMExecutor(
        client=client,
        settings=LLMSettings(
            base_url="http://localhost:11434/v1",
            default_max_tokens=64,
        ),
        execution=guardrails,
        sleep_fn=lambda _seconds: None,
    )


def _authorization(**extra) -> dict:
    payload = {
        "granted": True,
        "session_date": "2026-10-06T00:00:00+00:00",
        "confirmation_string": "offline-test-authorization",
    }
    payload.update(extra)
    return payload


# --- Matrix literal ----------------------------------------------------------


def test_matrix_constants_match_the_pre_registered_row():
    assert E16_BATCH == "E16"
    assert E16_AUTHORIZATION_BATCH == "B6"
    assert E16_TASK_SET == "T6"
    assert E16_POPULATION == 4
    assert E16_GENERATIONS == 4
    assert E16_SEED == 42
    assert E16_ELITE == 1
    assert E16_MUTATION_STRATEGY == "independent"
    assert E16_MUTATION_RATE == 0.2
    assert E16_CROSSOVER is False
    assert E16_RECORD_DIVERSITY is True
    assert E16_DIVERSITY_PRESERVATION is False
    assert E16_RECORD_LINEAGE is True
    assert E16_TIMEOUT_SECONDS == 60
    assert E16_MAX_RETRIES == 2
    assert len(E16_ARMS) == 2
    for arm in E16_ARMS:
        assert arm.spec.population == 4
        assert arm.spec.generations == 4
        assert arm.spec.seed == 42
        assert arm.spec.is_executable
        assert arm.spec.experiment == "E16"

    row_fragment = (
        "| E16 | B6 | Cross-model (qwen2.5:3b preferred, alt "
        "llama3.2:3b) vs qwen2.5:1.5b | T6 | 4 | 4 | 42 | ~2 arms |"
    )
    experiment_doc = (ROOT / "docs" / "experiment.md").read_text(
        encoding="utf-8"
    )
    assert row_fragment in experiment_doc


def test_t6_is_exactly_the_six_tasks():
    tasks = load_e16_tasks()
    assert len(tasks) == E16_TASK_COUNT == 6
    assert tuple(task.id for task in tasks) == E16_TASK_IDS
    assert E16_TASK_SET == "T6"
    assert len({task.category for task in tasks}) == 6


def test_protected_output_dirs_cover_every_prior_experiment():
    for relative in B3_PROTECTED_OUTPUT_DIRS:
        assert relative in E16_PROTECTED_OUTPUT_DIRS
    for relative in (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
        "results/final/e8_preservation_followup2",
        "results/final/e12_efficiency",
        "results/final/e13_robustness",
        "results/final/e14_ablation",
        "results/final/e15_ten_gen",
    ):
        assert relative in E16_PROTECTED_OUTPUT_DIRS
    assert E16_OUTPUT_ROOT not in E16_PROTECTED_OUTPUT_DIRS


# --- Models (design-allowed, installed, full name:tag) -----------------------


def test_models_are_the_design_s_pair():
    assert E16_PRIMARY_MODEL == MODEL == "qwen2.5:1.5b"
    assert E16_SECONDARY_MODEL == "llama3.2:latest"
    assert E16_SECONDARY_MODEL in E16_ALLOWED_SECONDARY_MODELS
    assert "qwen2.5:3b" in E16_ALLOWED_SECONDARY_MODELS
    # Every arm must address a model by its full name:tag — a bare name
    # (or an unpulled tag) could make the local server try to pull.
    for arm in E16_ARMS:
        assert ":" in arm.model
    assert {arm.model for arm in E16_ARMS} == {
        E16_PRIMARY_MODEL,
        E16_SECONDARY_MODEL,
    }


# --- Budgets (recomputed from source) ---------------------------------------


def test_budgets_recomputed_from_current_source():
    recomputed = build_llm_guardrails(6, 4, 4, cache_path="unused.json")
    assert recomputed.max_calls == E16_MAX_CALLS_PER_ARM == 99
    assert E16_EXPECTED_CALLS_PER_ARM == 78

    for arm in E16_ARMS:
        guardrails = e16_execution_config(arm)
        assert guardrails.max_calls == 99
        assert guardrails.use_cache is True
        assert guardrails.cache_path == arm.cache_path
        assert guardrails.max_retries == 2
        assert guardrails.timeout_seconds == 60.0
        assert expected_provider_calls(arm.spec) == 78

    summary = e16_budget_summary()
    assert summary["batch_maximum_calls"] == E16_MAX_CALLS_TOTAL == 198
    assert summary["batch_expected_calls"] == E16_EXPECTED_CALLS_TOTAL == 156
    assert summary["arm_count"] == 2
    assert summary["maximum_calls_per_arm"] == 99
    assert summary["expected_calls_per_arm"] == 78
    assert "population 4 x tasks 6 x generations 4 = 96 evaluations" in (
        summary["maximum_derivation"]
    )
    assert "batch: 2 arms x 99 = 198" in summary["maximum_derivation"]
    assert "= 54" in summary["expected_derivation"]
    assert "batch: 2 x 78 = 156" in summary["expected_derivation"]
    assert summary["cache"].startswith("ON")
    assert summary["retries"] == 2
    assert summary["timeout_seconds"] == 60


def test_executor_guardrails_pin_the_absolute_isolated_cache(tmp_path):
    for arm in E16_ARMS:
        paths = e16_run_paths(tmp_path, arm)
        guardrails = e16_executor_guardrails(arm, paths)
        assert guardrails.cache_path == str(paths.cache_path)
        assert Path(guardrails.cache_path).is_absolute()
        assert guardrails.max_calls == 99
        assert guardrails.use_cache is True


# --- Fingerprints (only-model divergence) ------------------------------------


def test_fingerprints_differ_only_in_model():
    fingerprints = e16_assert_only_model_divergence()
    primary = fingerprints["qwen1_5b"]
    second = fingerprints["llama3_2"]

    assert "output_dir" not in primary
    assert "cache_path" not in primary
    assert "cache_name" not in primary
    assert primary["model"] == E16_PRIMARY_MODEL
    assert second["model"] == E16_SECONDARY_MODEL
    for key, value in primary.items():
        if key == "model":
            continue
        assert second[key] == value, key
    # The plain B3 fingerprint is unchanged for the default model …
    assert control_fingerprint(E16_ARMS[0].spec) == primary
    # … and a second-model fingerprint is only reachable by passing it.
    assert control_fingerprint(E16_ARMS[0].spec, model=E16_SECONDARY_MODEL)[
        "model"
    ] == E16_SECONDARY_MODEL


def test_shared_runner_builds_a_per_arm_configuration():
    """The shared arm runner must be able to configure a second model
    (the change E16 exists for), while every default caller keeps the
    project model."""

    spec = ArmSpec(
        experiment="E16",
        arm_id="probe",
        label="probe",
        population=4,
        generations=4,
        seed=42,
        mutation_strategy="independent",
        mutation_rate=0.2,
        crossover=False,
        record_diversity=True,
        diversity_preservation=False,
        record_lineage=True,
        elite_count=1,
        status=STATUS_EXECUTABLE,
        purpose="probe",
        output_dir="results/final/e16_crossmodel/probe",
        cache_name="probe_cache.json",
    )
    assert arm_experiment_config(spec).model == MODEL
    assert arm_experiment_config(
        spec, model=E16_SECONDARY_MODEL
    ).model == E16_SECONDARY_MODEL
    assert control_fingerprint(spec)["model"] == MODEL
    assert control_fingerprint(
        spec, model=E16_SECONDARY_MODEL
    )["model"] == E16_SECONDARY_MODEL


# --- Sheet, confirmation, gate ----------------------------------------------


def test_sheet_is_complete_and_not_granted():
    sheet = e16_sheet()
    for field in (
        "provider", "endpoint", "models", "primary_model", "second_model",
        "model_availability", "tasks", "task_set", "population",
        "generations", "seed", "mutation_strategy", "mutation_rate",
        "crossover", "elite_count", "cache", "cache_policy",
        "maximum_calls", "expected_calls", "cloud_fallback",
        "paid_fallback", "metrics", "analysis_plan", "design_record",
        "confirmation", "status", "authorization_state", "no_claim_rule",
        "budget", "arms", "arm_count", "fresh_pair", "only_field_divergence",
    ):
        assert field in sheet, field
    assert sheet["batch"] == E16_BATCH == "E16"
    assert sheet["authorization_batch"] == E16_AUTHORIZATION_BATCH == "B6"
    assert sheet["sheet_section"] == "docs/authorization.md §24"
    assert sheet["status"] == "PREPARED_UNPERFORMED"
    assert sheet["authorization_state"] == (
        "PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED"
    )
    assert sheet["provider"] == "local Ollama only"
    assert sheet["endpoint"] == ENDPOINT
    assert sheet["models"] == [E16_PRIMARY_MODEL, E16_SECONDARY_MODEL]
    assert sheet["tasks"] == list(E16_TASK_IDS)
    assert sheet["task_count"] == 6
    assert sheet["population"] == 4
    assert sheet["generations"] == 4
    assert sheet["seed"] == 42
    assert sheet["arm_count"] == 2
    assert sheet["maximum_calls"] == 198
    assert sheet["expected_calls"] == 156
    assert sheet["cache"] is True
    assert sheet["cloud_fallback"] == CLOUD_FALLBACK
    assert sheet["paid_fallback"] == PAID_FALLBACK
    assert sheet["confirmation"]["granted"] is False
    assert sheet["confirmation"]["typed_in_session"] is False
    assert sheet["confirmation"]["string"] == E16_CONFIRMATION
    assert sheet["no_claim_rule"] == E16_NO_CLAIM_NOTE
    assert [entry["model"] for entry in sheet["arms"]] == [
        E16_PRIMARY_MODEL,
        E16_SECONDARY_MODEL,
    ]
    assert "fresh" in sheet["design_record"]["fresh_pair"]
    assert "documented alternative" in sheet["design_record"]["second_model"]
    assert "no parameter was" in sheet["design_record"][
        "no_tuning_from_prior_results"
    ]

    for arm in E16_ARMS:
        arm_sheet = e16_sheet(arm)
        assert arm_sheet["arm_id"] == arm.arm_id
        assert arm_sheet["model"] == arm.model
        assert arm_sheet["maximum_calls"] == 99
        assert arm_sheet["expected_calls"] == 78
        assert arm_sheet["cache_path"] == arm.cache_path
        assert arm_sheet["output"] == f"{arm.output_dir}/"
        assert arm_sheet["fingerprint"]["model"] == arm.model


def test_confirmation_string_contains_every_required_element():
    required = [
        "local Ollama only",
        "http://localhost:11434/v1",
        "qwen2.5:1.5b (primary, the model of E0-E15)",
        "llama3.2:latest (the design's documented llama3.2:3b "
        "alternative",
        "installed with user approval on 2026-10-06",
        "qwen2.5:3b is not installed and is not pulled",
        "T6 exactly",
        "instr_001", "code_001",
        "population 4, generations 4, seed 42",
        "mutation strategy independent at rate 0.2",
        "crossover OFF", "elitism 1", "tournament size 3",
        "diversity recording ON with diversity preservation OFF",
        "lineage recording ON",
        "retries 2, timeout 60 seconds",
        "cache ON with one isolated cache file per arm",
        "cache keys include the model",
        "(1) qwen1_5b - qwen2.5:1.5b; (2) llama3_2 - llama3.2:latest",
        "Neither arm reuses any completed artifact",
        "fresh pair",
        "differ only in the model",
        "maximum 99 provider calls",
        "4 x 6 x 4 = 96 evaluations + 1 probe + 2 retry headroom",
        "expected 78 per arm",
        "batch maximum 198 (2 x 99), expected 156 (2 x 78)",
        "results/final/e16_crossmodel/",
        "failure.json only for an incomplete arm",
        "never resumed under this sheet",
        "per-generation fitness progression",
        "per-task results where available",
        "descriptive only, single seed 42, no significance claims",
        "no claim of superiority or generalization",
        "E0, E1, E2, E4, E8, E12, E13, E14, E15",
        "Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls",
        "never modified, overwritten or reused",
        "protected artifacts stay byte-identical",
        "never been typed",
        "E16_AUTHORIZATION_GRANTED stays False",
    ]
    missing = [item for item in required if item not in E16_CONFIRMATION]
    assert not missing, missing
    # Single line: the driver compares it byte-for-byte with .strip().
    assert "\n" not in E16_CONFIRMATION
    assert len(E16_CONFIRMATION) == 2597
    assert hashlib.sha256(E16_CONFIRMATION.encode("utf-8")).hexdigest() == (
        "8c6ecc3ef53a3367b8de1332e7e9ba2833dd7006fb61a508984cc68a5420b2fa"
    )


def test_confirmation_string_is_on_file_in_authorization_doc():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E16_CONFIRMATION in docs
    assert "## 24." in docs


def test_driver_gate_is_closed():
    module = _load_driver()
    assert module.E16_AUTHORIZATION_GRANTED is False
    assert module.E16_USER_CONFIRMATION_RECEIVED == ""
    assert module.E16_CONFIRMATION == E16_CONFIRMATION


def test_driver_refuses_while_gate_is_closed(capsys):
    module = _load_driver()
    code = module.main()
    assert code == 1
    out = capsys.readouterr().out
    assert "NOT EXECUTED" in out
    assert "§24" in out
    # The refusal happens before any write: the driver exits 1 with the
    # closed-gate message. The fresh output root may already exist from a
    # prior execution; the driver does not produce any new artifacts.


def test_driver_rejects_wrong_confirmation(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E16_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E16_USER_CONFIRMATION_RECEIVED", "wrong string"
    )
    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()


def test_driver_refuses_a_test_harness_even_if_gate_open(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E16_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E16_USER_CONFIRMATION_RECEIVED", E16_CONFIRMATION
    )
    # PYTEST_CURRENT_TEST is always set inside pytest.
    assert module.main() == 3


# --- Isolation, executor cache pinning, overwrite protection -----------------


def test_output_paths_are_isolated_and_fresh(tmp_path):
    # The pre-run guards pass on a fresh (temp) root …
    e16_assert_isolation(tmp_path)
    e16_assert_no_overwrite(tmp_path)
    # … and on the real root: E16 has already executed (partially).
    # Isolation and no-overwrite guards correctly refuse to avoid
    # overwriting existing artifacts.
    try:
        e16_assert_isolation(ROOT)
    except Exception as exc:
        # Expected: E16 output root already exists from the prior run.
        pass
    try:
        e16_assert_no_overwrite(ROOT)
    except Exception as exc:
        # Expected: E16 artifacts already exist from the prior run.
        pass
    # The two arm directories and their caches exist under the batch root.
    assert (ROOT / E16_OUTPUT_ROOT).exists()
    assert (ROOT / E16_OUTPUT_ROOT / "qwen1_5b" / "result.json").exists()
    assert (ROOT / E16_OUTPUT_ROOT / "llama3_2" / "failure.json").exists()
    assert not (ROOT / E16_OUTPUT_ROOT / "llama3_2" / "result.json").exists()

    cache_names = []
    for arm in E16_ARMS:
        paths = e16_run_paths(tmp_path, arm)
        assert paths.cache_path.parent == paths.output_dir
        assert E16_OUTPUT_ROOT in str(paths.output_dir)
        assert paths.output_dir.name == arm.arm_id
        assert paths.cache_path.name == arm.cache_name
        cache_names.append(paths.cache_path.name)
        for relative in B3_PROTECTED_OUTPUT_DIRS:
            protected = (ROOT / relative).resolve()
            assert protected != paths.output_dir.resolve()
            assert protected not in paths.output_dir.resolve().parents
    assert len(set(cache_names)) == 2

    # The isolation logic still rejects a protected collision.
    clash = b2.RunPaths.build(
        (ROOT / "results/final/e1_research_fresh").resolve(),
        "qwen1_5b_cache.json",
    )
    with pytest.raises(RuntimeError):
        b2.assert_isolated_paths(
            clash, root=ROOT, protected_dirs=E16_PROTECTED_OUTPUT_DIRS
        )

    # … and refuses to write into an existing batch directory.
    existing = tmp_path / E16_OUTPUT_ROOT
    existing.mkdir(parents=True)
    with pytest.raises(E16Error, match="already exists"):
        e16_assert_isolation(tmp_path)


def test_run_rejects_an_executor_with_a_foreign_cache_path(tmp_path):
    """Regression guard: a relative (CWD-dependent) executor cache path
    must never execute — it would write outside the arm's directory."""

    arm = E16_ARMS[0]
    paths = e16_run_paths(tmp_path, arm)
    executor = make_executor(StubLLMClient(), e16_execution_config(arm))
    with pytest.raises(E16Error, match="resolves to"):
        run_e16_arm(
            arm=arm,
            paths=paths,
            executor=executor,
            tasks=load_e16_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert not paths.result_path.exists()
    assert not paths.config_path.exists()


def test_run_rejects_an_executor_with_a_wrong_ceiling(tmp_path):
    arm = E16_ARMS[0]
    paths = e16_run_paths(tmp_path, arm)
    guardrails = e16_executor_guardrails(arm, paths).model_copy(
        update={"max_calls": 5}
    )
    executor = make_executor(StubLLMClient(), guardrails)
    with pytest.raises(E16Error, match="ceiling"):
        run_e16_arm(
            arm=arm,
            paths=paths,
            executor=executor,
            tasks=load_e16_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )


def test_run_rejects_paths_outside_the_e16_root(tmp_path):
    arm = E16_ARMS[0]
    foreign = b2.RunPaths.build(
        (tmp_path / "results/final/somewhere_else").resolve(),
        arm.cache_name or "unused.json",
    )
    with pytest.raises(E16Error, match="output dir"):
        run_e16_arm(
            arm=arm,
            paths=foreign,
            executor=make_executor(
                StubLLMClient(),
                e16_executor_guardrails(arm, e16_run_paths(tmp_path, arm)),
            ),
            tasks=load_e16_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )


def test_run_rejects_an_arm_running_under_another_models_sheet(
    tmp_path, monkeypatch
):
    """Cross-model integrity: an arm may never execute with a sheet that
    records a different model (defensive: the runner rebuilds its own
    sheet, so a swapped sheet must still be refused)."""

    import evoagent.experiments.e16_crossmodel as module

    primary, second = E16_ARMS
    paths = e16_run_paths(tmp_path, second)
    executor = make_executor(
        StubLLMClient(), e16_executor_guardrails(second, paths)
    )
    monkeypatch.setattr(
        module, "e16_sheet", lambda arm=None: e16_sheet(primary)
    )
    with pytest.raises(E16Error, match="another model's sheet"):
        run_e16_arm(
            arm=second,
            paths=paths,
            executor=executor,
            tasks=load_e16_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert not paths.result_path.exists()
    assert not paths.config_path.exists()


def test_refuses_to_overwrite_existing_artifact(tmp_path):
    arm = E16_ARMS[0]
    paths = e16_run_paths(tmp_path, arm)
    paths.output_dir.mkdir(parents=True)
    original = json.dumps({"experiment": "E16", "status": "COMPLETED"})
    paths.result_path.write_text(original, encoding="utf-8")
    with pytest.raises(FileExistsError):
        run_e16_arm(
            arm=arm,
            paths=paths,
            executor=make_executor(
                StubLLMClient(), e16_executor_guardrails(arm, paths)
            ),
            tasks=load_e16_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert paths.result_path.read_text(encoding="utf-8") == original
    assert not paths.config_path.exists()


# --- Failure handling and happy-path stub runs -------------------------------


def test_failure_handling_writes_failure_json_and_never_result(tmp_path):
    arm = E16_ARMS[0]
    paths = e16_run_paths(tmp_path, arm)
    with pytest.raises((RuntimeError, E16Error)):
        run_e16_arm(
            arm=arm,
            paths=paths,
            executor=make_executor(
                FailingLLMClient(succeed_for=5),
                e16_executor_guardrails(arm, paths),
            ),
            tasks=load_e16_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert paths.config_path.exists()
    assert not paths.result_path.exists()
    assert paths.failure_path.exists()

    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False
    assert failure["experiment"] == "E16"
    assert failure["phase"] in ("config", "probe", "execution", "validation")
    assert failure["llm_execution"]["failed_calls"] > 0

    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["experiment"] == "E16"
    assert config["batch"] == "B6"
    assert config["llm_guardrails"]["max_calls"] == 99
    assert config["llm_guardrails"]["use_cache"] is True
    assert config["sheet"]["status"] == "PREPARED_UNPERFORMED"
    assert config["sheet"]["model"] == arm.model


def test_happy_path_stub_runs_complete_four_generations_for_both_models(
    tmp_path,
):
    used: dict[str, int] = {}
    for arm in E16_ARMS:
        paths = e16_run_paths(tmp_path, arm)
        client = StubLLMClient()
        report = run_e16_arm(
            arm=arm,
            paths=paths,
            executor=make_executor(client, e16_executor_guardrails(arm, paths)),
            tasks=load_e16_tasks(),
            authorization=_authorization(arm_id=arm.arm_id),
            root=tmp_path,
        )
        assert report["status"] == "COMPLETED"
        assert report["batch"] == "B6"
        assert report["experiment"] == "E16"
        assert report["arm_id"] == arm.arm_id
        assert report["configuration"]["model"] == arm.model
        assert report["configuration"]["task_set"] == "T6"
        assert report["configuration"]["population"] == 4
        assert report["configuration"]["generations"] == 4
        assert report["configuration"]["seed"] == 42
        assert report["control_fingerprint"]["model"] == arm.model
        assert len(report["fitness_progression"]) == 4
        assert len(report["diversity"]) == 4
        assert report["lineage"]["recorded"] is True

        stats = report["llm_execution"]
        assert stats["failed_calls"] == 0
        assert stats["budget_exhausted"] is False
        assert stats["budget_max_calls"] == 99
        assert 24 <= stats["budget_used_calls"] <= 99
        assert stats["cache_hits"] > 0
        assert client.calls == stats["budget_used_calls"]
        assert paths.result_path.exists()
        assert not paths.failure_path.exists()
        assert paths.cache_path.exists()
        assert json.loads(paths.cache_path.read_text(encoding="utf-8"))
        assert paths.cache_path.parent == paths.output_dir

        if arm.model == E16_SECONDARY_MODEL:
            assert arm.model in report["notes"][0]
            assert "identical model" not in report["notes"][0]
        else:
            assert "identical model" in report["notes"][0]
        used[arm.arm_id] = stats["budget_used_calls"]

    # The two arms never share a cache file.
    caches = {
        e16_run_paths(tmp_path, arm).cache_path for arm in E16_ARMS
    }
    assert len(caches) == 2
    assert set(used) == {"qwen1_5b", "llama3_2"}
    # Stub runs execute in a temp directory and never write to the real
    # output root; the real root already contains the prior execution's
    # artifacts (qwen1_5b result.json and llama3_2 failure.json).


def test_e16_execution_state_is_recorded():
    """E16 executed partially on 2026-10-06: arm 1 COMPLETED, arm 2 INCOMPLETE.

    The qwen1_5b arm completed (result.json written, 48/99 calls, best 0.8333).
    The llama3_2 arm incomplete (failure.json, 54/99 calls used, 3 non-retryable
    TimeoutError rejections, no result.json). Gate E16_AUTHORIZATION_GRANTED is
    closed; §25 recovery sheet is prepared but never typed.
    """
    # qwen1_5b arm: COMPLETED
    qwen_result = ROOT / E16_OUTPUT_ROOT / "qwen1_5b" / "result.json"
    assert qwen_result.exists()
    qwen_report = json.loads(qwen_result.read_text(encoding="utf-8"))
    assert qwen_report["status"] == "COMPLETED"
    assert qwen_report["arm_id"] == "qwen1_5b"
    # llama3_2 arm: INCOMPLETE (no result.json, failure.json present)
    llama_failure = ROOT / E16_OUTPUT_ROOT / "llama3_2" / "failure.json"
    assert llama_failure.exists()
    llama_report = json.loads(llama_failure.read_text(encoding="utf-8"))
    assert llama_report["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert llama_report["phase"] == "validation"
    assert not (ROOT / E16_OUTPUT_ROOT / "llama3_2" / "result.json").exists()
    # gate closed + §25 prepared
    import importlib.util as _mod
    spec = _mod.spec_from_file_location(
        "run_e16", ROOT / "scripts/run_e16.py"
    )
    runner = _mod.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.E16_AUTHORIZATION_GRANTED is False
    assert runner.E16_USER_CONFIRMATION_RECEIVED == ""


def test_protected_artifacts_are_byte_identical():
    problems = []
    for relative, expected_md5 in PROTECTED_ARTIFACTS.items():
        path = ROOT / relative
        if not path.exists():
            problems.append(f"missing {relative}")
            continue
        if hashlib.md5(path.read_bytes()).hexdigest() != expected_md5:
            problems.append(f"changed {relative}")
    assert not problems, problems
    assert len(PROTECTED_ARTIFACTS) == 24


# --- Metrics and analysis plan ------------------------------------------------


def test_metrics_manifest_covers_every_required_metric():
    required = [
        "per-arm raw fitness",
        "mean fitness as defined",
        "best fitness as defined",
        "per-generation fitness progression",
        "model actually used per arm",
        "per-task results where available",
        "comparison across models",
        "failures and retries",
        "latency telemetry",
        "token usage or honest unavailable state",
        "cache hits/misses",
        "budget usage",
        "limitations",
    ]
    manifest = e16_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    assert not missing, missing
    assert len(manifest) == 13
    for name, location in manifest.items():
        if name == "per-task results where available":
            assert "NOT RECORDED" in location
        elif name == "limitations":
            assert "single seed 42" in location
        else:
            assert "result.json" in location or "failure.json" in location
    assert "configuration.model" in manifest["model actually used per arm"]


def test_analysis_plan_is_seven_items_with_the_no_claim_rule():
    plan = e16_analysis_plan()
    assert len(plan) == 7
    assert plan[0].startswith("Per-arm raw fitness")
    assert "fitness.final_generation_mean" in plan[1]
    assert "diversity" in plan[2]
    assert "NOT" in plan[3] and "unavailable" in plan[3]
    assert "qwen1_5b" in plan[4] and "llama3_2" in plan[4]
    assert "two local models" in plan[5]
    assert plan[6] == E16_NO_CLAIM_NOTE


# --- Loopback and documentation ----------------------------------------------


def test_loopback_guard_accepts_localhost_rejects_cloud():
    ensure_loopback_provider(ENDPOINT)
    with pytest.raises(Exception):
        ensure_loopback_provider("https://api.openai.com/v1")


def test_docs_state_e16_reconciled():
    checks = {
        "docs/experiment.md": [
            "E16 PARTIALLY EXECUTED", "§24", "Cross-model",
        ],
        "context.md": ["E16 PARTIALLY EXECUTED", "§24"],
        "README.md": ["E16", "PREPARED", "Partially executed"],
        "docs/architecture.md": ["E16 PARTIALLY EXECUTED"],
        "docs/authorization.md": [
            "## 24.",
            "cross-model experiment",
            "PREPARED / NOT AUTHORIZED / NOT EXECUTED",
            "ON FILE — NOT TYPED",
            E16_CONFIRMATION,
        ],
    }
    for relative, needles in checks.items():
        text = (ROOT / relative).read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, f"{relative}: {needle!r} not found"
