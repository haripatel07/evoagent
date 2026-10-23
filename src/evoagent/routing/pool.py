"""
Candidate configuration pool management for ConfigRouter.

Builds a diverse pool of configurations, evaluates them, and selects
a top-k set with behavioral complementarity.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.benchmarks.loader import load_benchmark
from evoagent.benchmarks.task import BenchmarkTask


# Versioned prompt templates (hand-authored, not evolved)
PROMPT_TEMPLATES = {
    "template_v1_basic": (
        "You are a helpful assistant. Follow the user's instructions precisely."
    ),
    "template_v2_structured": (
        "You are a precise instruction-following assistant. "
        "Produce output that satisfies every constraint."
    ),
    "template_v3_selfcheck": (
        "You are a careful instruction-following assistant. "
        "Plan your response, then verify each constraint before finalizing."
    ),
    "template_v4_minimal": (
        "Follow the instruction. Output only the required result."
    ),
}

STRATEGY_COMBOS = [
    {"planning": p, "reasoning": r, "verification": v}
    for p in (PlanningStrategy.DIRECT, PlanningStrategy.PLAN_FIRST)
    for r in (ReasoningStrategy.CONCISE, ReasoningStrategy.STRUCTURED)
    for v in (VerificationStrategy.NONE, VerificationStrategy.SELF_CHECK)
]


@dataclass(frozen=True)
class CandidateConfig:
    """A candidate configuration with its genome and provenance."""

    config_id: str
    genome: AgentGenome
    template_id: str
    strategy_combo: dict  # planning, reasoning, verification
    temperature: float
    max_tokens: int


def build_candidate_pool(
    model: str = "qwen2.5:1.5b",
    temperature: float = 0.3,
    max_tokens: int = 512,
) -> list[CandidateConfig]:
    """
    Build the full candidate configuration pool.

    Returns 32 candidates: 4 templates × 8 strategy combos × 1 temperature.
    """
    pool = []
    for template_id, template_text in PROMPT_TEMPLATES.items():
        for combo in STRATEGY_COMBOS:
            config_id = f"{template_id}__{combo['planning'].value}__{combo['reasoning'].value}__{combo['verification'].value}"
            genome = AgentGenome(
                model=model,
                system_prompt=PROMPT_TEMPLATES[template_id],
                planning_strategy=combo["planning"],
                reasoning_strategy=combo["reasoning"],
                verification_strategy=combo["verification"],
                temperature=temperature,
                max_tokens=max_tokens,
            )
            pool.append(CandidateConfig(
                config_id=config_id,
                genome=genome,
                template_id=template_id,
                strategy_combo=combo,
                temperature=temperature,
                max_tokens=max_tokens,
            ))
    return pool


@dataclass
class ConfigScore:
    """Evaluation result for a configuration on a task set."""

    config_id: str
    mean_score: float
    strict_accuracy: float
    per_task_scores: list[float]
    task_ids: list[str]


def _disagreement_rate(scores_a: list[float], scores_b: list[float]) -> float:
    """Compute fraction of tasks where two configs disagree on correctness."""
    if len(scores_a) != len(scores_b):
        return 0.0
    disagreements = sum(1 for a, b in zip(scores_a, scores_b)
                        if (a > 0) != (b > 0))
    return disagreements / len(scores_a) if scores_a else 0.0


def select_top_k_diverse(
    candidates: list[CandidateConfig],
    scores: dict[str, ConfigScore],
    k: int = 4,
    min_disagreement: float = 0.15,
) -> list[CandidateConfig]:
    """
    Select top-k configurations by accuracy with behavioral diversity.

    Greedy selection: start with highest-accuracy config, then iteratively
    add the highest-accuracy remaining config that has sufficient
    per-question disagreement with all already-selected configs.
    """
    if not candidates:
        return []

    # Sort by accuracy descending
    candidate_scores = [
        (c, scores.get(c.config_id))
        for c in candidates
        if c.config_id in scores
    ]
    candidate_scores.sort(key=lambda x: x[1].mean_score if x[1] else -1, reverse=True)

    if not candidate_scores:
        return []

    selected = [candidate_scores[0][0]]

    for candidate, score in candidate_scores[1:]:
        if len(selected) >= k:
            break

        if score is None:
            continue

        # Check complementarity with already selected
        diverse = True
        for sel in selected:
            sel_score = scores.get(sel.config_id)
            if sel_score is None:
                continue
            if _disagreement_rate(score.per_task_scores, sel_score.per_task_scores) < min_disagreement:
                diverse = False
                break

        if diverse:
            selected.append(candidate)

    return selected


@dataclass
class CandidatePoolResult:
    """Result of candidate pool evaluation and selection."""

    all_candidates: list[CandidateConfig]
    search_scores: dict[str, ConfigScore]
    dev_scores: dict[str, ConfigScore]
    selected_configs: list[CandidateConfig]
    selection_rationale: str


def save_candidate_pool(result: CandidatePoolResult, path: Path) -> None:
    """Save candidate pool results to JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def _candidate_dict(c: CandidateConfig) -> dict:
        return {
            "config_id": c.config_id,
            "template_id": c.template_id,
            "model": c.genome.model if c.genome is not None else None,
            "system_prompt": (
                c.genome.system_prompt if c.genome is not None else None
            ),
            "strategy_combo": {
                "planning": c.strategy_combo["planning"].value
                if hasattr(c.strategy_combo["planning"], "value")
                else c.strategy_combo["planning"],
                "reasoning": c.strategy_combo["reasoning"].value
                if hasattr(c.strategy_combo["reasoning"], "value")
                else c.strategy_combo["reasoning"],
                "verification": c.strategy_combo["verification"].value
                if hasattr(c.strategy_combo["verification"], "value")
                else c.strategy_combo["verification"],
            },
            "temperature": c.temperature,
            "max_tokens": c.max_tokens,
        }

    data = {
        "all_candidates": [_candidate_dict(c) for c in result.all_candidates],
        "search_scores": {
            cid: {
                "mean_score": s.mean_score,
                "strict_accuracy": s.strict_accuracy,
                "per_task_scores": s.per_task_scores,
                "task_ids": s.task_ids,
            }
            for cid, s in result.search_scores.items()
        },
        "dev_scores": {
            cid: {
                "mean_score": s.mean_score,
                "strict_accuracy": s.strict_accuracy,
                "per_task_scores": s.per_task_scores,
                "task_ids": s.task_ids,
            }
            for cid, s in result.dev_scores.items()
        },
        "selected_configs": [_candidate_dict(c) for c in result.selected_configs],
        "selection_rationale": result.selection_rationale,
    }
    with path.open("w") as f:
        json.dump(data, f, indent=2)


