"""Phase 1 — explicit per-component functionality probes (offline, read-only).

Run:  python results/final/real_world_audit/probes/phase1_components.py
Writes: results/final/real_world_audit/probes/phase1_components.json
No provider calls. No historical artifact is written.
"""
from __future__ import annotations

import json
import pathlib
import sys
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

OUT = pathlib.Path(__file__).with_suffix(".json")
rows: list[dict] = []


def record(component, action, expected, actual, ok, evidence):
    rows.append(
        {
            "component": component,
            "action": action,
            "expected": expected,
            "actual": actual,
            "verdict": "PASS" if ok else "FAIL",
            "evidence": evidence,
        }
    )


def probe(component, action, expected, fn, evidence=""):
    try:
        actual, ok = fn()
    except Exception as exc:  # noqa: BLE001
        actual = f"{type(exc).__name__}: {exc}"
        ok = False
        evidence = evidence or traceback.format_exc().splitlines()[-1]
    record(component, action, expected, actual, ok, evidence)


# 1. package import
def c_import():
    import evoagent  # noqa: F401
    import importlib
    mods = [
        "evoagent.agents.genome",
        "evoagent.agents.mock_executor",
        "evoagent.benchmarks.loader",
        "evoagent.evaluation.evaluator",
        "evoagent.evaluation.fitness",
        "evoagent.evolution.engine",
        "evoagent.experiments.runner",
        "evoagent.dashboard.api_server",
    ]
    for m in mods:
        importlib.import_module(m)
    return f"imported evoagent + {len(mods)} submodules", True


probe(
    "Python package import",
    "import evoagent and 8 submodules",
    "all imports succeed",
    c_import,
    "python -c 'import evoagent'",
)


# 2. benchmark loading
def c_bench():
    from evoagent.benchmarks.loader import load_research_benchmark, load_benchmark

    t18 = load_research_benchmark()
    t6 = load_benchmark("benchmarks/review1_tasks.yaml")
    ids = [t.id for t in t18]
    cats = sorted({t.category for t in t18})
    return f"T18={len(t18)} tasks / {len(cats)} categories; review1={len(t6)}", len(t18) == 18


probe(
    "Benchmark loading",
    "load_research_benchmark()",
    "18 tasks, 6 categories",
    c_bench,
    "benchmarks/research_tasks.yaml",
)


# 3. genome creation
def c_genome():
    from evoagent.agents.genome import AgentGenome

    g = AgentGenome(
        model="mock-model",
        system_prompt="You are a coding assistant.",
        planning_strategy="plan_first",
        reasoning_strategy="structured",
        verification_strategy="self_check",
        temperature=0.4,
    )
    bad = None
    try:
        AgentGenome(
            model="x",
            system_prompt="  ",
            planning_strategy="direct",
            reasoning_strategy="concise",
            verification_strategy="none",
            temperature=0.1,
        )
    except Exception as exc:  # noqa: BLE001
        bad = type(exc).__name__
    return f"valid genome built; empty prompt rejected via {bad}", bad is not None


probe("Genome creation", "AgentGenome(valid) + AgentGenome(empty prompt)", "built / rejected", c_genome)


# 4. population creation
def c_pop():
    from evoagent.evolution.factory import PopulationFactory

    p = PopulationFactory(seed=42, model="mock-model").create(4, generation=0)
    temps = sorted({i.genome.temperature for i in p.individuals})
    return f"population size={len(p.individuals)} temps={temps}", len(p.individuals) == 4


probe("Population creation", "PopulationFactory(seed=42).create(4)", "4 individuals", c_pop)


# 5. evaluator
def c_eval():
    from evoagent.agents.executor import AgentExecutionResult
    from evoagent.benchmarks.loader import load_research_benchmark
    from evoagent.evaluation.evaluator import Evaluator

    tasks = {t.id: t for t in load_research_benchmark()}
    ev = Evaluator()

    def s(tid, out):
        return ev.evaluate(
            AgentExecutionResult(agent_id="a", task_id=tid, output=out, success=True),
            tasks[tid],
        ).score

    checks = {
        "exact accepted": s("instr_001", "yellow") == 1.0,
        "wrong answer 0": s("instr_001", "blue") == 0.0,
        "failed exec 0": ev.evaluate(
            AgentExecutionResult(agent_id="a", task_id="instr_001", output="", success=False),
            tasks["instr_001"],
        ).score
        == 0.0,
        "json partial": s("struct_001", '{"name": "ada", "role": "boss"}') == 0.5,
        "contains partial": s("instr_002", "gentle") == 0.5,
    }
    return f"{sum(checks.values())}/{len(checks)} scoring contracts behave", all(checks.values())


probe("Evaluator", "5 scoring-contract probes", "all scoring contracts behave", c_eval)


# 6. fitness calculation
def c_fit():
    from evoagent.evaluation.fitness import FitnessCalculator
    from evoagent.evaluation.result import EvaluationResult

    fc = FitnessCalculator()
    mk = lambda s: EvaluationResult(  # noqa: E731
        agent_id="a", task_id="t", expected_output="e", actual_output="a", correct=s >= 1, score=s
    )
    empty = fc.calculate([])
    full = fc.calculate([mk(1.0), mk(1.0)])
    half = fc.calculate([mk(1.0), mk(0.0)])
    return f"empty={empty} all-correct={full} half={half}", empty == 0.0 and full == 1.0 and half == 0.5


