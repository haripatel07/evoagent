"""Curated documentation content plus live figures derived from the artifacts.

Question texts, statuses and conclusions are the documented research statements
(owned by ``results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`` and
``docs/experiment.md``). Every *measured* number exposed by this module is read
from a result artifact at request time and carries the artifact path it came
from, so the dashboard can never drift away from the evidence.
"""
from __future__ import annotations

import json
import pathlib
import re
from typing import Any, Optional

from .registry import ExperimentRegistry

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[3]

# Verified by running the suite; kept in sync with README.md. Not a live
# measurement -- the API never runs tests.
TEST_SUITE = {
    "command": "pytest -q --ignore=tests/repo/test_evaluation.py",
    "passed": 1199,
    "full_collection": "1199 collected + 1 pre-existing collection error",
    "warnings": "4 pre-existing Pydantic deprecation warnings",
    "verified_on": "2026-10-18",
    "note": (
        "The --ignore flag works around a pre-existing collection collision: "
        "tests/repo/test_evaluation.py shares the module basename test_evaluation "
        "with tests/evaluation/test_evaluation.py. The test file is kept, not deleted. "
        "This count is the measured value of the command above; every current-status "
        "document quotes the same number so the claim cannot drift silently."
    ),
}

MODEL = "qwen2.5:1.5b"
ENDPOINT = "http://localhost:11434/v1"

