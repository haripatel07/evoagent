"""Curated documentation content plus live figures derived from the artifacts.

Question texts, statuses and conclusions are the documented research statements
(owned by ``results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`` and
``docs/experiment.md``). Every *measured* number exposed by this module is read
from a result artifact at request time and carries the artifact path it came
from, so the dashboard can never drift away from the evidence.
"""
from __future__ import annotations

import pathlib
import re
from typing import Any, Optional

from .registry import ExperimentRegistry

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[3]

# Verified by running the suite; kept in sync with README.md. Not a live
# measurement -- the API never runs tests.
TEST_SUITE = {
    "command": "pytest -q --ignore=tests/repo/test_evaluation.py",
    "passed": 871,
    "warnings": "4 pre-existing Pydantic deprecation warnings",
    "verified_on": "2026-10-01",
    "note": (
        "The --ignore flag works around a pre-existing collection collision: "
        "tests/repo/test_evaluation.py shares the module basename test_evaluation "
        "with tests/evaluation/test_evaluation.py. The test file is kept, not deleted."
    ),
}

MODEL = "qwen2.5:1.5b"
ENDPOINT = "http://localhost:11434/v1"

# Documented status note per experiment code (not a measurement: these are the
# recorded conclusions from docs/experiment.md and the final synthesis).
EXPERIMENT_NOTES: dict[str, tuple[str, str]] = {
    "E0": (
        "Instrumentation calibration only - not a research conclusion.",
        "docs/experiment.md E0 row",
    ),
    "E1": (
        "COMPLETED_VIA_RECOVERY; baseline 0.6111 > evolved 0.5069 (descriptive, no claim).",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
    ),
    "E2": ("Static manual genome, no evolution; T18 reference point.", "docs/experiment.md E2 row"),
    "E4": (
        "Random search K=12; best equals the manual baseline, mean below it.",
        "docs/experiment.md E4 row",
    ),
    "E5": ("Mutation-rate ablation arm; single seed, descriptive only.", "docs/experiment.md E5 row"),
    "E6": (
        "LLM-guided mutation; 2 guided calls fell back to random.",
        "docs/experiment.md E6 row",
    ),
    "E7": ("Crossover arm; single seed, descriptive only.", "docs/experiment.md E7 row"),
    "E8": (
        "NON-TRIGGERING: the diversity < 0.5 preservation trigger never fired - RQ-S4 unanswered.",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md section C",
    ),
    "E8_FOLLOWUP": (
        "Replication 1 (seed 43), NON-TRIGGERING: treatment diversity hit 0.5 exactly, not < 0.5.",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md section C",
    ),
    "E8_FOLLOWUP2": (
        "Replication 2 (seed 44), NON-TRIGGERING: preservation never fired.",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md section C",
    ),
    "E9": ("Mutation-rate 0.4 arm; single seed, descriptive only.", "docs/experiment.md E9 row"),
    "E10": ("Elitism ablation arm; single seed, descriptive only.", "docs/experiment.md E10 row"),
    "E11": (
        "Population-size arm; pop 6 completed via recovery after one preserved timeout failure.",
        "docs/experiment.md E11 row",
    ),
    "E12": (
        "Analysis-only: 0 new provider calls; statistics read from existing artifacts.",
        "results/final/e12_efficiency/result.json",
    ),
    "E13": (
        "k=3 re-evaluations of one reconstructed genome; robustness, not adversarial security.",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
    ),
    "E14": (
        "Gene ablation: all arms best 0.8333 - no gene can be called important.",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md section E14",
    ),
    "E15": (
        "10 generations: best flat from generation 0; diversity declined; 0 immigrants.",
        "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md section E15",
    ),
}


def note_for(experiment: str) -> dict:
    text, source = EXPERIMENT_NOTES.get(experiment, ("", ""))
    return {"text": text or None, "source": source or None}

