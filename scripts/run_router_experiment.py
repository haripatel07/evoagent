#!/usr/bin/env python3
"""
Gated driver for ConfigRouter experiment.

Stages:
  pool    - Build candidate pool, evaluate on search subset, select top-4
  train   - Train router on dev set, select best-fixed baseline
  eval    - Run locked evaluation on test set
  report  - Generate report from cached evaluation matrix

All stages are cache-backed, budget-guarded, and resumable.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from evoagent.agents.genome import AgentGenome
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.routing.features import extract_features, feature_names
from evoagent.routing.pool import (
    CandidateConfig,
    ConfigScore,
    build_candidate_pool,
    select_top_k_diverse,
    CandidatePoolResult,
    save_candidate_pool,
)
from evoagent.routing.router import ConfigRouter, build_training_data
from evoagent.routing.report import RouterReport, generate_report
from evoagent.benchmarks.task import BenchmarkTask

# Gate confirmation (must match docs/authorization.md)
ROUTER_CONFIRMATION = (
    "I authorize this exact ConfigRouter experiment on IFEval: "
    "search 150, dev 250, test 141, 4 configs, local Ollama qwen2.5:1.5b, "
    "512 tokens, temp 0.3, depth-3 tree, min-leaf 12, internal holdout split. "
    "No test-set tuning. Exact string required."
)

# Authorization gate. Ships CLOSED in the committed tree; a session opens it by
# exporting ROUTER_AUTHORIZATION_GRANTED=1 in the shell that runs the driver
# (see docs/authorization.md §26). Each stage re-reads this, so the variable
# must be present while every stage runs.
ROUTER_AUTHORIZATION_GRANTED = os.environ.get("ROUTER_AUTHORIZATION_GRANTED") == "1"


def _refuse(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    sys.exit(code)


def _check_authorization(args) -> None:
    """Verify gate and confirmation string."""
    if not ROUTER_AUTHORIZATION_GRANTED:
        _refuse(
            "ROUTER_AUTHORIZATION_GRANTED is False. "
            "Set it to True in this script and provide the exact confirmation string "
            "via --authorize. See docs/authorization.md §Router Experiment."
        )

    if args.authorize != ROUTER_CONFIRMATION:
        print("Authorization string mismatch. Exact string required:", file=sys.stderr)
        print(ROUTER_CONFIRMATION, file=sys.stderr)
        sys.exit(1)


def _load_split() -> dict:
    path = Path("results/router/split.json")
    with path.open() as f:
        return json.load(f)


def _load_tasks(partition: str) -> list:
    """Load tasks for a partition from the split manifest."""
    split = _load_split()
    ids = set(split["partitions"][partition]["ids"])

    # Load all IFEval tasks
    from evoagent.benchmarks.loader import load_benchmark
    tasks = load_benchmark("benchmarks/ifeval_train.yaml")
    test_tasks = load_benchmark("benchmarks/ifeval_test.yaml")
    all_tasks = tasks + test_tasks

    return [t for t in all_tasks if t.id in ids]


def _get_executor() -> LLMExecutor:
    """Create LLMExecutor from environment (local Ollama)."""
    from evoagent.llm.config import LLMExecutionConfig

    execution = LLMExecutionConfig(
        max_calls=20000,
        max_retries=2,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path="results/router/cache.json",
        timeout_seconds=60.0,
    )
    return LLMExecutor.from_env(execution=execution)


def _evaluate_config(
    executor: LLMExecutor,
    evaluator: Evaluator,
    config,
    tasks: list,
    seed: int = 42,
) -> ConfigScore:
    """Evaluate a single configuration on a task list."""
    per_task_scores = []
    task_ids = []

    for task in tasks:
        result = executor.execute(f"config_{config.config_id}", config.genome, task, seed=seed)
        if result.success:
            eval_result = evaluator.evaluate(result, task)
            per_task_scores.append(eval_result.score)
        else:
            per_task_scores.append(0.0)
        task_ids.append(task.id)

    mean_score = sum(per_task_scores) / len(per_task_scores) if per_task_scores else 0.0
    strict_acc = sum(1 for s in per_task_scores if s >= 1.0) / len(per_task_scores) if per_task_scores else 0.0

    return ConfigScore(
        config_id=config.config_id,
        mean_score=mean_score,
        strict_accuracy=strict_acc,
        per_task_scores=per_task_scores,
        task_ids=task_ids,
    )


def cmd_pool(args) -> int:
    """Build candidate pool and evaluate on search partition."""
    _check_authorization(args)

    search_tasks = _load_tasks("search")
    print(f"Search partition: {len(search_tasks)} tasks")

    executor = _get_executor()
    evaluator = Evaluator()

    # Build full candidate pool (32 configs)
    candidates = build_candidate_pool(
        model="qwen2.5:1.5b",
        temperature=0.3,
        max_tokens=512,
    )
    print(f"Built {len(candidates)} candidate configurations")

    # Evaluate all candidates on search set
    search_scores = {}
    for i, candidate in enumerate(candidates):
        print(f"  [{i+1}/{len(candidates)}] Evaluating {candidate.config_id}...")
        score = _evaluate_config(executor, evaluator, candidate, search_tasks)
        search_scores[candidate.config_id] = score
        print(f"    mean={score.mean_score:.4f}, strict={score.strict_accuracy:.4f}")

    # Select top ~12 by accuracy for dev evaluation
    sorted_candidates = sorted(
        candidates,
        key=lambda c: search_scores.get(c.config_id, ConfigScore(c.config_id, 0, 0, [], [])).mean_score,
        reverse=True,
    )
    top_candidates = sorted_candidates[:12]

    # Evaluate top candidates on dev set
    dev_tasks = _load_tasks("dev")
    print(f"Dev partition: {len(dev_tasks)} tasks")

    dev_scores = {}
    for i, candidate in enumerate(top_candidates):
        print(f"  [{i+1}/{len(top_candidates)}] Dev eval {candidate.config_id}...")
        score = _evaluate_config(executor, evaluator, candidate, dev_tasks)
        dev_scores[candidate.config_id] = score
        print(f"    mean={score.mean_score:.4f}, strict={score.strict_accuracy:.4f}")

    # Select top-4 with diversity
    selected = select_top_k_diverse(
        candidates=top_candidates,
        scores=dev_scores,
        k=4,
        min_disagreement=0.15,
    )

    print(f"Selected {len(selected)} configurations:")
    for c in selected:
        s = dev_scores[c.config_id]
        print(f"  {c.config_id}: mean={s.mean_score:.4f}, strict={s.strict_accuracy:.4f}")

    # Build result
    result = CandidatePoolResult(
        all_candidates=candidates,
        search_scores=search_scores,
        dev_scores=dev_scores,
        selected_configs=selected,
        selection_rationale=(
            f"Top {len(top_candidates)} by search accuracy; "
            f"selected {len(selected)} with min disagreement 0.15"
        ),
    )

    # Save
    save_candidate_pool(result, Path("results/router/candidate_pool.json"))
    print("Saved candidate pool to results/router/candidate_pool.json")
    return 0


def cmd_train(args) -> int:
    """Train router on dev set and select best-fixed baseline."""
    _check_authorization(args)

    # Load candidate pool
    from evoagent.routing.pool import load_candidate_pool
    pool = load_candidate_pool(Path("results/router/candidate_pool.json"))
    selected = pool.selected_configs
    config_ids = [c.config_id for c in selected]

    # Load dev tasks
    dev_tasks = _load_tasks("dev")

    # Load dev scores (already computed in pool stage)
    dev_scores = pool.dev_scores

    # Select best-fixed baseline on dev
    best_fixed_id = max(config_ids, key=lambda cid: dev_scores[cid].mean_score)
    print(f"Best-fixed baseline (dev): {best_fixed_id}")

    # Build training data (ties resolved to the dev-selected global best)
    X, y = build_training_data(dev_tasks, dev_scores, config_ids, best_fixed_id)

    # Train router
    from evoagent.routing.features import feature_names
    router = ConfigRouter.train(
        X=X,
        y=y,
        class_names=config_ids,
        feature_names=feature_names(),
        max_depth=3,
        min_samples_leaf=12,
        fallback_config_id=best_fixed_id,
    )

    # Save router
    router.save(Path("results/router/router.json"))
    print(f"Router saved (fallback: {best_fixed_id})")

    # Save training metadata
    meta = {
        "config_ids": config_ids,
        "best_fixed_id": best_fixed_id,
        "feature_names": feature_names(),
        "train_samples": len(y),
        "fallback_config_id": best_fixed_id,
        "split_hash": _load_split()["hash"],
    }
    with Path("results/router/router_meta.json").open("w") as f:
        json.dump(meta, f, indent=2)

    return 0


def cmd_eval(args) -> int:
    """Run locked evaluation on test set."""
    _check_authorization(args)

    # Load router and config IDs
    router = ConfigRouter.load(Path("results/router/router.json"))
    with Path("results/router/router_meta.json").open() as f:
        meta = json.load(f)
    config_ids = meta["config_ids"]
    best_fixed_id = meta["best_fixed_id"]

    # Load test tasks
    test_tasks = _load_tasks("test")
    print(f"Test partition: {len(test_tasks)} tasks")

    executor = _get_executor()
    evaluator = Evaluator()

    # Load the candidate pool once (genomes reconstructed for execution)
    from evoagent.routing.pool import load_candidate_pool
    pool = load_candidate_pool(Path("results/router/candidate_pool.json"))
    candidates_by_id = {c.config_id: c for c in pool.all_candidates}

    # Evaluate all 4 configs on test
    config_scores = {}
    for cid in config_ids:
        candidate = candidates_by_id[cid]
        score = _evaluate_config(executor, evaluator, candidate, test_tasks)
        config_scores[cid] = score.per_task_scores
        print(f"  {cid}: mean={score.mean_score:.4f}, strict={score.strict_accuracy:.4f}")

    # Get router choices per test task
    dynamic_choices = []
    for task in test_tasks:
        decision = router.route_task(task)
        dynamic_choices.append(decision.config_id)

    # Generate report
    report = generate_report(
        test_tasks=test_tasks,
        config_ids=config_ids,
        config_scores=config_scores,
        best_fixed_id=best_fixed_id,
        dynamic_config_per_task=dynamic_choices,
    )

    report.save(Path("results/router/router_report.json"))
    print("Report saved to results/router/router_report.json")
    print(f"  Fixed accuracy: {report.fixed_accuracy:.4f}")
    print(f"  Dynamic accuracy: {report.dynamic_accuracy:.4f}")
    print(f"  Random accuracy: {report.random_accuracy:.4f}")
    print(f"  Oracle accuracy: {report.oracle_accuracy:.4f}")
    print(f"  Bootstrap CI: {report.bootstrap_ci}")
    print(f"  McNemar p: {report.mcnemar_p_value:.6f}")
    print(f"  W/L/T: {report.win_loss_tie}")

    return 0


def cmd_report(args) -> int:
    """Generate report from cached evaluation."""
    from evoagent.routing.report import RouterReport
    report = RouterReport.load(Path("results/router/router_report.json"))
    print(f"Fixed accuracy: {report.fixed_accuracy:.4f}")
    print(f"Dynamic accuracy: {report.dynamic_accuracy:.4f}")
    print(f"Random accuracy: {report.random_accuracy:.4f}")
    print(f"Oracle accuracy: {report.oracle_accuracy:.4f}")
    print(f"Bootstrap CI (dynamic - fixed): {report.bootstrap_ci}")
    print(f"McNemar p: {report.mcnemar_p_value:.6f}")
    print(f"W/L/T (dynamic vs fixed): {report.win_loss_tie}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="ConfigRouter gated experiment driver")
    parser.add_argument("--authorize", required=True, help="Exact authorization string")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("pool", help="Build candidate pool and evaluate on search/dev")
    sub.add_parser("train", help="Train router and select best-fixed baseline")
    sub.add_parser("eval", help="Run locked test evaluation")
    sub.add_parser("report", help="Print report from cached evaluation")

    args = parser.parse_args()

    if args.command == "pool":
        return cmd_pool(args)
    elif args.command == "train":
        return cmd_train(args)
    elif args.command == "eval":
        return cmd_eval(args)
    elif args.command == "report":
        return cmd_report(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())