# Single wording for E16, used by the summary, the limitations list and the
# research questions so the three views cannot drift apart. Every number in it
# is read from the artifacts and reconciled in
# results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md.
E16_STATUS_ONE_LINER = (
    "Cross-model evidence (E16) is partially executed: the qwen2.5:1.5b arm "
    "COMPLETED (48/99 calls, best 0.8333) and the llama3.2 arm is INCOMPLETE "
    "(54/99 calls used, 3 non-retryable TimeoutError rejections, no result.json). "
    "The \u00a725 recovery is prepared but not authorized and not executed "
    "(docs/authorization.md \u00a725, 0 calls), so no conclusion generalizes "
    "beyond qwen2.5:1.5b."
)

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
    "E16": (
        "Cross-model: qwen1_5b arm COMPLETED (48/99 calls, best 0.8333, mean 0.7604); "
        "llama3_2 arm INCOMPLETE (54/99 calls used, 3 non-retryable TimeoutError rejections, "
        "no result.json; recovery §25 prepared, not executed). Cross-model claims "
        "blocked until both arms complete.",
        "docs/authorization.md §24–§25",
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
        "status_label": "E16 PARTIALLY EXECUTED (qwen1_5b COMPLETED, llama3_2 INCOMPLETE; §25 recovery prepared)",
        "evidence_experiments": ["E16"],
        "conclusion": (
            "E16 has one completed arm (qwen1_5b, 48/99 calls) and one incomplete "
            "arm (llama3_2, 54/99 calls used, 3 non-retryable TimeoutError rejections, "
            "no result.json). Cross-model conclusions remain blocked until the "
            "llama3_2 arm is recovered via the §25 recovery sheet. The qwen2.5:1.5b "
            "results are available for descriptive comparison only."
        ),
        "measurements": [
            {
                "label": "E16 arm 1 (qwen1_5b) provider calls used",
                "artifact": "e16_crossmodel__qwen1_5b",
                "field": "calls.used",
            },
            {
                "label": "E16 arm 2 (llama3_2) provider calls used",
                "artifact": "e16_crossmodel__llama3_2",
                "field": "calls.used",
            },
            {
                "label": "E16 arm 2 recorded status",
                "artifact": "e16_crossmodel__llama3_2",
                "field": "status",
            },
        ],
        "limitations": [
            "E16 arm2 incomplete; cross-model claims require both arms completed (validity rule 7).",
            "Preferred second model (qwen2.5:3b) never installed; only the documented llama3.2 alternative is available.",
        ],
        "source": (
            "results/final/real_world_audit/remediation/"
            "01_e16_provenance_reconciliation.md"
        ),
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
        "detail": E16_STATUS_ONE_LINER,
        "source": "results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md",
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


def _is_completed(record: dict) -> bool:
    return str(record.get("status", "")).startswith("COMPLETED")


def _calls_used(record: dict) -> int:
    return (record.get("calls") or {}).get("used") or 0


def build_summary(registry: ExperimentRegistry) -> dict:
    records = registry.discover()
    completed = [r for r in records if _is_completed(r)]
    incomplete = [r for r in records if not _is_completed(r)]
    distinct = {_base_experiment(r["experiment"]) for r in completed}
    incomplete_experiments = sorted({_base_experiment(r["experiment"]) for r in incomplete})

    # Call accounting by explicit scope. The single flattened figure was
    # mislabelled: it summed every discovered artifact (1,720 E0-E15 + 48 E16
    # arm 1 = 1,768) under a key that claimed "e0_e15", while E16 arm 2's 54
    # calls were invisible because no result.json exists for it. Reconciled in
    # results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md.
    calls_e0_e15 = sum(_calls_used(r) for r in records if r["experiment"] != "E16")
    calls_e16_completed = sum(
        _calls_used(r) for r in records if r["experiment"] == "E16" and _is_completed(r)
    )
    calls_e16_incomplete = sum(
        _calls_used(r) for r in records if r["experiment"] == "E16" and not _is_completed(r)
    )
    calls_e16 = calls_e16_completed + calls_e16_incomplete
    calls_total = calls_e0_e15 + calls_e16

    models = sorted({r["model"] for r in records if r.get("model")})
    completed_models = sorted({r["model"] for r in completed if r.get("model")})
    endpoints = sorted({r["endpoint"] for r in records if r.get("endpoint")})
    task_sets = sorted({r["task_set"] for r in records if r.get("task_set")})

    unanswered = [q for q in RESEARCH_QUESTIONS if q["status"] == "unanswered"]
    blocked = [q for q in RESEARCH_QUESTIONS if q["status"] == "blocked"]

    return {
        "project": "EvoAgent",
        "title": "Evolutionary Optimization of AI-Agent Configurations",
        "read_only": True,
        "research_status": "E0-E15 complete; E16 partially executed; documented limitations",
        "completed_artifacts": len(completed),
        "total_artifacts": len(records),
        "incomplete_artifacts": len(incomplete),
        "completed_experiments": len(distinct),
        "distinct_experiments": sorted(distinct),
        # Nothing is blocked from running. E16 arm 1 completed and arm 2 left an
        # artifact; what is unavailable is the cross-model *conclusion*, which is
        # carried by blocked_rq_count / blocked_rqs below. Listing E16 here used
        # to contradict distinct_experiments and completed_artifacts in the same
        # payload.
        "incomplete_experiments": incomplete_experiments,
        "incomplete_count": len(incomplete_experiments),
        "blocked_experiments": [],
        "blocked_count": 0,
        "unanswered_rqs": [
            {"id": q["id"], "question": q["question"], "status_label": q["status_label"]}
            for q in unanswered
        ],
        "unanswered_rq_count": len(unanswered),
        "blocked_rqs": [
            {"id": q["id"], "question": q["question"], "status_label": q["status_label"]}
            for q in blocked
        ],
        "blocked_rq_count": len(blocked),
        "provider_calls": {
            "e0_e15": calls_e0_e15,
            "e16_completed_arm": calls_e16_completed,
            "e16_incomplete_arm": calls_e16_incomplete,
            "e16_total": calls_e16,
            "total": calls_total,
            "scope_note": (
                "Sum of llm_execution.budget_used_calls across every discovered artifact "
                "under results/final/. A failure.json contributes only when no result.json "
                "supersedes it, so a recovered attempt is never counted twice."
            ),
            "reconciliation": (
                "results/final/real_world_audit/remediation/"
                "01_e16_provenance_reconciliation.md"
            ),
        },
        # Correctly scoped to E0-E15 now (it used to also carry E16 arm 1).
        "total_provider_calls_e0_e15": calls_e0_e15,
        "total_provider_calls": calls_total,
        "models": models,
        "completed_models": completed_models,
        "endpoints": endpoints,
        "endpoint_policy": "local_ollama_only_loopback",
        "task_sets": task_sets,
        "test_suite": TEST_SUITE,
        "limitations_headline": [
            "Single-seed descriptive results only; no significance tests were run.",
            "Diversity preservation never triggered, so RQ-S4 is unanswered.",
            E16_STATUS_ONE_LINER,
            "Token totals under cache-ON are unreliable by a documented mechanism.",
        ],
        "sources": {
            "status_matrix": "results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv",
            "synthesis": "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
            "limitations": "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md",
            "e16_reconciliation": (
                "results/final/real_world_audit/remediation/"
                "01_e16_provenance_reconciliation.md"
            ),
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
        # None means "no artifact expected" (e.g. the E16 llama3_2 arm had not
        # been attempted when this inventory was generated), not missing.
        item["paths_exist"] = (
            all((REPOSITORY_ROOT / p).exists() for p in paths) if paths else None
        )
        verified.append(item)

    records = registry.discover()
    completed = [r for r in records if _is_completed(r)]
    # `totals` is the frozen 2026-09-30 snapshot the inventory was generated
    # with (27 artifacts, 1720 calls, e16_status BLOCKED). It stays verbatim as
    # evidence of what was known then; `live_totals` is recomputed from the
    # artifacts on every request so the two can never be confused.
    return {
        "read_only": True,
        "generated": inventory.get("generated"),
        "totals": inventory.get("totals"),
        "totals_note": (
            f"Frozen snapshot generated {inventory.get('generated')}; superseded for "
            "E16 facts by the artifacts. Read live_totals for current figures."
        ),
        "live_totals": {
            "computed_from": "results/final/**/result.json and unsuperseded failure.json",
            "total_artifacts": len(records),
            "completed_artifacts": len(completed),
            "incomplete_artifacts": len(records) - len(completed),
            "provider_calls_e0_e15": sum(
                _calls_used(r) for r in records if r["experiment"] != "E16"
            ),
            "provider_calls_e16": sum(
                _calls_used(r) for r in records if r["experiment"] == "E16"
            ),
            "provider_calls_total": sum(_calls_used(r) for r in records),
            "e16_status": (
                "PARTIALLY_EXECUTED (arm 1 COMPLETED, arm 2 INCOMPLETE; "
                "§25 recovery prepared, not authorized, not executed)"
            ),
        },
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
        "key_measured_results_note": (
            f"Frozen snapshot generated {key_results.get('generated')}; superseded for "
            "E16 facts by the artifacts."
        ),
        "audit_documents": [
            "results/final/final_research/INTEGRITY_AUDIT.md",
            "results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv",
            "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
            "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md",
            (
                "results/final/real_world_audit/remediation/"
                "01_e16_provenance_reconciliation.md"
            ),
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


# -- IFEval / GSM8K case study (2026-10-09/11) -------------------------------
#
# Read from the pilot and case-study artifacts at request time, exactly like
# every other measured number on this dashboard. The narrative source of truth
# is docs/CASE_STUDY_RESULTS.md; this payload exists so the dashboard cannot
# tell a different story than that document.

CASE_STUDY_ARMS = (
    (42, "evolved"),
    (42, "random"),
    (43, "evolved"),
    (43, "random"),
    (44, "evolved"),
    (44, "random"),
)


def _read_json_artifact(relative: str) -> Optional[dict]:
    path = REPOSITORY_ROOT / relative
    if not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return loaded if isinstance(loaded, dict) else None


def _case_study_arm_status(seed: int, arm: str) -> dict:
    """Derive one arm's status from its artifact directory (no guessing)."""

    directory = f"results/case_study/seed_{seed}/{arm}"
    root = REPOSITORY_ROOT / directory
    if not root.is_dir():
        return {
            "seed": seed,
            "arm": arm,
            "status": "NOT STARTED",
            "provider_calls": None,
            "best_fitness": None,
            "directory": directory,
            "source": directory,
        }
    result = _read_json_artifact(f"{directory}/result.json")
    cache = _read_json_artifact(f"{directory}/cache.json")
    state = _read_json_artifact(f"{directory}/state.json")
    provider_calls = len(cache) if cache is not None else None
    if result is not None:
        best = [g.get("best_fitness") for g in result.get("generations", [])]
        best = [float(value) for value in best if value is not None]
        return {
            "seed": seed,
            "arm": arm,
            "status": "COMPLETE",
            "provider_calls": provider_calls,
            "best_fitness": max(best) if best else None,
            "directory": directory,
            "source": f"{directory}/result.json",
        }
    completed = (state or {}).get("completed_evaluations")
    return {
        "seed": seed,
        "arm": arm,
        "status": "INCOMPLETE",
        "provider_calls": provider_calls,
        "completed_evaluations": completed,
        "best_fitness": None,
        "directory": directory,
        "source": directory,
    }


def build_case_study() -> dict:
    """Honest dashboard view of the IFEval/GSM8K case study.

    Every number is read from an artifact at request time and tagged with the
    artifact path it came from. Incomplete arms and untested claims are
    reported as exactly that -- never as a result.
    """

    pilot = _read_json_artifact("results/pilot/pilot_report.json")
    evolution = _read_json_artifact("results/case_study/seed_42/evolved/result.json")
    protocol = _read_json_artifact("results/case_study/seed_42/evolved/config.json")

    pilot_block: dict[str, Any]
    if pilot is None:
        pilot_block = {
            "available": False,
            "source": "results/pilot/pilot_report.json",
            "message": "Pilot artifact not found.",
        }
    else:
        def _arm(benchmark: str, name: str) -> Optional[dict]:
            entry = (pilot.get(benchmark) or {}).get(name)
            if not isinstance(entry, dict):
                return None
            return {
                "n_tasks": entry.get("n_tasks"),
                "mean_score": entry.get("mean_score"),
                "strict_all_correct": entry.get("strict_all_correct"),
                "execution_failures": entry.get("execution_failures"),
            }

        pilot_block = {
            "available": True,
            "source": "results/pilot/pilot_report.json",
            "model": pilot.get("model"),
            "started_at": pilot.get("started_at"),
            "finished_at": pilot.get("finished_at"),
            "ifeval": {"naive": _arm("ifeval", "naive"), "cot": _arm("ifeval", "cot")},
            "gsm8k": {"naive": _arm("gsm8k", "naive"), "cot": _arm("gsm8k", "cot")},
        }

    evolution_block: dict[str, Any]
    if evolution is None:
        evolution_block = {
            "available": False,
            "source": "results/case_study/seed_42/evolved/result.json",
            "message": "Seed-42 evolve-arm result artifact not found.",
        }
    else:
        generations = [
            {
                "generation": generation.get("generation"),
                "best_fitness": generation.get("best_fitness"),
                "average_fitness": generation.get("average_fitness"),
                "diversity": generation.get("diversity"),
                "best_genome": generation.get("best_genome"),
            }
            for generation in evolution.get("generations", [])
        ]
        best_values = [g["best_fitness"] for g in generations if g["best_fitness"] is not None]
        evolution_block = {
            "available": True,
            "source": "results/case_study/seed_42/evolved/result.json",
            "seed": 42,
            "stopped_early": evolution.get("stopped_early"),
            "generations": generations,
            "max_best_fitness": max(best_values) if best_values else None,
            "interpretation": (
                "Generation 0's best genome was the naive seed itself; across "
                "8 generations the best fitness never exceeded it, though the "
                "population mean improved. No held-out evaluation was run and "
                "no claim is tested either way."
            ),
        }

    protocol_block: dict[str, Any]
    if protocol is None:
        protocol_block = {
            "available": False,
            "source": "results/case_study/seed_42/evolved/config.json",
            "message": "Protocol config artifact not found.",
        }
    else:
        keys = (
            "model", "population", "generations", "elite", "tournament_size",
            "mutation_rate", "minibatch", "early_stop", "timeout_seconds",
            "max_tokens", "train_benchmark", "test_benchmark",
        )
        protocol_block = {
            "available": True,
            "source": "results/case_study/seed_42/evolved/config.json",
            "parameters": {key: protocol.get(key) for key in keys},
        }

    arms = [_case_study_arm_status(seed, arm) for seed, arm in CASE_STUDY_ARMS]
    complete_calls = sum(
        arm["provider_calls"] or 0 for arm in arms
        if arm["status"] != "NOT STARTED"
    )

    return {
        "read_only": True,
        "status": (
            "INCOMPLETE — 1 of 3 evolve arms complete, controls partial, "
            "held-out evaluation never run; no pre-registered claim tested "
            "either way"
        ),
        "documented_in": "docs/CASE_STUDY_RESULTS.md",
        "total_provider_calls": complete_calls,
        "pilot": pilot_block,
        "evolution": evolution_block,
        "protocol": protocol_block,
        "arms": arms,
        "root_causes": [
            {
                "title": "Search-space conformance defect",
                "detail": (
                    "The pre-registered space lists system_prompt as searchable, "
                    "but GenomeMutator only toggles three strategy enums and "
                    "temperature (~54 configs); after generation 0 no new prompt "
                    "can enter the population."
                ),
            },
            {
                "title": "128-token output cap truncates length tasks",
                "detail": (
                    "128 tokens is about 90 words; the train split contains 40 "
                    "constraints requiring 100+ words, unsatisfiable for every "
                    "arm equally."
                ),
            },
            {
                "title": "Minibatch noise at n=12",
                "detail": (
                    "Fitness is measured on 12 resampled tasks per generation; "
                    "the final held-out evaluation was designed to arbitrate and "
                    "was never reached."
                ),
            },
        ],
        "claims": [
            {
                "tier": "Primary",
                "claim": "Evolved > naive on held-out IFEval strict, 3 seeds, CI > 0",
                "status": "NOT TESTED",
            },
            {
                "tier": "Secondary",
                "claim": "Evolved vs. hand-crafted prompt",
                "status": "NOT TESTED",
            },
            {
                "tier": "Secondary",
                "claim": "Evolved vs. budget-matched random search",
                "status": "NOT TESTED — controls partial",
            },
            {
                "tier": "Exploratory",
                "claim": "Frozen winner transfers to llama3.2:3b",
                "status": "NOT TESTED",
            },
        ],
    }


# --- ConfigRouter (Review 3 flagship feature) ------------------------------

ROUTER_PLAN = {
    "feature": "ConfigRouter",
    "documented_in": "docs/ROUTER_PLAN.md",
    "domain": "IFEval Instruction-Following Agent",
    "claim": (
        "A router that selects one of 4 agent configurations per instruction "
        "beats the single best configuration selected on the development "
        "partition, at higher constraint-satisfaction accuracy on the held-out "
        "test partition."
    ),
    "split": {
        "search": 150,
        "dev": 250,
        "test": 141,
        "seed": 42,
        "label": "internal holdout (no official IFEval train split exists locally)",
    },
    "provider": {
        "track": "evidence",
        "endpoint": "http://localhost:11434/v1",
        "model": "qwen2.5:1.5b",
        "temperature": 0.3,
        "max_tokens": 512,
    },
    "router": {
        "type": "pure-Python decision tree",
        "max_depth": 3,
        "min_samples_leaf": 12,
        "features_from": "instruction text only (no reference answer)",
    },
    "configs": {
        "prompt_templates": 4,
        "strategy_combinations": 8,
        "candidates": 32,
        "finalists": 4,
    },
    "statistics": [
        "paired bootstrap 95% CI (10,000 replicates, unit = question)",
        "exact McNemar test",
        "win / loss / tie counts",
        "oracle upper bound (non-deployable)",
    ],
    "demo": {
        "track": "demo",
        "provider": "Groq",
        "model": "openai/gpt-oss-20b",
        "note": "demo only — separate from the local evidence track",
    },
}


def build_router() -> dict:
    """Honest dashboard view of the ConfigRouter experiment.

    When the experiment has not been executed, the report artifact is absent
    and this returns status ``PREPARED / NOT EXECUTED`` with the frozen plan
    parameters — never a fabricated number. Every measured figure is read
    from ``results/router/*.json`` at request time and tagged with its path.
    """

    split = _read_json_artifact("results/router/split.json")
    report = _read_json_artifact("results/router/router_report.json")
    pool = _read_json_artifact("results/router/candidate_pool.json")
    router = _read_json_artifact("results/router/router.json")
    meta = _read_json_artifact("results/router/router_meta.json")

    split_block: dict[str, Any]
    if split is None:
        split_block = {
            "available": False,
            "source": "results/router/split.json",
            "message": "Split manifest not found; run scripts/create_ifeval_split.py.",
        }
    else:
        partitions = split.get("partitions", {})
        split_block = {
            "available": True,
            "source": "results/router/split.json",
            "seed": split.get("seed"),
            "total_tasks": split.get("total_tasks"),
            "label": split.get("label"),
            "hash": split.get("hash"),
            "created_at": split.get("created_at"),
            "partitions": {
                name: block.get("n")
                for name, block in partitions.items()
            },
        }

    pool_block: dict[str, Any]
    if pool is None:
        pool_block = {
            "available": False,
            "source": "results/router/candidate_pool.json",
            "message": "Candidate pool not evaluated yet.",
        }
    else:
        selected = pool.get("selected_configs", [])
        pool_block = {
            "available": True,
            "source": "results/router/candidate_pool.json",
            "candidate_count": len(pool.get("all_candidates", [])),
            "selected_config_ids": [c.get("config_id") for c in selected],
            "selected_count": len(selected),
            "selection_rationale": pool.get("selection_rationale"),
        }

    router_block: dict[str, Any]
    if router is None:
        router_block = {
            "available": False,
            "source": "results/router/router.json",
            "message": "Router not trained yet.",
        }
    else:
        tree = router.get("tree", {})
        router_block = {
            "available": True,
            "source": "results/router/router.json",
            "class_names": router.get("class_names"),
            "fallback_config_id": router.get("fallback_config_id"),
            "feature_count": len(router.get("feature_names", [])),
            "max_depth": tree.get("max_depth"),
            "min_samples_leaf": tree.get("min_samples_leaf"),
            "n_samples_train": tree.get("n_samples_train"),
        }

    report_block: dict[str, Any]
    if report is None:
        report_block = {
            "available": False,
            "source": "results/router/router_report.json",
            "message": "Held-out test evaluation not run.",
        }
    else:
        report_block = {
            "available": True,
            "source": "results/router/router_report.json",
            "fixed_accuracy": report.get("fixed_accuracy"),
            "dynamic_accuracy": report.get("dynamic_accuracy"),
            "random_accuracy": report.get("random_accuracy"),
            "oracle_accuracy": report.get("oracle_accuracy"),
            "bootstrap_ci": report.get("bootstrap_ci"),
            "mcnemar_p_value": report.get("mcnemar_p_value"),
            "win_loss_tie": report.get("win_loss_tie"),
            "best_fixed_id": report.get("best_fixed_id"),
            "total_calls": report.get("total_calls"),
            "n_test_tasks": len(report.get("test_task_ids", [])),
        }

    if report is None:
        status = (
            "PREPARED / NOT EXECUTED — plan frozen "
            "(docs/ROUTER_PLAN.md), split created, gate closed; no provider "
            "calls made and no result reported yet"
        )
        verdict = "NOT TESTED"
    else:
        ci = report.get("bootstrap_ci") or [None, None]
        lower = ci[0]
        if lower is None:
            verdict = "INCONCLUSIVE"
        elif lower > 0:
            verdict = "POSITIVE"
        elif ci[1] is not None and ci[1] <= 0:
            verdict = "NEGATIVE"
        else:
            verdict = "INCONCLUSIVE"
        status = f"EXECUTED — pre-registered decision: {verdict}"

    executed_block: dict[str, Any]
    if meta is None:
        executed_block = {
            "available": False,
            "source": "results/router/router_meta.json",
            "message": "Execution metadata not found.",
        }
    else:
        executed_block = {
            "available": True,
            "source": "results/router/router_meta.json",
            "design": meta.get("design"),
            "provider": meta.get("provider"),
            "model": meta.get("model"),
            "base_url": meta.get("base_url"),
            "dev_partition": meta.get("dev_partition"),
            "dev_samples": meta.get("dev_samples"),
            "dev_limit": meta.get("dev_limit"),
            "test_samples": meta.get("test_samples"),
            "amendment": meta.get("amendment"),
            "provider_amendment": meta.get("provider_amendment"),
            "config_ids": meta.get("config_ids"),
        }

    return {
        "read_only": True,
        "status": status,
        "decision": verdict if report is not None else "NOT TESTED",
        "documented_in": "docs/ROUTER_PLAN.md",
        "authorization": (
            "docs/authorization.md §26 (AUTHORIZED in-session; reduced design §26.4)"
            if report is not None
            else "docs/authorization.md §26 (AUTHORIZED in-session; run in progress)"
        ),
        "plan": ROUTER_PLAN,
        "executed": executed_block,
        "split": split_block,
        "pool": pool_block,
        "router": router_block,
        "report": report_block,
        "test_suite": TEST_SUITE,
    }
