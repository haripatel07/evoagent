"""Phase 5 / Workflow 1 — offline configuration comparison from PERSISTED outputs.

Question a user can ask: "Several agent configurations were run against the
research benchmark. Which one performed best, and where does it win/lose?"

Input : results/research_cache.json (persisted real model outputs, 0 new calls)
        + benchmarks/research_tasks.yaml
Process: re-derive cache keys offline -> group outputs by genome -> score with
        the shipped Evaluator (unmodified) -> aggregate fitness + per-category.
Output : ranked configuration table + per-category breakdown.
Writes : results/final/real_world_audit/probes/workflow1_config_comparison.json
"""
from __future__ import annotations

import itertools
import json
import pathlib
import statistics
import sys
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.agents.agent import AgentConfig  # noqa: E402
from evoagent.agents.executor import AgentExecutionResult  # noqa: E402
from evoagent.agents.prompts import build_system_prompt, build_user_prompt  # noqa: E402
from evoagent.benchmarks.loader import load_research_benchmark  # noqa: E402
from evoagent.evaluation.evaluator import Evaluator  # noqa: E402
from evoagent.evaluation.fitness import FitnessCalculator  # noqa: E402
from evoagent.llm.cache import cache_key  # noqa: E402

MODEL = "oc/big-pickle"
MAX_TOKENS = 1024
T6 = ["instr_001", "reas_001", "struct_001", "ver_001", "plan_001", "code_001"]


def build_index(tasks):
    index = {}
    for pl, rs, vs, temp in itertools.product(
        ["direct", "plan_first"],
        ["concise", "structured"],
        ["none", "self_check"],
        [round(x * 0.01, 2) for x in range(101)],
    ):
        cfg = AgentConfig(
            model=MODEL,
            system_prompt="You are a coding assistant.",
            planning_strategy=pl,
            reasoning_strategy=rs,
            verification_strategy=vs,
            temperature=temp,
        )
        sp = build_system_prompt(cfg)
        for task in tasks:
            index[
                cache_key(
                    model=MODEL,
                    system_prompt=sp,
                    user_prompt=build_user_prompt(task),
                    temperature=temp,
                    max_tokens=MAX_TOKENS,
                )
            ] = (task.id, (pl, rs, vs, temp))
    return index


def main() -> int:
    tasks = {t.id: t for t in load_research_benchmark()}
    index = build_index(list(tasks.values()))
    cache = json.loads((ROOT / "results" / "research_cache.json").read_text())

    # genome -> task -> [outputs]
    grouped: dict[tuple, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for key, out in cache.items():
        info = index.get(key)
        if info:
            grouped[info[1]][info[0]].append(out)

    ev = Evaluator()
    fc = FitnessCalculator()

    def score(task_id: str, out: str) -> float:
        return ev.evaluate(
            AgentExecutionResult(agent_id="a", task_id=task_id, output=out, success=True),
            tasks[task_id],
        ).score

    rows = []
    for genome, per_task in grouped.items():
        if set(per_task) != set(tasks):
            continue
        t18 = [statistics.mean(score(t, o) for o in outs) for t, outs in per_task.items()]
        t6 = [statistics.mean(score(t, per_task[t][0]) for t in T6)]
        by_cat: dict[str, list[float]] = defaultdict(list)
        for tid, outs in per_task.items():
            by_cat[tasks[tid].category].extend(score(tid, o) for o in outs)
        rows.append(
            {
                "genome": {
                    "planning": genome[0],
                    "reasoning": genome[1],
                    "verification": genome[2],
                    "temperature": genome[3],
                },
                "fitness_t18_mean_of_task_means": round(statistics.mean(t18), 6),
                "fitness_t6_first_output": round(statistics.mean(t6), 6),
                "outputs_per_task": sorted({len(v) for v in per_task.values()}),
                "per_category_mean": {k: round(statistics.mean(v), 4) for k, v in sorted(by_cat.items())},
                "weakest_category": min(
                    ((k, statistics.mean(v)) for k, v in by_cat.items()), key=lambda x: x[1]
                )[0],
            }
        )

    rows.sort(key=lambda r: r["fitness_t18_mean_of_task_means"], reverse=True)

    payload = {
        "workflow": "1 — offline configuration comparison from persisted outputs",
        "input": "results/research_cache.json (780 persisted outputs) + benchmarks/research_tasks.yaml",
        "process": "offline cache-key re-derivation; shipped Evaluator and FitnessCalculator; 0 provider calls",
        "configurations_fully_covering_t18": len(rows),
        "ranked": rows,
        "human_actionable": (
            "Yes: pick a configuration, inspect its weakest category. "
            "Caveat: single historical run, one model, deterministic evaluator, n outputs per task as reported."
        ),
    }
    out = pathlib.Path(__file__).with_name("workflow1_config_comparison.json")
    out.write_text(json.dumps(payload, indent=2))

    print("Workflow 1 — offline configuration ranking (persisted outputs, 0 new calls)")
    print(f"{'rank':<5}{'planning':<12}{'reasoning':<12}{'verif':<12}{'temp':>6} {'T18':>7} {'T6':>6}  weakest category")
    for i, r in enumerate(rows, 1):
        g = r["genome"]
        print(
            f"{i:<5}{g['planning']:<12}{g['reasoning']:<12}{g['verification']:<12}"
            f"{g['temperature']:>6} {r['fitness_t18_mean_of_task_means']:>7.3f} "
            f"{r['fitness_t6_first_output']:>6.3f}  {r['weakest_category']}"
        )
    if rows:
        best, worst = rows[0], rows[-1]
        print(
            f"\nspread best-worst = "
            f"{best['fitness_t18_mean_of_task_means'] - worst['fitness_t18_mean_of_task_means']:.3f}"
        )
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
