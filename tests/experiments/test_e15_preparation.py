"""E15 10-generation preparation tests — offline only (no provider, no network).

Covers the prepared experiment defined by
``src/evoagent/experiments/e15_ten_gen.py`` and the driver
``scripts/run_e15.py``: the pre-registered matrix row is executed
literally (T6, population 4, generations 10, seed 42, single run), the
guardrails are recomputed from current source (243 max / 186 expected
with the "~187 / ~243" matrix estimate reconciled), output/cache paths
are disjoint from every protected artifact, the executor cache is
pinned to the run's absolute isolated file, the exact §21 confirmation
string is on file in ``docs/authorization.md``, the gate is closed, the
metrics manifest and analysis plan are complete, and failure handling
honestly records ``failure.json`` without ``result.json``. A stub
happy-path run executes all 10 generations in a temp directory with
zero network. Post-execution assertions cover the completed §21 run
(one ``result.json``, no ``failure.json``, receipt recorded, budget
honored).

E0, E1, E2, E4, E5–E14 and all protected artifacts remain unmodified.

Status recorded: **E15 EXECUTED / COMPLETED (§21, 2026-09-29;
84/243 calls, 0 failed); gate closed again, sheet spent**.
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
    control_fingerprint,
    expected_provider_calls,
)
from evoagent.experiments.e15_ten_gen import (
    E15_ARM,
    E15_AUTHORIZATION_BATCH,
    E15_BATCH,
    E15_CACHE_NAME,
    E15_CONFIRMATION,
    E15_CROSSOVER,
    E15_DIVERSITY_PRESERVATION,
    E15_ELITE,
    E15_EXPECTED_CALLS,
    E15_GENERATIONS,
    E15_MATRIX_ESTIMATE,
    E15_MAX_CALLS,
    E15_MAX_RETRIES,
    E15_MUTATION_RATE,
    E15_MUTATION_STRATEGY,
    E15_NO_CLAIM_NOTE,
    E15_OUTPUT_ROOT,
    E15_POPULATION,
    E15_PROTECTED_OUTPUT_DIRS,
    E15_RECORD_DIVERSITY,
    E15_RECORD_LINEAGE,
    E15_SEED,
    E15_TASK_COUNT,
    E15_TASK_IDS,
    E15_TASK_SET,
    E15_TIMEOUT_SECONDS,
    E15Error,
    e15_analysis_plan,
    e15_assert_isolation,
    e15_assert_no_overwrite,
    e15_budget_summary,
    e15_execution_config,
    e15_executor_guardrails,
    e15_fingerprint,
    e15_metrics_manifest,
    e15_run_paths,
    e15_sheet,
    load_e15_tasks,
    run_e15,
)
from evoagent.experiments.pilot import ensure_loopback_provider
from evoagent.experiments.runner_support import build_llm_guardrails
from evoagent.llm.client import LLMClient
from evoagent.llm.config import LLMSettings

ROOT = Path(__file__).resolve().parents[2]


def _load_driver():
    path = ROOT / "scripts" / "run_e15.py"
    spec = importlib.util.spec_from_file_location("run_e15_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Offline stub client (deterministic, zero network) -----------------------

GENOME_JSON = json.dumps(
    {
        "model": MODEL,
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
        "session_date": "2026-09-29T00:00:00+00:00",
        "confirmation_string": "offline-test-authorization",
    }
    payload.update(extra)
    return payload


# --- Matrix literal ----------------------------------------------------------


def test_matrix_constants_match_the_pre_registered_row():
    assert E15_BATCH == "E15"
    assert E15_AUTHORIZATION_BATCH == "B5"
    assert E15_TASK_SET == "T6"
    assert E15_POPULATION == 4
    assert E15_GENERATIONS == 10
    assert E15_SEED == 42
    assert E15_ELITE == 1
    assert E15_MUTATION_STRATEGY == "independent"
    assert E15_MUTATION_RATE == 0.2
    assert E15_CROSSOVER is False
    assert E15_RECORD_DIVERSITY is True
    assert E15_DIVERSITY_PRESERVATION is False
    assert E15_RECORD_LINEAGE is True
    assert E15_TIMEOUT_SECONDS == 60
    assert E15_MAX_RETRIES == 2
    assert E15_ARM.population == 4
    assert E15_ARM.generations == 10
    assert E15_ARM.seed == 42
    assert E15_ARM.is_executable
    assert E15_ARM.experiment == "E15"
    assert E15_ARM.arm_id == "ten_gen"

    row_fragment = (
        "| E15 | B5 | 10-generation experiment | T6 | 4 | 10 | 42 |"
    )
    experiment_doc = (ROOT / "docs" / "experiment.md").read_text(
        encoding="utf-8"
    )
    assert row_fragment in experiment_doc
    assert "~187 / ~243 guardrail (ESTIMATED)" in experiment_doc


def test_t6_is_exactly_the_six_tasks():
    tasks = load_e15_tasks()
    assert len(tasks) == E15_TASK_COUNT == 6
    assert tuple(task.id for task in tasks) == E15_TASK_IDS
    assert E15_TASK_SET == "T6"
    assert len({task.category for task in tasks}) == 6


def test_protected_output_dirs_cover_every_prior_experiment():
    for relative in B3_PROTECTED_OUTPUT_DIRS:
        assert relative in E15_PROTECTED_OUTPUT_DIRS
    for relative in (
        "results/final/e8_preservation",
        "results/final/e8_preservation_followup",
        "results/final/e12_efficiency",
        "results/final/e13_robustness",
        "results/final/e14_ablation",
    ):
        assert relative in E15_PROTECTED_OUTPUT_DIRS
    assert E15_OUTPUT_ROOT not in E15_PROTECTED_OUTPUT_DIRS


# --- Budgets (recomputed from source) ---------------------------------------


def test_budgets_recomputed_from_current_source():
    recomputed = build_llm_guardrails(6, 4, 10, cache_path="unused.json")
    assert recomputed.max_calls == E15_MAX_CALLS == 243
    assert E15_EXPECTED_CALLS == 186

    guardrails = e15_execution_config()
    assert guardrails.max_calls == 243
    assert guardrails.use_cache is True
    assert guardrails.cache_path == E15_ARM.cache_path
    assert guardrails.max_retries == 2
    assert guardrails.timeout_seconds == 60.0
    assert expected_provider_calls(E15_ARM) == 186

    summary = e15_budget_summary()
    assert summary["maximum_calls"] == 243
    assert summary["expected_calls"] == 186
    assert summary["matrix_estimate"] == E15_MATRIX_ESTIMATE
    assert "240 evaluations + 1 probe allowance + 2 retry headroom" in (
        summary["maximum_derivation"]
    )
    assert "9 x (4 - 1) x 6 = 162" in summary["expected_derivation"]
    assert "243 matches source exactly" in summary["estimate_reconciliation"]
    assert "186 vs ~187" in summary["estimate_reconciliation"]
    assert "186 + 1 probe = 187" in summary["estimate_reconciliation"]
    assert summary["cache"].startswith("ON")
    assert summary["retries"] == 2
    assert summary["timeout_seconds"] == 60


def test_executor_guardrails_pin_the_absolute_isolated_cache(tmp_path):
    paths = e15_run_paths(tmp_path)
    guardrails = e15_executor_guardrails(paths)
    assert guardrails.cache_path == str(paths.cache_path)
    assert Path(guardrails.cache_path).is_absolute()
    assert guardrails.max_calls == 243
    assert guardrails.use_cache is True


# --- Fingerprint -------------------------------------------------------------


def test_fingerprint_excludes_paths_and_matches_b3_control():
    fingerprint = e15_fingerprint()
    assert "output_dir" not in fingerprint
    assert "cache_path" not in fingerprint
    assert "cache_name" not in fingerprint
    b3 = control_fingerprint(E15_ARM)
    assert fingerprint == b3
    assert fingerprint["generations"] == 10
    assert fingerprint["max_calls"] == 243


# --- Sheet, confirmation, gate ----------------------------------------------


def test_sheet_is_complete_and_not_granted():
    sheet = e15_sheet()
    for field in (
        "provider", "endpoint", "model", "tasks", "task_set", "population",
        "generations", "seed", "mutation_strategy", "mutation_rate",
        "crossover", "elite_count", "cache", "cache_policy",
        "maximum_calls", "expected_calls", "cloud_fallback",
        "paid_fallback", "metrics", "analysis_plan", "design_record",
        "confirmation", "status", "authorization_state", "no_claim_rule",
        "budget", "fingerprint", "output", "cache_path", "run_count",
    ):
        assert field in sheet, field
    assert sheet["batch"] == E15_BATCH == "E15"
    assert sheet["authorization_batch"] == E15_AUTHORIZATION_BATCH == "B5"
    assert sheet["sheet_section"] == "docs/authorization.md §21"
    assert sheet["status"] == "PREPARED_UNPERFORMED"
    assert sheet["provider"] == "local Ollama only"
    assert sheet["endpoint"] == ENDPOINT
    assert sheet["model"] == MODEL
    assert sheet["tasks"] == list(E15_TASK_IDS)
    assert sheet["task_count"] == 6
    assert sheet["population"] == 4
    assert sheet["generations"] == 10
    assert sheet["seed"] == 42
    assert sheet["run_count"] == 1
    assert sheet["single_run"] is True
    assert sheet["maximum_calls"] == 243
    assert sheet["expected_calls"] == 186
    assert sheet["output"] == "results/final/e15_ten_gen/"
    assert sheet["cache_path"] == (
        "results/final/e15_ten_gen/ten_gen_cache.json"
    )
    assert sheet["cache"] is True
    assert sheet["cloud_fallback"] == CLOUD_FALLBACK
    assert sheet["paid_fallback"] == PAID_FALLBACK
    assert sheet["confirmation"]["granted"] is False
    assert sheet["confirmation"]["typed_in_session"] is False
    assert sheet["confirmation"]["string"] == E15_CONFIRMATION
    assert sheet["no_claim_rule"] == E15_NO_CLAIM_NOTE
    design = sheet["design_record"]
    assert "executed as written" in design["matrix_literal"]
    assert "no parameter was chosen or adjusted" in design[
        "no_tuning_from_prior_results"
    ]
    assert "descriptive" in design["single_run_limitation"]
    assert "NOT recorded" in design["telemetry_recorded_as_supported"]


def test_confirmation_string_contains_every_required_element():
    required = [
        "local Ollama only",
        "http://localhost:11434/v1",
        "qwen2.5:1.5b",
        "T6 exactly",
        "instr_001", "code_001",
        "population 4, generations 10, seed 42",
        "mutation strategy independent at rate 0.2",
        "crossover OFF", "elitism 1", "tournament size 3",
        "diversity recording ON with diversity preservation OFF",
        "lineage recording ON",
        "retries 2, timeout 60 seconds",
        "cache ON with one isolated cache file "
        "results/final/e15_ten_gen/ten_gen_cache.json",
        "never shared with any other experiment, arm or seed",
        "Single run, no arms, no control re-run, no baseline re-billing",
        "maximum 243 provider calls",
        "4 x 6 x 10 = 240 evaluations + 1 probe + 2 retry headroom",
        "expected 186 evaluation calls",
        "generation 0 = 4 x 6 = 24, later generations = 9 x 3 x 6 = 162",
        "'~187 / ~243' is reconciled",
        "ceiling 243 exact, expected 186 vs ~187",
        "results/final/e15_ten_gen/",
        "failure.json only for an incomplete run",
        "never resumed under this sheet",
        "per-generation fitness progression",
        "per-generation diversity",
        "lineage summary",
        "per-task evaluations and evolved genomes are honestly NOT "
        "recorded",
        "stale-duplicate-sample caveat documented in E12",
        "Analysis plan, recorded before execution",
        "descriptive only, single seed 42, no significance claims",
        "no claim of convergence, superiority, efficiency or "
        "generalization",
        "E0, E1, E2, E4, E5 through E14",
        "Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls",
        "never modified, overwritten or reused",
        "protected artifacts stay byte-identical",
        "never been typed",
        "E15_AUTHORIZATION_GRANTED stays False",
    ]
    missing = [item for item in required if item not in E15_CONFIRMATION]
    assert not missing, missing
    # Single line: the driver compares it byte-for-byte with .strip().
    assert "\n" not in E15_CONFIRMATION
    assert len(E15_CONFIRMATION) == 3110
    assert hashlib.sha256(E15_CONFIRMATION.encode("utf-8")).hexdigest() == (
        "087a7e022a9b1d20fe4a110aeefc5e7302e73cabacb8178eb920f976b7f48c4e"
    )


def test_confirmation_string_is_on_file_in_authorization_doc():
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert E15_CONFIRMATION in docs
    assert "## 21." in docs


def test_driver_gate_is_closed():
    module = _load_driver()
    assert module.E15_AUTHORIZATION_GRANTED is False
    assert module.E15_USER_CONFIRMATION_RECEIVED == ""
    assert module.E15_CONFIRMATION == E15_CONFIRMATION


def test_driver_refuses_while_gate_is_closed(capsys):
    module = _load_driver()
    code = module.main()
    assert code == 1
    out = capsys.readouterr().out
    assert "NOT EXECUTED" in out
    assert "§21" in out
    # The refusal happens before any write: the completed run
    # artifact is untouched and no failure record is produced.
    paths = e15_run_paths(ROOT)
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()


def test_driver_rejects_wrong_confirmation(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E15_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E15_USER_CONFIRMATION_RECEIVED", "wrong string"
    )
    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()


def test_driver_refuses_a_test_harness_even_if_gate_open(monkeypatch):
    module = _load_driver()
    monkeypatch.setattr(module, "E15_AUTHORIZATION_GRANTED", True)
    monkeypatch.setattr(
        module, "E15_USER_CONFIRMATION_RECEIVED", E15_CONFIRMATION
    )
    # PYTEST_CURRENT_TEST is always set inside pytest.
    assert module.main() == 3


# --- Isolation, executor cache pinning, overwrite protection -----------------


def test_output_paths_are_isolated_and_completed(tmp_path):
    # The pre-run guards still pass on a fresh (temp) root …
    e15_assert_isolation(tmp_path)
    e15_assert_no_overwrite(tmp_path)
    # … and now fail closed on the real, populated run root.
    with pytest.raises(E15Error):
        e15_assert_isolation(ROOT)
    with pytest.raises(E15Error):
        e15_assert_no_overwrite(ROOT)
    assert (ROOT / E15_OUTPUT_ROOT).exists()

    paths = e15_run_paths(tmp_path)
    assert paths.cache_path.parent == paths.output_dir
    assert paths.output_dir.name == E15_OUTPUT_ROOT.split("/")[-1]
    assert E15_OUTPUT_ROOT in str(paths.output_dir)
    assert paths.cache_path.name == E15_CACHE_NAME
    for relative in B3_PROTECTED_OUTPUT_DIRS:
        protected = (ROOT / relative).resolve()
        assert protected != paths.output_dir.resolve()
        assert protected not in paths.output_dir.resolve().parents
    # The isolation logic still rejects a protected collision.
    clash = b2.RunPaths.build(
        (ROOT / "results/final/e1_research_fresh").resolve(),
        "e15_cache.json",
    )
    with pytest.raises(RuntimeError):
        b2.assert_isolated_paths(
            clash, root=ROOT, protected_dirs=E15_PROTECTED_OUTPUT_DIRS
        )


def test_run_rejects_an_executor_with_a_foreign_cache_path(tmp_path):
    """Regression guard: a relative (CWD-dependent) executor cache path
    must never execute — it would write outside the run's directory."""

    paths = e15_run_paths(tmp_path)
    executor = make_executor(StubLLMClient(), e15_execution_config())
    with pytest.raises(E15Error, match="resolves to"):
        run_e15(
            paths=paths,
            executor=executor,
            tasks=load_e15_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert not paths.result_path.exists()
    assert not paths.config_path.exists()


def test_run_rejects_an_executor_with_a_wrong_ceiling(tmp_path):
    paths = e15_run_paths(tmp_path)
    guardrails = e15_executor_guardrails(paths).model_copy(
        update={"max_calls": 5}
    )
    executor = make_executor(StubLLMClient(), guardrails)
    with pytest.raises(E15Error, match="ceiling"):
        run_e15(
            paths=paths,
            executor=executor,
            tasks=load_e15_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )


def test_run_rejects_paths_outside_the_e15_root(tmp_path):
    foreign = b2.RunPaths.build(
        (tmp_path / "results/final/somewhere_else").resolve(),
        "ten_gen_cache.json",
    )
    with pytest.raises(E15Error, match="output dir"):
        run_e15(
            paths=foreign,
            executor=make_executor(
                StubLLMClient(),
                e15_executor_guardrails(e15_run_paths(tmp_path)),
            ),
            tasks=load_e15_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )


def test_refuses_to_overwrite_existing_artifact(tmp_path):
    paths = e15_run_paths(tmp_path)
    paths.output_dir.mkdir(parents=True)
    original = json.dumps({"experiment": "E15", "status": "COMPLETED"})
    paths.result_path.write_text(original, encoding="utf-8")
    with pytest.raises(FileExistsError):
        run_e15(
            paths=paths,
            executor=make_executor(
                StubLLMClient(), e15_executor_guardrails(paths)
            ),
            tasks=load_e15_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert paths.result_path.read_text(encoding="utf-8") == original
    assert not paths.config_path.exists()


# --- Failure handling and happy-path stub runs -------------------------------


def test_failure_handling_writes_failure_json_and_never_result(tmp_path):
    paths = e15_run_paths(tmp_path)
    with pytest.raises((RuntimeError, E15Error)):
        run_e15(
            paths=paths,
            executor=make_executor(
                FailingLLMClient(succeed_for=5),
                e15_executor_guardrails(paths),
            ),
            tasks=load_e15_tasks(),
            authorization=_authorization(),
            root=tmp_path,
        )
    assert paths.config_path.exists()
    assert not paths.result_path.exists()
    assert paths.failure_path.exists()

    failure = json.loads(paths.failure_path.read_text(encoding="utf-8"))
    assert failure["status"] == "INCOMPLETE_NOT_COMPLETED"
    assert failure["result_written"] is False
    assert failure["experiment"] == "E15"
    assert failure["phase"] in ("config", "probe", "execution", "validation")
    assert failure["llm_execution"]["failed_calls"] > 0

    config = json.loads(paths.config_path.read_text(encoding="utf-8"))
    assert config["experiment"] == "E15"
    assert config["batch"] == "B5"
    assert config["llm_guardrails"]["max_calls"] == 243
    assert config["llm_guardrails"]["use_cache"] is True
    assert config["sheet"]["status"] == "PREPARED_UNPERFORMED"


def test_happy_path_stub_run_completes_ten_generations(tmp_path):
    paths = e15_run_paths(tmp_path)
    client = StubLLMClient()
    report = run_e15(
        paths=paths,
        executor=make_executor(client, e15_executor_guardrails(paths)),
        tasks=load_e15_tasks(),
        authorization=_authorization(),
        root=tmp_path,
    )
    assert report["status"] == "COMPLETED"
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()

    payload = json.loads(paths.result_path.read_text(encoding="utf-8"))
    assert payload["batch"] == "B5"
    assert payload["experiment"] == "E15"
    assert payload["arm_id"] == "ten_gen"
    assert payload["configuration"]["task_set"] == "T6"
    assert payload["configuration"]["population"] == 4
    assert payload["configuration"]["generations"] == 10
    assert payload["configuration"]["seed"] == 42
    assert payload["configuration"]["frozen_genes"] is None
    assert len(payload["fitness_progression"]) == 10
    assert len(payload["diversity"]) == 10
    assert payload["lineage"]["recorded"] is True
    assert len(payload["lineage"]["per_generation"]) == 10
    assert payload["fitness"]["best"] >= 0.0

    stats = payload["llm_execution"]
    assert stats["failed_calls"] == 0
    assert stats["budget_exhausted"] is False
    assert stats["budget_max_calls"] == 243
    assert 24 <= stats["budget_used_calls"] <= 243
    assert stats["cache_hits"] > 0
    assert client.calls == stats["budget_used_calls"]
    assert paths.cache_path.exists()
    assert json.loads(paths.cache_path.read_text(encoding="utf-8"))
    assert paths.cache_path.parent == paths.output_dir


def test_e15_output_is_completed_not_partial():
    """E15 ran once under §21 (2026-09-29): one complete validated
    artifact — never a partial, failed, or overwritten state."""

    paths = e15_run_paths(ROOT)
    assert paths.output_dir.exists()
    assert paths.result_path.exists()
    assert not paths.failure_path.exists()
    assert paths.config_path.exists()
    assert paths.cache_path.exists()
    assert not list((ROOT / E15_OUTPUT_ROOT).rglob("failure.json"))

    report = json.loads(paths.result_path.read_text(encoding="utf-8"))
    assert report["status"] == "COMPLETED"
    assert report["experiment"] == "E15"
    assert report["batch"] == "B5"
    assert report["arm_id"] == "ten_gen"
    assert report["configuration"]["task_set"] == "T6"
    assert report["configuration"]["population"] == E15_POPULATION
    assert report["configuration"]["generations"] == E15_GENERATIONS
    assert report["configuration"]["seed"] == E15_SEED
    assert report["configuration"]["frozen_genes"] is None
    assert report["authorization"]["granted"] is True
    assert report["authorization"]["confirmation_string"] == E15_CONFIRMATION
    assert report["authorization"]["user_confirmation_received"] == (
        E15_CONFIRMATION
    )
    assert report["authorization"]["sheet"] == "docs/authorization.md §21"

    assert len(report["fitness_progression"]) == E15_GENERATIONS
    assert len(report["diversity"]) == E15_GENERATIONS
    assert report["lineage"]["recorded"] is True
    assert len(report["lineage"]["per_generation"]) == E15_GENERATIONS
    assert 0.0 <= report["fitness"]["best"] <= 1.0

    stats = report["llm_execution"]
    assert stats["failed_calls"] == 0
    assert stats["retries"] == 0
    assert stats["budget_exhausted"] is False
    assert stats["budget_max_calls"] == E15_MAX_CALLS
    # Recorded facts of the single authorized run (docs §21.7).
    assert stats["budget_used_calls"] == 84
    assert stats["successful_calls"] == 84
    assert stats["cache_hits"] == 157
    assert stats["cache_misses"] == 84

    cache = json.loads(paths.cache_path.read_text(encoding="utf-8"))
    assert cache
    state = json.loads(paths.state_path.read_text(encoding="utf-8"))
    assert state["status"] == "COMPLETED"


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
        "fitness by generation",
        "mean fitness as defined",
        "best fitness as defined",
        "per-generation fitness progression",
        "per-generation diversity",
        "lineage information as recorded",
        "per-task results where available",
        "provider calls and cache effects",
        "latency telemetry",
        "token usage or honest unavailable state",
        "failures and retries",
        "limitations",
    ]
    manifest = e15_metrics_manifest()
    missing = [name for name in required if name not in manifest]
    assert not missing, missing
    assert len(manifest) == 13
    for name, location in manifest.items():
        if name == "per-task results where available":
            assert "NOT RECORDED" in location
        elif name == "lineage information as recorded":
            assert "NOT persisted" in location
        else:
            assert "result.json" in location or "failure.json" in location
    assert "stale-duplicate" in manifest[
        "token usage or honest unavailable state"
    ]


def test_analysis_plan_is_eight_items_with_the_no_claim_rule():
    plan = e15_analysis_plan()
    assert len(plan) == 8
    assert plan[0].startswith("Fitness by generation")
    assert "fitness.final_generation_mean" in plan[1]
    assert "Diversity by generation" in plan[2]
    assert "NOT" in plan[3] and "persisted" in plan[3]
    assert "243 maximum / 186 expected" in plan[4]
    assert "stale-duplicate" in plan[5]
    assert "failure.json" in plan[6]
    assert plan[7] == E15_NO_CLAIM_NOTE


# --- Loopback and documentation ----------------------------------------------


def test_loopback_guard_accepts_localhost_rejects_cloud():
    ensure_loopback_provider(ENDPOINT)
    with pytest.raises(Exception):
        ensure_loopback_provider("https://api.openai.com/v1")


def test_docs_state_e15_executed():
    checks = {
        "docs/experiment.md": [
            "E15 EXECUTED", "§21", "243 max / 186 expected",
            "84/243 calls, 0 failed",
        ],
        "context.md": ["E15 EXECUTED", "§21"],
        "README.md": ["E15 (10-generation)", "EXECUTED / COMPLETED"],
        "docs/architecture.md": ["A14", "E15 EXECUTED"],
        "docs/authorization.md": [
            "## 21.",
            "10-generation experiment",
            "EXECUTED / COMPLETED",
            "TYPED ONCE, 2026-09-29",
            "### 21.7",
            E15_CONFIRMATION,
        ],
    }
    for relative, needles in checks.items():
        text = (ROOT / relative).read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, f"{relative}: {needle!r} not found"