# Research questions as documented. `evidence` entries name artifact fields that
# are read at request time; a missing field is reported as null, never invented.
RESEARCH_QUESTIONS: list[dict[str, Any]] = [
    {
        "id": "RQ-1",
        "question": (
            "Can evolutionary optimization discover better agent configurations "
            "than manual design?"
        ),
        "status": "answered_not_demonstrated",
        "status_label": "Answered: not demonstrated (descriptive)",
        "evidence_experiments": ["E1", "E2", "E4", "E5", "E6", "E7", "E9", "E10", "E11"],
        "conclusion": (
            "Under the tested configurations (local Ollama qwen2.5:1.5b, T6/T18, "
            "single seeds), evolutionary optimization did not demonstrate a "
            "consistent, reproducible improvement over the manual baseline. Some "
            "arms reached higher best fitness (1.0000 in E5-b), but those are "
            "descriptive single-seed observations without statistical backing."
        ),
        "limitations": [
            "Single seed per experiment (E1 used 3 seeds, via recovery).",
            "No significance tests were run.",
            "No improvement over the manual baseline is claimed.",
        ],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [
            {
                "label": "E1 manual baseline population mean",
                "artifact": "e1_research_fresh",
                "field": "populations.baseline.overall_mean_score",
            },
            {
                "label": "E1 initial population mean (generation 0)",
                "artifact": "e1_research_fresh",
                "field": "populations.initial.overall_mean_score",
            },
            {
                "label": "E1 evolved population mean (final generation)",
                "artifact": "e1_research_fresh",
                "field": "populations.evolved.overall_mean_score",
            },
            {
                "label": "E2 static genome fitness (T18)",
                "artifact": "e2_static",
                "field": "fitness.best",
            },
            {
                "label": "E4 random search best of 12 genomes",
                "artifact": "e4_random_search",
                "field": "fitness.best",
            },
            {
                "label": "E4 random search mean of 12 genomes",
                "artifact": "e4_random_search",
                "field": "fitness.mean",
            },
            {
                "label": "E5-b (mutation rate 0.2) best fitness",
                "artifact": "e5_mutation_arms__arm_b_rate_0_2",
                "field": "fitness.best",
            },
        ],
    },
    {
        "id": "RQ-S4",
        "question": "Does preserving population diversity improve evolutionary search?",
        "status": "unanswered",
        "status_label": "UNANSWERED - preservation never triggered",
        "evidence_experiments": ["E8", "E8_FOLLOWUP", "E8_FOLLOWUP2"],
        "conclusion": (
            "RQ-S4 / EXP-D remains unanswered under the tested configuration "
            "(qwen2.5:1.5b, T6, pop=4, gens=3, seeds 42/43/44). The diversity "
            "preservation mechanism was implemented and executed three times but "
            "the strict trigger condition `diversity < 0.5` was never satisfied, so "
            "the mechanism was never empirically exercised. No causal claim about "
            "diversity preservation improving convergence can be made."
        ),
        "limitations": [
            "Observed diversity values were 1.0, 0.75 and 0.5 (exactly at the threshold).",
            "0 immigrant events in every arm of every replication.",
            "Not answered negatively - the mechanism simply never fired.",
        ],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [],
    },
    {
        "id": "RQ-S7",
        "question": (
            "Is fitness stable under provider nondeterminism for the E1 best "
            "evolved genome?"
        ),
        "status": "answered_descriptive",
        "status_label": "Answered descriptively (k=3)",
        "evidence_experiments": ["E13"],
        "conclusion": (
            "Under k=3 re-evaluations the reconstructed E1 seed-42 elite showed "
            "high stability with only 1 of 18 tasks varying across repetitions. "
            "Descriptive evidence for this specific genome and k=3; not a general "
            "stability claim."
        ),
        "limitations": [
            "k=3 is a coarse estimate of the standard deviation.",
            "Single model, single reconstructed target genome.",
            "The target is reconstructed evidence, not a persisted E1 genome artifact.",
        ],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [
            {"label": "Robustness R", "artifact": "e13_robustness", "field": "robustness.robustness_R"},
            {"label": "Mean fitness across repetitions", "artifact": "e13_robustness", "field": "robustness.mean"},
            {"label": "Sample SD", "artifact": "e13_robustness", "field": "robustness.stdev"},
            {"label": "Per-task consistency", "artifact": "e13_robustness", "field": "robustness.per_task_consistency"},
        ],
    },
    {
        "id": "RQ-EFF",
        "question": (
            "What are the latency, token, cache and call-cost characteristics of "
            "the runs?"
        ),
        "status": "answered_descriptive",
        "status_label": "Answered descriptively (0 new calls)",
        "evidence_experiments": ["E12"],
        "conclusion": (
            "E12 analysed the recorded execution statistics of the existing "
            "artifacts and made zero provider calls itself. Token totals under "
            "cache-ON are unreliable by a documented stale-duplicate-sample "
            "mechanism and are never converted into per-call rates."
        ),
        "limitations": [
            "Monetary cost is not applicable (local Ollama); local execution cost not measured.",
            "E0/E1 wall-clock spans are unavailable.",
            "E1 historical latency/tokens are not reconstructable.",
        ],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [
            {"label": "Provider calls made by E12", "artifact": "e12_efficiency", "field": "calls.used"},
        ],
    },
    {
        "id": "RQ-GENES",
        "question": "Which genome genes matter?",
        "status": "answered_descriptive",
        "status_label": "Answered descriptively only (single seed)",
        "evidence_experiments": ["E14"],
        "conclusion": (
            "All five ablation arms reached the same best fitness; only the "
            "final-generation means differ. No gene can be called important or "
            "best from a single-seed ablation with no significance testing."
        ),
        "limitations": [
            "Single seed 42, no significance tests.",
            "Per-task results unavailable (record_evaluations=false).",
        ],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [],
    },
    {
        "id": "RQ-HORIZON",
        "question": "What happens over 10 generations?",
        "status": "answered_descriptive",
        "status_label": "Answered descriptively only (single seed)",
        "evidence_experiments": ["E15"],
        "conclusion": (
            "Best fitness was flat from generation 0, diversity declined, and no "
            "immigrant event occurred (preservation was OFF). Descriptive single "
            "run only; no convergence claim."
        ),
        "limitations": ["Single seed 42, single run.", "No convergence or generalization claim."],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [
            {"label": "Best fitness", "artifact": "e15_ten_gen", "field": "fitness.best"},
            {"label": "Final-generation mean", "artifact": "e15_ten_gen", "field": "fitness.final_generation_mean"},
            {"label": "Provider calls used", "artifact": "e15_ten_gen", "field": "calls.used"},
        ],
    },
    {
        "id": "RQ-XMODEL",
        "question": "Does the conclusion hold on a second model?",
        "status": "blocked",
        "status_label": "BLOCKED / UNPERFORMED",
        "evidence_experiments": [],
        "conclusion": (
            "E16 is formally BLOCKED: only qwen2.5:1.5b is installed on the local "
            "Ollama instance and a model pull requires explicit per-session user "
            "approval, which was never given. No E16 module, driver, preflight, "
            "test or authorization sheet exists. Cross-model conclusions are "
            "unavailable - E16 is not a failed experiment."
        ),
        "limitations": [
            "Second model (qwen2.5:3b or llama3.2:3b) not installed.",
            "Model pulls are outside project scope.",
        ],
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
        "measurements": [],
    },
]