def _candidate_from_dict(c: dict) -> CandidateConfig:
    """Reconstruct a CandidateConfig (including genome) from a JSON dict."""
    template_id = c["template_id"]
    system_prompt = c.get("system_prompt") or PROMPT_TEMPLATES.get(
        template_id, PROMPT_TEMPLATES["template_v1_basic"]
    )
    combo = {
        "planning": PlanningStrategy(c["strategy_combo"]["planning"]),
        "reasoning": ReasoningStrategy(c["strategy_combo"]["reasoning"]),
        "verification": VerificationStrategy(c["strategy_combo"]["verification"]),
    }
    model = c.get("model") or "qwen2.5:1.5b"
    genome = AgentGenome(
        model=model,
        system_prompt=system_prompt,
        planning_strategy=combo["planning"],
        reasoning_strategy=combo["reasoning"],
        verification_strategy=combo["verification"],
        temperature=c["temperature"],
        max_tokens=c["max_tokens"],
    )
    return CandidateConfig(
        config_id=c["config_id"],
        genome=genome,
        template_id=template_id,
        strategy_combo=combo,
        temperature=c["temperature"],
        max_tokens=c["max_tokens"],
    )


def load_candidate_pool(path: Path) -> CandidatePoolResult:
    """Load candidate pool results from JSON (genomes reconstructed)."""
    with path.open() as f:
        data = json.load(f)

    candidates = [_candidate_from_dict(c) for c in data["all_candidates"]]
    selected_ids = {c["config_id"] for c in data["selected_configs"]}

    def parse_scores(score_dict: dict) -> dict:
        return {
            cid: ConfigScore(
                config_id=cid,
                mean_score=s["mean_score"],
                strict_accuracy=s["strict_accuracy"],
                per_task_scores=s["per_task_scores"],
                task_ids=s["task_ids"],
            )
            for cid, s in score_dict.items()
        }

    return CandidatePoolResult(
        all_candidates=candidates,
        search_scores=parse_scores(data["search_scores"]),
        dev_scores=parse_scores(data["dev_scores"]),
        selected_configs=[c for c in candidates if c.config_id in selected_ids],
        selection_rationale=data["selection_rationale"],
    )