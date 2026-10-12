#!/usr/bin/env python3
"""
Merged pilot + baseline run (Day 0).

Evaluates two fixed genome configurations on the local Ollama endpoint:

    naive  — direct / concise / no verification, minimal system prompt
    cot    — plan-first / structured reasoning / self-check, CoT prompt

against:

    IFEval  — first 50 tasks of benchmarks/ifeval_train.yaml
    GSM8K   — first 25 tasks of benchmarks/gsm8k_150.yaml

all on qwen2.5:1.5b, with a bounded ThreadPool(2) and cache/budget/
retry guardrails. This doubles as (a) the merged pilot+baseline block of
the compute budget and (b) the OLLAMA_NUM_PARALLEL=2 throughput
validation.

Run from the repo root with Ollama running:

    OLLAMA_NUM_PARALLEL=2 python scripts/run_pilot.py

Results are written to results/pilot/pilot_report.json (never under
results/final/, which is reserved for protected artifacts).
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evoagent.agents.genome import (
    AgentGenome,
    PlanningStrategy,
    ReasoningStrategy,
    VerificationStrategy,
)
from evoagent.agents.llm_executor import LLMExecutor
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.llm.client import OpenAICompatibleClient
from evoagent.llm.config import LLMExecutionConfig, LLMSettings

MODEL = "qwen2.5:1.5b"
MAX_WORKERS = 2
IFEVAL_N = 50
GSM8K_N = 25
OUT_PATH = Path("results/pilot/pilot_report.json")
IFEVAL_CACHE = Path("results/pilot/cache_ifeval.json")
GSM8K_CACHE = Path("results/pilot/cache_gsm8k.json")


def build_naive_genome() -> AgentGenome:
    return AgentGenome(
        model=MODEL,
        system_prompt="You are a helpful assistant.",
        planning_strategy=PlanningStrategy.DIRECT,
        reasoning_strategy=ReasoningStrategy.CONCISE,
        verification_strategy=VerificationStrategy.NONE,
        temperature=0.0,
    )


def build_cot_genome() -> AgentGenome:
    return AgentGenome(
        model=MODEL,
        system_prompt=(
            "You are a careful, thorough assistant. Reason step by step "
            "before answering, and double-check your reasoning for errors."
        ),
        planning_strategy=PlanningStrategy.PLAN_FIRST,
        reasoning_strategy=ReasoningStrategy.STRUCTURED,
        verification_strategy=VerificationStrategy.SELF_CHECK,
        temperature=0.0,
    )


def make_executor(max_tokens: int, cache_path: Path) -> LLMExecutor:
    settings = LLMSettings(
        base_url=os.environ.get(
            "EVOAGENT_LLM_BASE_URL", "http://localhost:11434/v1"
        ),
        timeout_seconds=90.0,
        default_max_tokens=max_tokens,
    )
    execution = LLMExecutionConfig(
        max_calls=None,
        max_retries=1,
        retry_delay_seconds=1.0,
        use_cache=True,
        cache_path=str(cache_path),
    )
    return LLMExecutor(
        client=OpenAICompatibleClient(settings),
        settings=settings,
        execution=execution,
    )


def evaluate_config(
    genome: AgentGenome,
    tasks,
    executor: LLMExecutor,
) -> dict:
    evaluator = Evaluator()

    def _eval_one(indexed_task):
        index, task = indexed_task
        seed = 42 + index  # deterministic, reproducible per task
        execution = executor.execute(
            agent_id=f"pilot-{seed}",
            genome=genome,
            task=task,
            seed=seed,
        )
        evaluation = evaluator.evaluate(
            execution_result=execution, task=task
        )
        return {
            "task_id": task.id,
            "score": evaluation.score,
            "correct": evaluation.correct,
            "success": execution.success,
        }

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(_eval_one, enumerate(tasks)))
    wall = time.perf_counter() - start

    n = len(results)
    return {
        "n_tasks": n,
        "mean_score": round(sum(r["score"] for r in results) / n, 4),
        "strict_all_correct": round(
            sum(1 for r in results if r["correct"]) / n, 4
        ),
        "execution_failures": sum(1 for r in results if not r["success"]),
        "wall_seconds": round(wall, 1),
        "calls_per_minute": round(n / (wall / 60.0), 2) if wall else None,
        "per_task": results,
    }


def main() -> None:
    ifeval_tasks = load_benchmark("benchmarks/ifeval_train.yaml")[:IFEVAL_N]
    gsm8k_tasks = load_benchmark("benchmarks/gsm8k_150.yaml")[:GSM8K_N]

    ifeval_executor = make_executor(max_tokens=128, cache_path=IFEVAL_CACHE)
    gsm8k_executor = make_executor(max_tokens=256, cache_path=GSM8K_CACHE)

    naive = build_naive_genome()
    cot = build_cot_genome()

    report: dict = {
        "model": MODEL,
        "max_workers": MAX_WORKERS,
        "ollama_num_parallel": os.environ.get("OLLAMA_NUM_PARALLEL"),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "ifeval": {},
        "gsm8k": {},
    }

    print(f"[1/4] IFEval naive ({IFEVAL_N} tasks, {MODEL}) ...")
    report["ifeval"]["naive"] = evaluate_config(
        naive, ifeval_tasks, ifeval_executor
    )
    print(
        f"      mean_score={report['ifeval']['naive']['mean_score']} "
        f"wall={report['ifeval']['naive']['wall_seconds']}s"
    )

    print(f"[2/4] IFEval CoT ({IFEVAL_N} tasks, {MODEL}) ...")
    report["ifeval"]["cot"] = evaluate_config(
        cot, ifeval_tasks, ifeval_executor
    )
    print(
        f"      mean_score={report['ifeval']['cot']['mean_score']} "
        f"wall={report['ifeval']['cot']['wall_seconds']}s"
    )

    print(f"[3/4] GSM8K naive ({GSM8K_N} tasks, {MODEL}) ...")
    report["gsm8k"]["naive"] = evaluate_config(
        naive, gsm8k_tasks, gsm8k_executor
    )
    print(
        f"      mean_score={report['gsm8k']['naive']['mean_score']} "
        f"wall={report['gsm8k']['naive']['wall_seconds']}s"
    )

    print(f"[4/4] GSM8K CoT ({GSM8K_N} tasks, {MODEL}) ...")
    report["gsm8k"]["cot"] = evaluate_config(
        cot, gsm8k_tasks, gsm8k_executor
    )
    print(
        f"      mean_score={report['gsm8k']['cot']['mean_score']} "
        f"wall={report['gsm8k']['cot']['wall_seconds']}s"
    )

    report["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nWrote {OUT_PATH}")

    # Throughput validation: with OLLAMA_NUM_PARALLEL=2 the wall time of
    # a 50-task IFEval block at ~5.7 tok/s serial would be ~3 min; with
    # 2-way parallelism it should be roughly half. Print the observed
    # rate so the operator can confirm the server is actually
    # parallel-serving before committing to overnight batches.
    total_wall = (
        report["ifeval"]["naive"]["wall_seconds"]
        + report["ifeval"]["cot"]["wall_seconds"]
    )
    print(
        f"\nIFEval throughput check: {IFEVAL_N * 2} calls in "
        f"{total_wall}s -> "
        f"{(IFEVAL_N * 2) / (total_wall / 60.0):.1f} calls/min "
        f"(OLLAMA_NUM_PARALLEL={os.environ.get('OLLAMA_NUM_PARALLEL')})"
    )


if __name__ == "__main__":
    main()
