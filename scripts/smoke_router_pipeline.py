#!/usr/bin/env python3
"""
ConfigRouter pipeline SMOKE test — NOT EVIDENCE.

Exercises the exact evaluation code path used by the real driver
(``_evaluate_config`` -> ``build_training_data`` -> ``ConfigRouter.train`` ->
``generate_report``) on a tiny fenced subset, so the end-to-end plumbing is
proven before the multi-hour pre-registered run.

This writes ONLY to ``results/router/smoke/`` and must never be cited as a
result: n is far too small for any inference. It reuses the evidence cache, so
identical (config, task, seed) calls that the real run later makes are served
from cache (deterministic, same seed).

Requires the exact §26 confirmation string (same experiment family, subset).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.routing.pool import build_candidate_pool
from evoagent.routing.router import ConfigRouter, build_training_data

ROOT = Path(__file__).resolve().parents[1]
DRIVER_PATH = ROOT / "scripts" / "run_router_experiment.py"
OUT_DIR = ROOT / "results" / "router" / "smoke"

SMOKE_SEARCH = 4
SMOKE_TEST = 4
SMOKE_CONFIG_INDICES = (0, 1, 2)


def _load_driver():
    spec = importlib.util.spec_from_file_location("run_router_experiment_smoke", DRIVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tasks_for(partition: str, limit: int) -> list:
    split = json.loads((ROOT / "results" / "router" / "split.json").read_text())
    ids = list(split["partitions"][partition]["ids"])[:limit]
    want = set(ids)
    all_tasks = load_benchmark(str(ROOT / "benchmarks" / "ifeval_train.yaml"))
    all_tasks += load_benchmark(str(ROOT / "benchmarks" / "ifeval_test.yaml"))
    by_id = {t.id: t for t in all_tasks}
    return [by_id[i] for i in ids]


def main() -> int:
    parser = argparse.ArgumentParser(description="ConfigRouter pipeline smoke (NOT EVIDENCE)")
    parser.add_argument("--authorize", required=True, help="Exact §26 confirmation string")
    args = parser.parse_args()

    driver = _load_driver()

    if not driver.ROUTER_AUTHORIZATION_GRANTED:
        print("Driver gate is closed.", file=sys.stderr)
        return 1
    if args.authorize != driver.ROUTER_CONFIRMATION:
        print("Authorization string mismatch. Exact string required.", file=sys.stderr)
        return 1

    search_tasks = _tasks_for("search", SMOKE_SEARCH)
    test_tasks = _tasks_for("test", SMOKE_TEST)
    candidates = [build_candidate_pool(model="qwen2.5:1.5b")[i] for i in SMOKE_CONFIG_INDICES]
    config_ids = [c.config_id for c in candidates]

    print("ConfigRouter pipeline SMOKE (NOT EVIDENCE)")
    print(f"  configs: {config_ids}")
    print(f"  search n={len(search_tasks)}  test n={len(test_tasks)}")

    executor = driver._get_executor()
    evaluator = Evaluator()

    search_scores = {}
    for c in candidates:
        s = driver._evaluate_config(executor, evaluator, c, search_tasks)
        search_scores[c.config_id] = s
        print(f"  [search] {c.config_id}: mean={s.mean_score:.3f}")

    best_fixed_id = max(config_ids, key=lambda cid: search_scores[cid].mean_score)
    print(f"  best-fixed (smoke): {best_fixed_id}")

    X, y = build_training_data(search_tasks, search_scores, config_ids, best_fixed_id)
    router = ConfigRouter.train(
        X=X, y=y, class_names=config_ids,
        max_depth=2, min_samples_leaf=1, fallback_config_id=best_fixed_id,
    )

    test_scores = {}
    for c in candidates:
        s = driver._evaluate_config(executor, evaluator, c, test_tasks)
        test_scores[c.config_id] = s.per_task_scores
        print(f"  [test]   {c.config_id}: mean={s.mean_score:.3f}")

    dynamic_choices = [router.route_task(t).config_id for t in test_tasks]

    from evoagent.routing.report import generate_report
    report = generate_report(
        test_tasks=test_tasks,
        config_ids=config_ids,
        config_scores=test_scores,
        best_fixed_id=best_fixed_id,
        dynamic_config_per_task=dynamic_choices,
        n_bootstrap=1000,
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    router.save(OUT_DIR / "router_smoke.json")
    report.save(OUT_DIR / "report_smoke.json")
    (OUT_DIR / "SMOKE_README.txt").write_text(
        "ConfigRouter PIPELINE SMOKE — NOT EVIDENCE.\n"
        f"configs={config_ids} search_n={len(search_tasks)} test_n={len(test_tasks)}\n"
        "Too small for any inference; produced only to verify the end-to-end code path.\n"
    )

    print("  smoke router/report written to results/router/smoke/")
    print(f"  fixed={report.fixed_accuracy:.3f} dynamic={report.dynamic_accuracy:.3f} "
          f"oracle={report.oracle_accuracy:.3f} (NOT a result)")
    print("SMOKE OK — pipeline runs end to end.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
