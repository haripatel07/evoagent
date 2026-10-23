#!/usr/bin/env python3
"""
Demo-track re-fit for the ConfigRouter live demo (Groq).

This script is **demo infrastructure, not evidence**. It runs a small subset of
configurations over a small calibration set on the demo provider to produce a
*usable router* for the interactive demo:

    results/router/candidate_pool_demo.json
    results/router/router_demo.json

The evidence track (local Ollama, frozen split, pre-registered claim) is produced
only by the gated `scripts/run_router_experiment.py`. The two tracks never mix:
the demo pages label cached responses CACHED REPLAY and make no scientific claim.

Usage:
    python scripts/run_demo_refit.py --check
    python scripts/run_demo_refit.py --authorize "<exact §26.2 string>"

Environment:
    GROQ_API_KEY            (required for live calls)
    EVOAGENT_DEMO_BASE_URL  (default https://api.groq.com/openai/v1)
    EVOAGENT_DEMO_MODEL     (default openai/gpt-oss-20b)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.routing.pool import (
    CandidatePoolResult,
    ConfigScore,
    build_candidate_pool,
    select_top_k_diverse,
    save_candidate_pool,
)
from evoagent.routing.router import ConfigRouter, build_training_data

DEMO_POOL_PATH = Path("results/router/candidate_pool_demo.json")
DEMO_ROUTER_PATH = Path("results/router/router_demo.json")
DEMO_META_PATH = Path("results/router/router_demo_meta.json")

# Demo-track gate (must match docs/authorization.md §26.2)
DEMO_REFIT_CONFIRMATION = (
    "I authorize the ConfigRouter demo re-fit on Groq: demo-track only, "
    "no evidence claim, cache-backed, artifacts written to "
    "results/router/router_demo.json and results/router/candidate_pool_demo.json. "
    "Exact string required."
)

DEMO_REFIT_AUTHORIZATION_GRANTED = False


def _refuse(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    sys.exit(code)


def _check_authorization(args) -> None:
    if not DEMO_REFIT_AUTHORIZATION_GRANTED:
        _refuse(
            "DEMO_REFIT_AUTHORIZATION_GRANTED is False. Flip it to True in the "
            "session that runs this script and pass the exact confirmation "
            "string via --authorize. See docs/authorization.md §26.2."
        )
    if args.authorize != DEMO_REFIT_CONFIRMATION:
        print("Authorization string mismatch. Exact string required:", file=sys.stderr)
        print(DEMO_REFIT_CONFIRMATION, file=sys.stderr)
        sys.exit(1)


def _load_calibration_tasks(limit: int) -> list:
    """Load a small, deterministic calibration set (first N IFEval test tasks)."""
    tasks = load_benchmark("benchmarks/ifeval_test.yaml")
    return tasks[:limit]


def evaluate_candidate(
    executor,
    evaluator: Evaluator,
    candidate,
    tasks: list,
    seed: int = 42,
) -> ConfigScore:
    """Score one candidate on the calibration tasks."""
    per_task_scores = []
    task_ids = []
    for task in tasks:
        result = executor.execute(f"demo_{candidate.config_id}", candidate.genome, task, seed=seed)
        if result.success:
            per_task_scores.append(evaluator.evaluate(result, task).score)
        else:
            per_task_scores.append(0.0)
        task_ids.append(task.id)
    mean = sum(per_task_scores) / len(per_task_scores) if per_task_scores else 0.0
    strict = (
        sum(1 for s in per_task_scores if s >= 1.0) / len(per_task_scores)
        if per_task_scores
        else 0.0
    )
    return ConfigScore(
        config_id=candidate.config_id,
        mean_score=mean,
        strict_accuracy=strict,
        per_task_scores=per_task_scores,
        task_ids=task_ids,
    )


def run_refit(
    executor,
    evaluator: Evaluator,
    tasks: list,
    model: str,
    temperature: float = 0.3,
    max_tokens: int = 512,
    k: int = 4,
    min_disagreement: float = 0.15,
) -> tuple[CandidatePoolResult, ConfigRouter, dict]:
    """
    Run the demo re-fit: evaluate the pool, select top-k, train a router.

    Returns (pool_result, router, meta). Pure with respect to the executor,
    so it can be exercised with a deterministic fake in tests.
    """
    candidates = build_candidate_pool(
        model=model, temperature=temperature, max_tokens=max_tokens
    )

    calib_scores: dict[str, ConfigScore] = {}
    for candidate in candidates:
        calib_scores[candidate.config_id] = evaluate_candidate(
            executor, evaluator, candidate, tasks
        )

    selected = select_top_k_diverse(
        candidates=candidates,
        scores=calib_scores,
        k=k,
        min_disagreement=min_disagreement,
    )
    if not selected:
        # No diversity survived selection; fall back to the single best config.
        best = max(
            candidates,
            key=lambda c: calib_scores[c.config_id].mean_score,
        )
        selected = [best]

    config_ids = [c.config_id for c in selected]
    best_fixed_id = max(config_ids, key=lambda cid: calib_scores[cid].mean_score)

    X, y = build_training_data(tasks, calib_scores, config_ids, best_fixed_id)

    router = ConfigRouter.train(
        X=X,
        y=y,
        class_names=config_ids,
        max_depth=3,
        min_samples_leaf=4,
        fallback_config_id=best_fixed_id,
    )

    pool_result = CandidatePoolResult(
        all_candidates=candidates,
        search_scores={},
        dev_scores=calib_scores,
        selected_configs=selected,
        selection_rationale=(
            f"DEMO TRACK (Groq {model}); calibration set n={len(tasks)}; "
            f"selected {len(selected)} of {len(candidates)} with "
            f"min disagreement {min_disagreement}. Not evidence."
        ),
    )

    meta = {
        "track": "demo",
        "not_evidence": True,
        "model": model,
        "calibration_tasks": [t.id for t in tasks],
        "config_ids": config_ids,
        "best_fixed_id": best_fixed_id,
        "fallback_config_id": best_fixed_id,
        "train_samples": int(len(y)),
    }
    return pool_result, router, meta


def _get_executor():
    """Build the Groq demo executor (mirrors src/evoagent/routing/demo_app.py)."""
    from evoagent.routing.demo_app import _init_executor

    return _init_executor()


def cmd_check(args) -> int:
    """Plan-only: report the pool and planned call count. No provider calls."""
    tasks = _load_calibration_tasks(args.tasks)
    candidates = build_candidate_pool(model=args.model)
    calls = len(candidates) * len(tasks)
    print("ConfigRouter demo re-fit — PLAN ONLY (no provider calls)")
    print(f"  model:            {args.model}")
    print(f"  candidates:       {len(candidates)}")
    print(f"  calibration set:  {len(tasks)} tasks")
    print(f"  planned calls:    {calls} (cache-backed; resumable)")
    print(f"  would write:      {DEMO_POOL_PATH}, {DEMO_ROUTER_PATH}")
    print("  gate:             CLOSED (DEMO_REFIT_AUTHORIZATION_GRANTED=False)")
    return 0


def cmd_run(args) -> int:
    """Execute the demo re-fit (requires authorization)."""
    _check_authorization(args)

    tasks = _load_calibration_tasks(args.tasks)
    print(f"Demo re-fit: {len(tasks)} calibration tasks")

    executor = _get_executor()
    evaluator = Evaluator()

    pool_result, router, meta = run_refit(
        executor=executor,
        evaluator=evaluator,
        tasks=tasks,
        model=args.model,
        k=args.k,
    )

    save_candidate_pool(pool_result, DEMO_POOL_PATH)
    router.save(DEMO_ROUTER_PATH)
    DEMO_META_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DEMO_META_PATH.open("w") as f:
        json.dump(meta, f, indent=2)

    print(f"Selected configs: {meta['config_ids']}")
    print(f"Best-fixed (fallback): {meta['best_fixed_id']}")
    print("Wrote:")
    print(f"  {DEMO_POOL_PATH}")
    print(f"  {DEMO_ROUTER_PATH}")
    print(f"  {DEMO_META_PATH}")
    print("Reminder: this is demo infrastructure, not evidence.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ConfigRouter demo-track re-fit (Groq)")
    parser.add_argument("--authorize", default=None, help="Exact §26.2 confirmation string")
    parser.add_argument("--check", action="store_true", help="Plan only; no provider calls")
    parser.add_argument("--tasks", type=int, default=12, help="Calibration set size")
    parser.add_argument("--k", type=int, default=4, help="Finalists to keep")
    parser.add_argument(
        "--model",
        default=None,
        help="Demo model id (defaults to EVOAGENT_DEMO_MODEL / openai/gpt-oss-20b)",
    )
    args = parser.parse_args()

    if args.model is None:
        import os

        args.model = os.environ.get("EVOAGENT_DEMO_MODEL", "openai/gpt-oss-20b")

    if args.check:
        return cmd_check(args)
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