# Structured restatement of results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md
LIMITATIONS: list[dict[str, str]] = [
    {
        "category": "Experimental design",
        "title": "Single-seed descriptive only",
        "detail": "Every experiment is a single seed except E1 (3 seeds, via recovery) and E13 (k=3 repetitions of one genome). No significance test is valid; all conclusions are descriptive.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#11-single-seed-descriptive-only-validity-rule-1",
    },
    {
        "category": "Experimental design",
        "title": "Task sets must not be mixed",
        "detail": "E1/E2/E4 use T18; E0, E5-E11, E13, E14, E15 and E8 use T6. Fitness values are not comparable across task sets.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#12-task-set-mixing-forbidden-validity-rule-2",
    },
    {
        "category": "Experimental design",
        "title": "Cross-model evidence unavailable",
        "detail": "Validity rule 7 requires E16 before any cross-model claim. E16 is BLOCKED because no second model is installed, so no conclusion generalizes beyond qwen2.5:1.5b.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#41-cross-model-generalization-e16",
    },
    {
        "category": "Specific experiment",
        "title": "Diversity preservation never triggered",
        "detail": "Three replications (seeds 42, 43, 44) executed; the strict `diversity < 0.5` condition was never satisfied, so RQ-S4/EXP-D stays unanswered rather than answered negatively.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#21-e8--rq-s4--exp-d--diversity-preservation-never-triggered",
    },
    {
        "category": "Specific experiment",
        "title": "E13 robustness is coarse",
        "detail": "k=3 repetitions of one reconstructed target genome; descriptive only, single model, no significance tests.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#22-e13--robustness-k3-limitation",
    },
    {
        "category": "Specific experiment",
        "title": "E14 ablation cannot rank genes",
        "detail": "All five arms reached best fitness 0.8333; differences appear only in final-generation means. Per-task results were not recorded.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#23-e14--ablation-single-seed-no-per-task-results",
    },
    {
        "category": "Telemetry",
        "title": "Token totals unreliable under cache-ON",
        "detail": "A stale-duplicate-sample mechanism in the caching client means cache hits can return token counts from a different prompt. Token totals are never converted into per-call rates.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#31-token-totals-under-cache-on-unreliable",
    },
    {
        "category": "Telemetry",
        "title": "E1 latency/tokens not reconstructable",
        "detail": "Only the 18-call recovery run has latency/token aggregates; the 396 historical cached calls have none. E0/E1 wall-clock spans were never persisted.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#32-e1-historical-latencytokens-not-reconstructable",
    },
    {
        "category": "Telemetry",
        "title": "Monetary cost not applicable",
        "detail": "The provider is local Ollama: provider monetary cost is not applicable and local execution cost was not measured. Only wall-clock, tokens where available, and call counts are reported.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#36-monetary-cost-not-applicable",
    },
    {
        "category": "Unavailable evidence",
        "title": "No multi-seed convergence evidence",
        "detail": "E1 used three seeds but required recovery; the three E8 replications are separate single-seed runs, not a multi-seed study.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#42-multi-seed-convergence-evidence",
    },
    {
        "category": "Unavailable evidence",
        "title": "Significance testing not performed",
        "detail": "Validity rule 1 forbids significance testing on single-seed data: no p-values, confidence intervals or effect sizes are reported anywhere.",
        "source": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md#43-significance-testing",
    },
]


