#!/usr/bin/env python3
"""
ConfigRouter — reduced local design (pre-run amendment §26.4).

Why this exists: the full 32-candidate search sweep is ~7,800 local-Ollama calls
(2–4 days on this laptop). Under a deadline we freeze a **4-config portfolio a
priori** (by design diversity, not by observed scores) and use the existing
150-task `search` partition as the development set, keeping the 141-task `test`
partition untouched. The pre-registered claim is unchanged:

    dynamic (routed) accuracy > best-fixed (dev-selected) accuracy on test.

Everything downstream (best-fixed selection, router training, test matrix,
bootstrap CI, McNemar) is identical to the full driver.

Use the full driver (`scripts/run_router_experiment.py`) for the 32-candidate
design. This script writes the same artifact paths so the dashboard/finalizer
work unchanged.

Gate: ships closed; a session opens it with ROUTER_AUTHORIZATION_GRANTED=1 and
must pass the exact §26 confirmation string.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from pathlib import Path

from evoagent.agents.llm_executor import LLMExecutor
from evoagent.evaluation.evaluator import Evaluator
from evoagent.llm.client import OpenAICompatibleClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings
from evoagent.routing.pool import CandidatePoolResult, build_candidate_pool, save_candidate_pool
from evoagent.routing.report import generate_report
from evoagent.routing.router import ConfigRouter, build_training_data

ROOT = Path(__file__).resolve().parents[1]
DRIVER_PATH = ROOT / "scripts" / "run_router_experiment.py"

POOL_PATH = ROOT / "results" / "router" / "candidate_pool.json"
ROUTER_PATH = ROOT / "results" / "router" / "router.json"
META_PATH = ROOT / "results" / "router" / "router_meta.json"
REPORT_PATH = ROOT / "results" / "router" / "router_report.json"

# Frozen a priori by design diversity (see docs/authorization.md §26.4).
PORTFOLIO = (
    "template_v1_basic__direct__concise__none",
    "template_v2_structured__plan_first__structured__self_check",
    "template_v3_selfcheck__plan_first__concise__self_check",
    "template_v4_minimal__direct__structured__none",
)

# Ships CLOSED in the committed tree; a session opens it with the env var.
ROUTER_AUTHORIZATION_GRANTED = os.environ.get("ROUTER_AUTHORIZATION_GRANTED") == "1"

# Provider-substituted run (pre-run amendment §26.5). Groq is a non-local,
# network-bound provider used only to fit the deadline; the design, split,
# portfolio, router and statistics are unchanged.
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL_LOCAL = "qwen2.5:1.5b"
DEFAULT_MODEL_GROQ = "openai/gpt-oss-120b"
GROQ_CONFIRMATION = (
    "I authorize the provider-substituted ConfigRouter reduced experiment on "
    "IFEval: search 70 dev / 141 test, 4 configs, Groq openai/gpt-oss-120b, "
    "512 tokens, temp 0.3, depth-3 tree, min-leaf 12, internal holdout split, "
    "non-local provider. No test-set tuning. Exact string required."
)


def _load_driver():
    spec = importlib.util.spec_from_file_location("run_router_experiment_reduced", DRIVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_executor(provider: str, cache_path: str, max_calls: int = 20000) -> LLMExecutor:
    """Local Ollama (default) or the provider-substituted Groq endpoint (§26.5)."""
    if provider == "groq":
        api_key = os.environ.get("GROQ_API_KEY", "")
        if not api_key:
            raise SystemExit("GROQ_API_KEY is not set; required for the Groq provider.")
        # Groq's free tier throttles tokens/min (8,000) and returns 429. Retries
        # must span the per-minute reset window, otherwise a throttled cell is
        # scored 0 and silently corrupts the matrix.
        execution = LLMExecutionConfig(
            max_calls=max_calls,
            max_retries=12,
            retry_delay_seconds=5.0,
            use_cache=True,
            cache_path=cache_path,
            timeout_seconds=60.0,
        )
        settings = LLMSettings(
            base_url=GROQ_BASE_URL,
            api_key=api_key,
            timeout_seconds=60.0,
            default_max_tokens=512,
        )
        return LLMExecutor(
            client=OpenAICompatibleClient(settings),
            settings=settings,
            execution=execution,
        )
    execution = LLMExecutionConfig(
        max_calls=max_calls,
        max_retries=2,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=cache_path,
        timeout_seconds=60.0,
    )
    driver = _load_driver()
    return driver._get_executor()


def run_reduced(
    executor,
    evaluator: Evaluator,
    dev_tasks: list,
    test_tasks: list,
    evaluate_config,
    *,
    model: str = "qwen2.5:1.5b",
    max_depth: int = 3,
    min_samples_leaf: int = 12,
) -> tuple[CandidatePoolResult, ConfigRouter, dict, object]:
    """Core reduced-design pipeline (pure w.r.t. the executor; testable offline)."""
    all_candidates = {c.config_id: c for c in build_candidate_pool(model=model)}
    candidates = [all_candidates[cid] for cid in PORTFOLIO]
    config_ids = [c.config_id for c in candidates]

    dev_scores = {
        c.config_id: evaluate_config(executor, evaluator, c, dev_tasks)
        for c in candidates
    }
    best_fixed_id = max(config_ids, key=lambda cid: dev_scores[cid].mean_score)

    X, y = build_training_data(dev_tasks, dev_scores, config_ids, best_fixed_id)
    router = ConfigRouter.train(
        X=X,
        y=y,
        class_names=config_ids,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        fallback_config_id=best_fixed_id,
    )

    test_scores = {
        c.config_id: evaluate_config(executor, evaluator, c, test_tasks).per_task_scores
        for c in candidates
    }
    dynamic_choices = [router.route_task(t).config_id for t in test_tasks]

    report = generate_report(
        test_tasks=test_tasks,
        config_ids=config_ids,
        config_scores=test_scores,
        best_fixed_id=best_fixed_id,
        dynamic_config_per_task=dynamic_choices,
    )

    pool_result = CandidatePoolResult(
        all_candidates=candidates,
        search_scores={},
        dev_scores=dev_scores,
        selected_configs=candidates,
        selection_rationale=(
            "REDUCED DESIGN (§26.4): 4-config portfolio frozen a priori by design "
            "diversity; no search sweep. Dev = search partition (150 tasks). "
            "Test partition (141) untouched."
        ),
    )

    meta = {
        "design": "reduced",
        "amendment": "26.4",
        "portfolio": list(PORTFOLIO),
        "config_ids": config_ids,
        "best_fixed_id": best_fixed_id,
        "fallback_config_id": best_fixed_id,
        "dev_partition": "search",
        "dev_samples": len(dev_tasks),
        "test_samples": len(test_tasks),
        "routing_accuracy_on_dev": None,
    }
    routed_dev = [router.route_task(t).config_id for t in dev_tasks]
    correct = 0
    for i, cid in enumerate(routed_dev):
        idx = dev_scores[cid].task_ids.index(dev_tasks[i].id)
        if dev_scores[cid].per_task_scores[idx] >= 1.0:
            correct += 1
    meta["routing_accuracy_on_dev"] = correct / len(dev_tasks) if dev_tasks else 0.0

    return pool_result, router, meta, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ConfigRouter reduced design (§26.4)")
    parser.add_argument("--authorize", required=True, help="Exact confirmation string")
    parser.add_argument(
        "--provider", choices=("local", "groq"), default="local",
        help="local Ollama (default) or the provider-substituted Groq endpoint (§26.5)",
    )
    parser.add_argument("--model", default=None, help="Override the model id")
    parser.add_argument(
        "--cache", default=None,
        help="Cache path (default: results/router/cache.json local, cache_groq.json groq)",
    )
    parser.add_argument(
        "--dev-limit", type=int, default=None,
        help="Use only the first N search-partition tasks as dev (provider quota fit)",
    )
    args = parser.parse_args(argv)

    driver = _load_driver()
    if not ROUTER_AUTHORIZATION_GRANTED:
        print("Reduced-design gate is closed (set ROUTER_AUTHORIZATION_GRANTED=1).", file=sys.stderr)
        return 1

    if args.provider == "groq":
        expected = GROQ_CONFIRMATION
        model = args.model or DEFAULT_MODEL_GROQ
        cache_path = args.cache or "results/router/cache_groq.json"
        base_url = GROQ_BASE_URL
    else:
        expected = driver.ROUTER_CONFIRMATION
        model = args.model or DEFAULT_MODEL_LOCAL
        cache_path = args.cache or "results/router/cache.json"
        base_url = "http://localhost:11434/v1"

    if args.authorize != expected:
        print("Authorization string mismatch. Exact string required:", file=sys.stderr)
        print(expected, file=sys.stderr)
        return 1

    dev_tasks = driver._load_tasks("search")
    if args.dev_limit is not None:
        dev_tasks = dev_tasks[: args.dev_limit]
    test_tasks = driver._load_tasks("test")
    print(f"Provider: {args.provider}  model: {model}  base_url: {base_url}")
    print(f"Reduced design: dev(search) n={len(dev_tasks)}  test n={len(test_tasks)}")
    print(f"Portfolio ({len(PORTFOLIO)}): {list(PORTFOLIO)}")

    executor = _build_executor(args.provider, cache_path)
    evaluator = Evaluator()

    pool_result, router, meta, report = run_reduced(
        executor, evaluator, dev_tasks, test_tasks, driver._evaluate_config, model=model
    )

    meta.update({
        "provider": args.provider,
        "model": model,
        "base_url": base_url,
        "cache_path": cache_path,
        "dev_limit": args.dev_limit,
    })
    if args.provider == "groq":
        meta["provider_amendment"] = "26.5"

    save_candidate_pool(pool_result, POOL_PATH)
    router.save(ROUTER_PATH)
    report.save(REPORT_PATH)
    META_PATH.parent.mkdir(parents=True, exist_ok=True)
    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"best-fixed (dev): {meta['best_fixed_id']}")
    print(f"fixed={report.fixed_accuracy:.4f} dynamic={report.dynamic_accuracy:.4f} "
          f"random={report.random_accuracy:.4f} oracle={report.oracle_accuracy:.4f}")
    print(f"CI={report.bootstrap_ci} mcnemar_p={report.mcnemar_p_value:.4f} "
          f"W/L/T={report.win_loss_tie}")
    print("Wrote candidate_pool.json, router.json, router_report.json, router_meta.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
