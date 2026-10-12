"""Task 4 — set the live test count everywhere it is claimed.

The number comes from the measured Task-4 run:
``pytest -q --ignore=tests/repo/test_evaluation.py`` -> 945 passed, 4 warnings;
full collection -> 945 collected + 1 pre-existing collection error.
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


# ------------------------------------------------------ dashboard constant --
replace_sub(
    "src/evoagent/dashboard/content.py",
    'TEST_SUITE = {\n'
    '    "command": "pytest -q --ignore=tests/repo/test_evaluation.py",\n'
    '    "passed": 910,\n'
    '    "warnings": "4 pre-existing Pydantic deprecation warnings",\n'
    '    "verified_on": "2026-10-06",\n'
    '    "note": (\n'
    '        "The --ignore flag works around a pre-existing collection collision: "\n'
    '        "tests/repo/test_evaluation.py shares the module basename test_evaluation "\n'
    '        "with tests/evaluation/test_evaluation.py. The test file is kept, not deleted."\n'
    '    ),\n'
    '}\n',
    'TEST_SUITE = {\n'
    '    "command": "pytest -q --ignore=tests/repo/test_evaluation.py",\n'
    '    "passed": 945,\n'
    '    "full_collection": "945 collected + 1 pre-existing collection error",\n'
    '    "warnings": "4 pre-existing Pydantic deprecation warnings",\n'
    '    "verified_on": "2026-10-09",\n'
    '    "note": (\n'
    '        "The --ignore flag works around a pre-existing collection collision: "\n'
    '        "tests/repo/test_evaluation.py shares the module basename test_evaluation "\n'
    '        "with tests/evaluation/test_evaluation.py. The test file is kept, not deleted. "\n'
    '        "This count is the measured value of the command above; every current-status "\n'
    '        "document quotes the same number so the claim cannot drift silently."\n'
    '    ),\n'
    '}\n',
)

# ----------------------------------------------------------------- README --
replace_sub("README.md", "910 passed", "945 passed")
replace_sub(
    "README.md",
    "(251 → 310 → 348 → 427 → 514 → 617 → 722 → 845 → 871 → 881 → 910).",
    "(251 → 310 → 348 → 427 → 514 → 617 → 722 → 845 → 871 → 881 → 910 → 928 → 933 → 945).",
)

# --------------------------------------------------------------- context.md --
replace_sub(
    "context.md",
    "python -m pytest -q --ignore=tests/repo/test_evaluation.py   # 910 passed "
    "(excludes the pre-existing collection error, see §10)",
    "python -m pytest -q --ignore=tests/repo/test_evaluation.py   # 945 passed "
    "(excludes the pre-existing collection error, see §10)",
)
replace_sub(
    "context.md",
    "(251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 → 514 → 617 → 677 → 845 → 871 → 881 → 910, "
    "excluding the pre-existing `tests/repo/test_evaluation.py` collection error).",
    "(251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 → 514 → 617 → 677 → 845 → 871 → 881 → 910 → 928 → 933 → 945, "
    "excluding the pre-existing `tests/repo/test_evaluation.py` collection error).",
)
replace_sub(
    "context.md",
    "running with `--ignore=tests/repo/test_evaluation.py` currently yields **910 passed**.",
    "running with `--ignore=tests/repo/test_evaluation.py` currently yields **945 passed**.",
)

# ----------------------------------------------------- docs/PACKAGE_MANIFEST --
replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "re-verified again 2026-10-06 after the E16 preparation pass (910 passed, "
    "preflight 18/18, see §8.2)",
    "re-verified again 2026-10-06 after the E16 preparation pass (910 passed, "
    "preflight 18/18, see §8.2); re-verified 2026-10-09 after the "
    "truth-reconciliation + evaluator-versioning pass (945 passed, "
    "24/24 protected artifacts byte-identical, see §8.3)",
)
replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "pytest -q --ignore=tests/repo/test_evaluation.py   # 910 passed, 4 warnings",
    "pytest -q --ignore=tests/repo/test_evaluation.py   # 945 passed, 4 warnings",
)
replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "Run with `--ignore=tests/repo/test_evaluation.py` (910 passed). The test is kept, not deleted.",
    "Run with `--ignore=tests/repo/test_evaluation.py` (945 passed). The test is kept, not deleted.",
)
replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "# 1. Tests (910 passed, 4 warnings)",
    "# 1. Tests (945 passed, 4 warnings)",
)

# ----------------------------------------------------------- docs/review1_* --
replace_sub(
    "docs/review1_demo.md",
    "and to 910 after the E16 preparation pass (2026-10-06); no demo step was changed.",
    "and to 910 after the E16 preparation pass (2026-10-06) and to 945 after the "
    "2026-10-09 truth-reconciliation + evaluator-versioning pass; no demo step "
    "was changed.",
)
replace_sub("docs/review1_demo.md", "910 passed", "945 passed")
replace_sub(
    "docs/review1_demo.md",
    "The 881 passing tests use deterministic fakes and stubs with zero external LLM calls. "
    "The count drifted across phases (251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 → 514 → 617 → 677 → 845 → 871 → 881 → 910) "
    "and should always be verified by running the suite.",
    "The 945 passing tests use deterministic fakes and stubs with zero external LLM calls. "
    "The count drifted across phases (251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 → 514 → 617 → 677 → 845 → 871 → 881 → 910 → 928 → 933 → 945) "
    "and should always be verified by running the suite.",
)
replace_sub(
    "docs/review1_demo.md",
    "**What to explain to the reviewer:** All 910 tests pass using deterministic fakes and stubs.",
    "**What to explain to the reviewer:** All 945 tests pass using deterministic fakes and stubs.",
)
replace_sub(
    "docs/review1_demo.md",
    "the architecture is sound, the tests pass (910), and the documentation is accurate.",
    "the architecture is sound, the tests pass (945), and the documentation is accurate.",
)
replace_sub(
    "docs/review1_evidence.md",
    "fitness progression visualization; 910 tests pass (excluding the pre-existing "
    "`tests/repo/test_evaluation.py` collection error, see README §11); counts verified 2026-10-06.",
    "fitness progression visualization; 945 tests pass (excluding the pre-existing "
    "`tests/repo/test_evaluation.py` collection error, see README §11); counts verified 2026-10-09.",
)
replace_sub(
    "docs/review1_evidence.md",
    "recovery prepared but not authorized and not executed; see "
    "`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`).",
    "recovery prepared but not authorized and not executed; see "
    "`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`; "
    "test count reconciled 910 → 945 in the same pass).",
)

print("task 4 counts done")
