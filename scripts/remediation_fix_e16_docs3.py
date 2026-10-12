"""Task 2b (part 3) — align source docstrings, the driver refusal text, the
offline preflight doc check and the preparation test with the reconciled E16
record. No gate, no confirmation string and no protected artifact is touched.
"""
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


# ------------------------------------------------ src/evoagent/experiments/ --
replace_sub(
    "src/evoagent/experiments/e16_crossmodel.py",
    "Status: **PREPARED / NOT AUTHORIZED / NOT EXECUTED**. Nothing here\n"
    "executes anything: no provider calls, no model pulls, no writes under\n"
    "``results/``. The exact authorization string (§24 in\n"
    "``docs/authorization.md``) is on file but has never been typed; the\n"
    "driver gate (``scripts/run_e16.py``) stays closed.\n",
    "Status: **PARTIALLY EXECUTED (§24, 2026-10-06)**. Importing this\n"
    "module still executes nothing: no provider calls, no model pulls, no\n"
    "writes under ``results/``. The exact §24 authorization string in\n"
    "``docs/authorization.md`` was confirmed in-session on 2026-10-06 and\n"
    "``scripts/run_e16.py`` ran batch B6 — ``qwen1_5b`` COMPLETED (48/99\n"
    "calls), ``llama3_2`` INCOMPLETE (54/99 calls, 3 non-retryable\n"
    "``TimeoutError``, no ``result.json``, exit 4). The gate is closed\n"
    "again and ships ``False``; §24 never resumes an incomplete batch, so\n"
    "the prepared-but-untyped §25 recovery\n"
    "(``scripts/run_e16_llama3_recovery.py``) is the only remaining path.\n",
)

# ------------------------------------------------------------- scripts/ ----
replace_sub(
    "scripts/run_e16.py",
    '"""E16 cross-model driver — PREPARED / NOT AUTHORIZED / NOT EXECUTED.\n',
    '"""E16 cross-model driver — EXECUTED 2026-10-06, BATCH INCOMPLETE (§25).\n',
)

replace_sub(
    "scripts/run_e16.py",
    '            "gate E16_AUTHORIZATION_GRANTED is False (the "\n'
    '            f"{E16_SHEET_SECTION} sheet is on file but has never been "\n'
    '            "typed; a fresh in-session confirmation of that exact string "\n'
    '            "is required before any run)"\n',
    '            "gate E16_AUTHORIZATION_GRANTED is False (the "\n'
    '            f"{E16_SHEET_SECTION} sheet was typed in-session and SPENT "\n'
    '            "on 2026-10-06; that sheet never resumes the incomplete "\n'
    '            "llama3_2 arm, so only the fresh §25 recovery sheet plus a "\n'
    '            "new in-session confirmation can authorize further work)"\n',
)

# ------------------------------------------------- scripts/preflight_e16.py --
replace_sub(
    "scripts/preflight_e16.py",
    '        "docs/experiment.md": [\n'
    '            "E16 PREPARED", "§24", "Cross-model",\n'
    '        ],\n'
    '        "context.md": ["E16 PREPARED", "§24"],\n'
    '        "README.md": ["E16", "PREPARED"],\n'
    '        "docs/architecture.md": ["E16 PREPARED"],\n',
    '        "docs/experiment.md": [\n'
    '            "E16 PARTIALLY EXECUTED", "§24", "Cross-model",\n'
    '        ],\n'
    '        "context.md": ["E16 PARTIALLY EXECUTED", "§24"],\n'
    '        "README.md": ["E16", "PREPARED", "Partially executed"],\n'
    '        "docs/architecture.md": ["E16 PARTIALLY EXECUTED"],\n',
)

replace_sub(
    "scripts/preflight_e16.py",
    '        record("17. documentation states E16 PREPARED", "FAIL",\n'
    '               "; ".join(problems))\n'
    '    else:\n'
    '        record("17. documentation states E16 PREPARED", "PASS",\n'
    '               "experiment.md row + status line, context.md, README.md "\n'
    '               "and architecture.md all state E16 PREPARED / NOT "\n'
    '               "AUTHORIZED / NOT EXECUTED; §24 sheet on file with the "\n'
    '               "exact string (never typed), 0 provider calls")\n',
    '        record("17. documentation states E16 PARTIALLY EXECUTED", "FAIL",\n'
    '               "; ".join(problems))\n'
    '    else:\n'
    '        record("17. documentation states E16 PARTIALLY EXECUTED", "PASS",\n'
    '               "experiment.md row + status line, context.md, README.md "\n'
    '               "and architecture.md all state E16 PARTIALLY EXECUTED "\n'
    '               "(§24 authorized and spent 2026-10-06; arm 1 COMPLETED "\n'
    '               "48/99, arm 2 INCOMPLETE 54/99) with the §25 recovery "\n'
    '               "prepared, never typed, 0 provider calls")\n',
)

# --------------------------------------- tests/experiments/test_e16_*.py ----
replace_sub(
    "tests/experiments/test_e16_preparation.py",
    "def test_docs_state_e16_prepared():\n"
    "    checks = {\n"
    '        "docs/experiment.md": [\n'
    '            "E16 PREPARED", "§24", "Cross-model",\n'
    "        ],\n"
    '        "context.md": ["E16 PREPARED", "§24"],\n'
    '        "README.md": ["E16", "PREPARED"],\n'
    '        "docs/architecture.md": ["E16 PREPARED"],\n',
    "def test_docs_state_e16_reconciled():\n"
    "    checks = {\n"
    '        "docs/experiment.md": [\n'
    '            "E16 PARTIALLY EXECUTED", "§24", "Cross-model",\n'
    "        ],\n"
    '        "context.md": ["E16 PARTIALLY EXECUTED", "§24"],\n'
    '        "README.md": ["E16", "PREPARED", "Partially executed"],\n'
    '        "docs/architecture.md": ["E16 PARTIALLY EXECUTED"],\n',
)

print("part 3 done")