def _dig(record: dict, dotted: str) -> Any:
    value: Any = record
    for part in dotted.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value


def _measurement_value(registry: ExperimentRegistry, artifact: str, field: str) -> Any:
    record = registry.get(artifact)
    if record is None:
        return None
    return _dig(record, field)


def build_summary(registry: ExperimentRegistry) -> dict:
    records = registry.discover()
    completed = [r for r in records if str(r.get("status", "")).startswith("COMPLETED")]
    distinct = {_base_experiment(r["experiment"]) for r in completed}
    total_calls = sum((r.get("calls") or {}).get("used") or 0 for r in records)

    models = sorted({r["model"] for r in records if r.get("model")})
    endpoints = sorted({r["endpoint"] for r in records if r.get("endpoint")})
    task_sets = sorted({r["task_set"] for r in records if r.get("task_set")})

    unanswered = [q for q in RESEARCH_QUESTIONS if q["status"] == "unanswered"]
    blocked = [q for q in RESEARCH_QUESTIONS if q["status"] == "blocked"]

    return {
        "project": "EvoAgent",
        "title": "Evolutionary Optimization of AI-Agent Configurations",
        "read_only": True,
        "research_status": "Research-complete with documented limitations",
        "completed_artifacts": len(completed),
        "total_artifacts": len(records),
        "completed_experiments": len(distinct),
        "distinct_experiments": sorted(distinct),
        "blocked_experiments": ["E16"],
        "blocked_count": 1,
        "unanswered_rqs": [
            {"id": q["id"], "question": q["question"], "status_label": q["status_label"]}
            for q in unanswered
        ],
        "unanswered_rq_count": len(unanswered),
        "blocked_rq_count": len(blocked),
        "total_provider_calls_e0_e15": total_calls,
        "models": models,
        "endpoints": endpoints,
        "endpoint_policy": "local_ollama_only_loopback",
        "task_sets": task_sets,
        "test_suite": TEST_SUITE,
        "limitations_headline": [
            "Single-seed descriptive results only; no significance tests were run.",
            "Diversity preservation never triggered, so RQ-S4 is unanswered.",
            "Cross-model evidence (E16) is blocked: no second model is installed.",
            "Token totals under cache-ON are unreliable by a documented mechanism.",
        ],
        "sources": {
            "status_matrix": "results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv",
            "synthesis": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
            "limitations": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md",
        },
    }


