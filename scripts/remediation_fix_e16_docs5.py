"""Task 2b (part 5) — remaining small current-status call totals + the
preparation test module docstring."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def replace_sub(path: str, old: str, new: str) -> None:
    p = ROOT / path
    text = p.read_text(encoding="utf-8")
    n = text.count(old)
    if n != 1:
        sys.exit(f"{path}: {n} occurrences of {old[:120]!r}")
    p.write_text(text.replace(old, new), encoding="utf-8")
    print(f"OK sub  {path}: {old[:70]!r}")


replace_sub(
    "tests/experiments/test_e16_preparation.py",
    "Status recorded: **E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED (§24 on\n"
    "file, never typed); no provider call, no model pull, gate closed**.\n",
    "Status recorded: **E16 PARTIALLY EXECUTED — §24 typed in-session and\n"
    "SPENT on 2026-10-06 (arm ``qwen1_5b`` COMPLETED 48/99 calls, arm\n"
    "``llama3_2`` INCOMPLETE 54/99 calls, no ``result.json``); the §25\n"
    "recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls,\n"
    "never typed); no provider call and no model pull happen in these tests,\n"
    "and every gate ships closed**.\n",
)

replace_sub(
    "docs/experiment.md",
    "**Total provider calls (E0–E15):** **1,720** (measured: sum of "
    "`budget_used_calls` across the 27 completed artifacts). E12 analyzed "
    "1,546 of those across 23 artifacts that existed when it ran.",
    "**Total provider calls:** **1,720 for E0–E15** (measured: sum of "
    "`budget_used_calls` across the 27 completed artifacts) **+ 102 for E16** "
    "(48 + 54) **= 1,822**. E12 analyzed 1,546 of the E0–E15 figure across "
    "23 artifacts that existed when it ran.",
)

replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "Total provider calls (E0–E15): **1,720** (measured from the 27 "
    "completed artifacts). No statistical significance tests;",
    "Total provider calls: **1,720** for E0–E15 (measured from the 27 "
    "completed artifacts) **+ 102 for E16 = 1,822**. No statistical "
    "significance tests;",
)

replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "reads every measured figure from an artifact at request time (27 "
    "artifacts, 1,720 calls, 6-row S4 trigger evidence, E14 ablation)",
    "reads every measured figure from an artifact at request time (27 "
    "artifacts, 1,720 calls, 6-row S4 trigger evidence, E14 ablation; as of "
    "the 2026-10-09 truth reconciliation: 29 artifacts — 28 `result.json` + 1 "
    "`failure.json` — and 1,822 calls)",
)

print("part 5 done")
