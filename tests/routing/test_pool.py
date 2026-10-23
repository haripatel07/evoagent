"""Candidate pool construction, selection, and persistence tests."""

from __future__ import annotations

from pathlib import Path

from evoagent.routing.pool import (
    PROMPT_TEMPLATES,
    STRATEGY_COMBOS,
    CandidateConfig,
    CandidatePoolResult,
    ConfigScore,
    build_candidate_pool,
    load_candidate_pool,
    save_candidate_pool,
    select_top_k_diverse,
)


def _score(config_id: str, mean: float, correctness: list[bool]) -> ConfigScore:
    scores = [1.0 if c else 0.0 for c in correctness]
    return ConfigScore(
        config_id=config_id,
        mean_score=mean,
        strict_accuracy=mean,
        per_task_scores=scores,
        task_ids=[f"t{i}" for i in range(len(correctness))],
    )


def test_pool_has_32_unique_configs() -> None:
    pool = build_candidate_pool()
    ids = [c.config_id for c in pool]
    assert len(pool) == 4 * 8 == 32
    assert len(set(ids)) == 32


def test_pool_matches_templates_and_combos() -> None:
    pool = build_candidate_pool()
    assert len(PROMPT_TEMPLATES) == 4
    assert len(STRATEGY_COMBOS) == 8
    for c in pool:
        assert c.template_id in PROMPT_TEMPLATES
        assert c.genome.system_prompt == PROMPT_TEMPLATES[c.template_id]


def test_pool_wires_max_tokens_and_temperature() -> None:
    pool = build_candidate_pool(temperature=0.3, max_tokens=512)
    for c in pool:
        assert c.genome.max_tokens == 512
        assert c.max_tokens == 512
        assert c.temperature == 0.3
        assert c.genome.temperature == 0.3


def test_select_top_k_prefers_accuracy() -> None:
    pool = build_candidate_pool()
    scores = {}
    for i, c in enumerate(pool):
        # Make scores strictly ordered so the top are unambiguous.
        scores[c.config_id] = _score(c.config_id, float(i) / 100.0, [True, False])
    # Force diversity to be satisfiable by making correctness disagree.
    for i, c in enumerate(pool):
        if i % 2 == 0:
            scores[c.config_id] = _score(c.config_id, float(i) / 100.0, [True, True])
        else:
            scores[c.config_id] = _score(c.config_id, float(i) / 100.0, [False, False])

    selected = select_top_k_diverse(pool, scores, k=2, min_disagreement=0.5)
    assert len(selected) >= 1
    # Highest-accuracy candidate is always included first.
    best = max(scores.values(), key=lambda s: s.mean_score)
    assert selected[0].config_id == best.config_id


def test_select_returns_at_most_k() -> None:
    pool = build_candidate_pool()
    scores = {c.config_id: _score(c.config_id, 0.5, [True, False, True]) for c in pool}
    selected = select_top_k_diverse(pool, scores, k=3, min_disagreement=0.15)
    assert len(selected) <= 3


def test_select_empty_pool() -> None:
    assert select_top_k_diverse([], {}, k=4) == []


def test_save_load_round_trip_reconstructs_genomes(tmp_path: Path) -> None:
    pool = build_candidate_pool()
    result = CandidatePoolResult(
        all_candidates=pool,
        search_scores={c.config_id: _score(c.config_id, 0.4, [True, False, True]) for c in pool},
        dev_scores={c.config_id: _score(c.config_id, 0.6, [True, True, False]) for c in pool},
        selected_configs=pool[:4],
        selection_rationale="unit-test",
    )
    path = tmp_path / "pool.json"
    save_candidate_pool(result, path)
    loaded = load_candidate_pool(path)

    assert len(loaded.all_candidates) == 32
    assert len(loaded.selected_configs) == 4
    first = loaded.all_candidates[0]
    assert isinstance(first.genome, type(pool[0].genome))
    assert first.genome.system_prompt == pool[0].genome.system_prompt
    assert first.genome.max_tokens == 512
    # Scores are preserved for downstream training.
    assert loaded.dev_scores[pool[0].config_id].per_task_scores == [1.0, 1.0, 0.0]


def test_candidate_config_carries_strategy_combo() -> None:
    pool = build_candidate_pool()
    has_plan_first = any(
        c.strategy_combo["planning"].value == "plan_first" for c in pool
    )
    assert has_plan_first