def _base_experiment(experiment: str) -> str:
    return "E8" if experiment.startswith("E8") else experiment


def build_research_questions(registry: ExperimentRegistry) -> dict:
    questions = []
    for question in RESEARCH_QUESTIONS:
        measurements = []
        for measurement in question["measurements"]:
            measurements.append(
                {
                    "label": measurement["label"],
                    "artifact_path": _artifact_path(registry, measurement["artifact"]),
                    "value": _measurement_value(
                        registry, measurement["artifact"], measurement["field"]
                    ),
                    "field": measurement["field"],
                }
            )
        entry = dict(question)
        entry["measurements"] = measurements
        entry["trigger_evidence"] = (
            _diversity_trigger_evidence(registry) if question["id"] == "RQ-S4" else None
        )
        entry["ablation_evidence"] = (
            _ablation_evidence(registry) if question["id"] == "RQ-GENES" else None
        )
        questions.append(entry)
    return {
        "read_only": True,
        "count": len(questions),
        "questions": questions,
        "source": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
    }


def _artifact_path(registry: ExperimentRegistry, artifact_id: str) -> Optional[str]:
    record = registry.get(artifact_id)
    return record["artifact_path"] if record else None


def _diversity_trigger_evidence(registry: ExperimentRegistry) -> list[dict]:
    """One row per E8 replication, read straight from the six E8 artifacts."""
    rows = []
    for record in registry.discover():
        if not record["experiment"].startswith("E8"):
            continue
        diversity = record.get("diversity") or []
        arm_id = record["id"]
        control = "control" in arm_id or arm_id.endswith("__off")
        treated = [row.get("diversity") for row in diversity if isinstance(row, dict)]
        triggered = [
            row.get("preservation_triggered")
            for row in diversity
            if isinstance(row, dict) and row.get("preservation_triggered") is not None
        ]
        immigrants = [
            row.get("immigrant_count")
            for row in diversity
            if isinstance(row, dict) and row.get("immigrant_count") is not None
        ]
        rows.append(
            {
                "artifact_id": record["id"],
                "artifact_path": record["artifact_path"],
                "experiment": record["experiment"],
                "seed": record.get("seed"),
                "arm": "control (preservation OFF)" if control else "treatment (preservation ON)",
                "diversity_by_generation": treated,
                "preservation_triggered": triggered or [None],
                "immigrant_events": sum(v for v in immigrants if isinstance(v, int)),
                "trigger_condition": "diversity < 0.5",
                "triggered": any(v is True for v in triggered),
            }
        )
    rows.sort(key=lambda row: (row["experiment"], row["arm"]))
    return rows


def _ablation_evidence(registry: ExperimentRegistry) -> list[dict]:
    rows = []
    for record in registry.discover():
        if record["experiment"] != "E14":
            continue
        fitness = record.get("fitness") or {}
        calls = record.get("calls") or {}
        rows.append(
            {
                "artifact_id": record["id"],
                "artifact_path": record["artifact_path"],
                "arm_label": record.get("display_label"),
                "best_fitness": fitness.get("best"),
                "final_generation_mean": fitness.get("final_generation_mean"),
                "mean_over_generations": fitness.get("mean_over_generations"),
                "calls_used": calls.get("used"),
                "calls_max": calls.get("max"),
            }
        )
    return rows