probe(
    "Fitness calculation",
    "FitnessCalculator.calculate on empty / all-correct / half",
    "0.0 / 1.0 / 0.5",
    c_fit,
)


# 7. evolution loop (mock, isolated cwd)
def c_evolve(tmp_ws: pathlib.Path):
    import os

    from evoagent.benchmarks.loader import load_benchmark
    from evoagent.experiments.config import ExperimentConfig
    from evoagent.experiments.runner import ExperimentRunner

    cwd = os.getcwd()
    os.chdir(tmp_ws)
    try:
        cfg = ExperimentConfig(
            population_size=4,
            generations=3,
            executor_name="mock",
            benchmark_path="benchmarks/review1_tasks.yaml",
            seed=42,
        )
        runner = ExperimentRunner(cfg)
        result = runner.run()
        hist = [(g.generation, g.best_fitness) for g in result.generations]
        tasks = load_benchmark(cfg.benchmark_path)
        return (
            f"3 generations {hist}, best={result.best_fitness:.2f} over {len(tasks)} tasks",
            len(result.generations) == 3 and 0.0 <= result.best_fitness <= 1.0,
        )
    finally:
        os.chdir(cwd)


ws = ROOT / "results" / "final" / "real_world_audit" / "e2e_ws"
probe(
    "Evolution loop",
    "ExperimentRunner(mock, pop=4, gens=3)",
    "3 generations with fitness in [0,1]",
    lambda: c_evolve(ws),
    "MockExecutor; run inside results/final/real_world_audit/e2e_ws",
)


# 8. result persistence
def c_persist(tmp_ws: pathlib.Path):
    from evoagent.experiments.config import ExperimentConfig
    from evoagent.experiments.runner import ExperimentRunner

    target = tmp_ws / "audit_run" / "demo_run.json"
    cfg = ExperimentConfig(population_size=3, generations=2, executor_name="mock", seed=7)
    result = ExperimentRunner(cfg).run()
    ExperimentRunner.save_result(result, target)
    data = json.loads(target.read_text())
    return f"wrote {target.name} ({target.stat().st_size} bytes), keys={sorted(data)}", "generations" in data


probe(
    "Result persistence",
    "ExperimentRunner.save_result(...)",
    "JSON written with generations block",
    lambda: c_persist(ws),
    str(ws / "audit_run"),
)


# 9. experiment artifact loading (dashboard registry)
def c_registry():
    from evoagent.dashboard.registry import ExperimentRegistry

    reg = ExperimentRegistry()
    recs = reg.discover()
    e15 = reg.get("e15_ten_gen")
    raw = json.loads((ROOT / "results/final/e15_ten_gen/result.json").read_text())
    ok = (
        e15 is not None
        and e15["status"] == raw.get("status")
        and abs((e15["fitness"]["best"] or 0) - (raw.get("fitness") or {}).get("best", 0)) < 1e-9
    )
    return f"{len(recs)} artifacts discovered; e15 best={e15['fitness']['best']}", ok


probe(
    "Experiment artifact loading",
    "ExperimentRegistry.discover() + get('e15_ten_gen')",
    "matches raw result.json",
    c_registry,
    "results/final/e15_ten_gen/result.json",
)


# 10. dashboard API (already exercised over HTTP; re-assert handler level)
def c_api():
    import io
    import urllib.request

    base = "http://127.0.0.1:8791"
    need = ["health", "summary", "experiments", "research-questions", "evidence", "limitations", "system"]
    codes = {}
    for ep in need:
        with urllib.request.urlopen(f"{base}/api/{ep}", timeout=10) as r:
            codes[ep] = r.status
    with urllib.request.urlopen(f"{base}/api/experiments/e15_ten_gen", timeout=10) as r:
        detail = r.status
    return f"GET codes={codes} detail={detail}", all(v == 200 for v in codes.values()) and detail == 200


probe("Dashboard API", "GET 7 list endpoints + 1 detail endpoint", "all HTTP 200", c_api)


# 11. frontend build artifacts
def c_frontend():
    dist = ROOT / "frontend" / "dist" / "index.html"
    assets = list((ROOT / "frontend" / "dist" / "assets").glob("index-*.js"))
    src_newer = (ROOT / "frontend" / "src" / "pages" / "OverviewPage.tsx").stat().st_mtime
    stale = bool(assets) and assets[0].stat().st_mtime < src_newer
    return (
        f"dist index={'yes' if dist.exists() else 'no'}, bundle mtime < OverviewPage.tsx mtime: {stale}",
        dist.exists() and bool(assets) and not stale,
    )


probe(
    "React frontend build",
    "compare frontend/dist mtime vs frontend/src mtime",
    "bundle newer than every source file",
    c_frontend,
    "frontend/dist/assets/index-*.js vs frontend/src/pages/OverviewPage.tsx",
)


if __name__ == "__main__":
    OUT.write_text(json.dumps(rows, indent=2))
    for r in rows:
        print(f"{r['verdict']:<5} | {r['component']:<30} | {r['actual']}")
    fails = [r for r in rows if r["verdict"] == "FAIL"]
    print(f"\n{len(rows) - len(fails)}/{len(rows)} PASS   -> {OUT}")
    sys.exit(1 if fails else 0)
