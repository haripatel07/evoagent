"""Task 2b (part 4) — dated correction notices for the 2026-09-30
final_research snapshots, an §8.3 note in the package manifest, and the
preflight module-docstring wording.

Nothing in the snapshot bodies is deleted or rewritten: notices are added
in front of them, clearly marked as later additions.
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


# ----------------------------------------------- preflight module docstring --
replace_sub(
    "scripts/preflight_e16.py",
    "cloud/paid forbidden, closed driver gate with the exact §24 string on\n"
    "file (never typed), complete metrics manifest and analysis plan, honest\n"
    "failure handling, stub happy-path runs for both arms (temp dirs only),\n"
    "overwrite protection, protected artifacts byte-identical, prior\n"
    "experiment artifacts present, docs stating E16 PREPARED, and an\n"
    "offline-only import surface for the new files.\n"
    "\n"
    "This preflight is the point-in-time **pre-authorization** record. It\n"
    "writes nothing under ``results/`` (stub runs use temp dirs) and makes\n"
    "zero provider calls, zero network requests and zero model pulls.\n",
    "cloud/paid forbidden, closed driver gate, complete metrics manifest and\n"
    "analysis plan, honest failure handling, stub happy-path runs for both\n"
    "arms (temp dirs only), overwrite protection, protected artifacts\n"
    "byte-identical, prior experiment artifacts present, docs stating the\n"
    "reconciled E16 status, and an offline-only import surface for the new\n"
    "files.\n"
    "\n"
    "This preflight is the point-in-time **pre-authorization** record for\n"
    "the 2026-10-06 run. It writes nothing under ``results/`` (stub runs use\n"
    "temp dirs) and makes zero provider calls, zero network requests and\n"
    "zero model pulls.\n"
    "\n"
    "**Update (2026-10-09):** §24 was subsequently typed in-session and\n"
    "**SPENT** on 2026-10-06 (arm ``qwen1_5b`` COMPLETED 48/99 calls, arm\n"
    "``llama3_2`` INCOMPLETE 54/99 calls, no ``result.json``). Check 17\n"
    "therefore now asserts the reconciled wording *E16 PARTIALLY EXECUTED*\n"
    "instead of the pre-run *E16 PREPARED*; the never-typed string is\n"
    "§25's. Reconciliation:\n"
    "``results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md``.\n",
)

# ------------------------------------------------- PACKAGE_MANIFEST §8.3 ----
replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "| Suite | 881 → **910 passed**, 4 warnings (29 new E16 tests) |\n"
    "\n"
    "---\n",
    "| Suite | 881 → **910 passed**, 4 warnings (29 new E16 tests) |\n"
    "\n"
    "---\n"
    "\n"
    "## 8.3 What changed in the E16 execution + truth-reconciliation pass "
    "(2026-10-06 / 2026-10-09)\n"
    "\n"
    "§8.2 above is the dated record of the *preparation* pass and is kept as\n"
    "written. What followed, in order:\n"
    "\n"
    "1. **Execution (2026-10-06, `docs/authorization.md` §24).** The §24\n"
    "   confirmation string was typed in-session (`authorization.granted=true`,\n"
    "   session `2026-10-06T12:51:00.688052+00:00`) and batch B6 ran\n"
    "   sequentially: arm `qwen1_5b` **COMPLETED** (48/99 calls, best 0.8333,\n"
    "   mean 0.7604, `result.json` at 12:53:18) and arm `llama3_2`\n"
    "   **INCOMPLETE** (54/99 calls, 51 ok / 3 non-retryable `TimeoutError`,\n"
    "   4/4 generations, no `result.json`, `failure.json` at 13:03:06, driver\n"
    "   exit 4). Gate `E16_AUTHORIZATION_GRANTED` is `False` again and §24\n"
    "   never resumes an incomplete batch.\n"
    "2. **Recovery sheet (§25).** Prepared, **not** authorized, **not**\n"
    "   executed, 0 provider calls; its confirmation string has never been\n"
    "   typed.\n"
    "3. **Truth reconciliation (2026-10-09, offline).** Every current-status\n"
    "   document was rewritten from the artifacts: `README.md`,\n"
    "   `context.md`, `docs/experiment.md`, `docs/architecture.md`,\n"
    "   `docs/PACKAGE_MANIFEST.md` (this section), `docs/review1_demo.md`,\n"
    "   `docs/review1_evidence.md`, `docs/authorization.md` (header + §23\n"
    "   pointer only — §23/§24/§25 bodies untouched),\n"
    "   `src/evoagent/experiments/e16_crossmodel.py` docstring,\n"
    "   `scripts/run_e16.py` docstring + refusal text,\n"
    "   `scripts/preflight_e16.py` check 17, and\n"
    "   `tests/experiments/test_e16_preparation.py::test_docs_state_e16_reconciled`.\n"
    "   Call accounting reconciled to **1,720 (E0–E15) + 102 (E16) = 1,822**;\n"
    "   the dashboard now reports both scopes and 29 artifacts (28 completed\n"
    "   + 1 incomplete). The dated 2026-09-30 snapshots under\n"
    "   `results/final/final_research/` were **not** rewritten — they carry a\n"
    "   dated correction notice instead.\n"
    "   Source: `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.\n"
    "\n"
    "---\n",
)

# ------------------------------------------ dated snapshots: front notices --
LIMIT_NOTICE = """> **CORRECTION NOTICE (added 2026-10-09 — the body below is unchanged).**
>
> This file is the dated **2026-09-30** snapshot and is preserved as
> historical evidence. Two classes of statement in it were superseded by
> events that had not happened when it was generated:
>
> 1. **§1.7** "E16 BLOCKED → all cross-model RQs unavailable" and **§4.1**
>    "E16 BLOCKED — second model not installed" are **stale**. The second
>    model (`llama3.2:latest`, 2.02 GB) was installed with explicit user
>    approval on 2026-10-06, and `docs/authorization.md` **§24** was
>    authorized in-session and **SPENT** the same day: arm `qwen1_5b`
>    **COMPLETED** (48/99 calls, best 0.8333, mean 0.7604) and arm
>    `llama3_2` **INCOMPLETE** (54/99 calls, 51 ok / 3 non-retryable
>    `TimeoutError`, 4/4 generations, no `result.json`).
> 2. **The conclusion survives.** Cross-model RQs remain **unavailable**,
>    because the §25 recovery sheet is PREPARED / NOT AUTHORIZED / NOT
>    EXECUTED (0 calls) and validity rule 7 requires an *executed and
>    completed* E16 with two finished arms.
>
> Current wording: `docs/experiment.md`, `README.md`. Reconciliation:
> `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.

"""

replace_sub(
    "results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md",
    "# Limitations and Unavailable Evidence\n\n**Generated:** 2026-09-30  \n"
    "**Project:** EvoAgent Final Research Synthesis\n\n---\n\n",
    "# Limitations and Unavailable Evidence\n\n**Generated:** 2026-09-30  \n"
    "**Project:** EvoAgent Final Research Synthesis\n\n---\n\n"
    + LIMIT_NOTICE
    + "---\n\n",
)

RQ_NOTICE = """> **CORRECTION NOTICE (added 2026-10-09 — the body below is unchanged).**
>
> This synthesis is the dated **2026-09-30** snapshot and is preserved as
> historical evidence. The following statements are **superseded** by the
> 2026-10-06 E16 execution:
>
> | Stale statement in this file | Reconciled fact |
> |---|---|
> | §C matrix row `🟡 BLOCKED / UNPERFORMED — Second model not installed` | **E16 PARTIALLY EXECUTED** (2026-10-06, §24): `qwen1_5b` COMPLETED 48/99; `llama3_2` INCOMPLETE 54/99, no `result.json` |
> | `E16 excluded from totals — BLOCKED / UNPERFORMED` | `1,720 (E0–E15) + 102 (E16) = **1,822**` |
> | §D "**E16 BLOCKED Statement**" (whole section) | Replaced by `docs/authorization.md` §24 (executed) + §25 (recovery prepared, untyped, 0 calls) |
> | Limitation 3 `E16 cross-model BLOCKED: No second model installed` | Cross-model RQs are still unavailable, but because arm 2 is **incomplete** and the §25 recovery is unauthorized — not because the model is absent |
> | Closing `🟡 Explicitly BLOCKED / UNANSWERED: E16` | `🟡 PARTIALLY EXECUTED + UNANSWERED: E16` |
> | `test_protected_artifacts_intact — 2 passed` (L197) | `test_protected_artifacts_are_unchanged — 1 passed` |
>
> Test-count claims in this file (910 passed) are a dated snapshot too;
> the live count is whatever `pytest -q --ignore=tests/repo/test_evaluation.py`
> reports today.
>
> Current wording: `docs/experiment.md`, `README.md`, `context.md`.
> Reconciliation: `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.

"""

replace_sub(
    "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
    "# EvoAgent Final Research Synthesis and Repository Audit\n\n"
    "**Date:** 2026-09-30  \n"
    "**Status:** Research-complete with documented limitations  \n"
    "**Zero new provider calls / model pulls during finalization:** CONFIRMED\n\n"
    "---\n\n",
    "# EvoAgent Final Research Synthesis and Repository Audit\n\n"
    "**Date:** 2026-09-30  \n"
    "**Status:** Research-complete with documented limitations  \n"
    "**Zero new provider calls / model pulls during finalization:** CONFIRMED\n\n"
    "---\n\n"
    + RQ_NOTICE
    + "---\n\n",
)

print("part 4 done")