def build_evidence(registry: ExperimentRegistry) -> dict:
    inventory = registry.read_json("final/final_research/EVIDENCE_INVENTORY.json") or {}
    key_results = registry.read_json("final/final_research/KEY_MEASURED_RESULTS.json") or {}

    entries = inventory.get("evidence_inventory") or []
    verified = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        item = dict(entry)
        paths = [
            p
            for p in ([*item.get("paths", [])] if isinstance(item.get("paths"), list) else [])
            or ([item["path"]] if isinstance(item.get("path"), str) else [])
            if isinstance(p, str) and p not in ("N/A", "-", "")
        ]
        # None means "no artifact expected" (e.g. E16 is BLOCKED, not missing).
        item["paths_exist"] = (
            all((REPOSITORY_ROOT / p).exists() for p in paths) if paths else None
        )
        verified.append(item)

    records = registry.discover()
    return {
        "read_only": True,
        "generated": inventory.get("generated"),
        "totals": inventory.get("totals"),
        "inventory": verified,
        "historical_artifacts": registry.historical_artifacts(),
        "experiment_artifacts": [
            {
                "id": r["id"],
                "experiment": r["experiment"],
                "artifact_path": r["artifact_path"],
                "status": r["status"],
                "calls_used": (r.get("calls") or {}).get("used"),
                "model": r.get("model"),
                "task_set": r.get("task_set"),
            }
            for r in records
        ],
        "key_measured_results": key_results,
        "audit_documents": [
            "results/final/final_research/INTEGRITY_AUDIT.md",
            "results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv",
            "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
            "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md",
        ],
        "protected_artifacts_note": (
            "24 md5-pinned artifacts are asserted unchanged by "
            "tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged"
        ),
    }


def build_limitations() -> dict:
    return {
        "read_only": True,
        "count": len(LIMITATIONS),
        "limitations": LIMITATIONS,
        "full_list": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md",
    }


def build_system() -> dict:
    return {
        "read_only": True,
        "name": "EvoAgent",
        "version": _package_version(),
        "architecture": [
            "Benchmark tasks (YAML scoring contracts) -> population of agent genomes",
            "Executor: MockExecutor (deterministic, default) or LLMExecutor (guarded real provider)",
            "Guardrail stack: RetryingLLMClient -> CachingLLMClient -> BudgetedLLMClient -> OpenAICompatibleClient",
            "Deterministic evaluator and fitness (no LLM-as-a-judge, no network)",
            "Tournament selection -> mutation -> optional crossover -> elitism -> next generation",
        ],
        "execution_model": {
            "local_only": True,
            "network": "Loopback Ollama only; cloud and paid providers are forbidden.",
            "authorization": "Every real-LLM driver ships with its authorization gate set to False and an empty in-session confirmation slot, and requires the exact sheet string typed again in the executing session (asserted by tests/experiments/test_driver_gates.py).",
            "fail_closed": "Experiment drivers write config.json first, state.json per phase, result.json only after execution statistics validate, and failure.json (never a result.json) on an honest failure.",
        },
        "dashboard": {
            "api": "python -m evoagent.dashboard.api_server",
            "url": "http://127.0.0.1:8765/",
            "methods": ["GET"],
            "writes": False,
            "design": (
                "Read-only JSON API over an allowlisted artifact set, serving the "
                "built React dashboard from frontend/dist. No filesystem browsing "
                "endpoints, no path traversal, no write methods."
            ),
        },
        "test_suite": TEST_SUITE,
        "reproducibility": [
            {"action": "Deterministic Review 1 run", "command": "python -m evoagent"},
            {"action": "Test suite", "command": TEST_SUITE["command"]},
            {"action": "Dashboard API + UI", "command": "python -m evoagent.dashboard.api_server"},
            {"action": "Frontend production build", "command": "npm --prefix frontend run build"},
            {"action": "Read-only artifact analysis", "command": "python scripts/analyze_research_results.py"},
            {
                "action": "Fitness chart",
                "command": "python scripts/plot_review1_results.py  # requires: pip install -e '.[plot]'",
            },
        ],
        "model": MODEL,
        "endpoint": ENDPOINT,
    }


def _package_version() -> str:
    try:
        text = (REPOSITORY_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    except OSError:
        return "unknown"
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else "unknown"
