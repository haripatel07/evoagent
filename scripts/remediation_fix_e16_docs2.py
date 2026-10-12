"""Task 2b (part 2) — context.md, PACKAGE_MANIFEST, architecture.md,
authorization.md header/pointers, review1 docs, and the R-05 broken citations.

Each helper asserts a unique anchor; a shifted file fails loudly.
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


# ------------------------------------------------------------- context.md --
replace_sub(
    "context.md",
    "1,720 provider calls); E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED "
    "(`docs/authorization.md` §24, 0 calls).",
    "1,720 provider calls, 1,822 including E16); E16 PARTIALLY EXECUTED "
    "(`docs/authorization.md` §24, authorized in-session and spent "
    "2026-10-06: arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` "
    "INCOMPLETE 54/99 calls with no `result.json`; §25 recovery PREPARED / "
    "NOT AUTHORIZED / NOT EXECUTED, 0 calls).",
)

replace_sub(
    "context.md",
    "the research program planned in §13 was then executed (E0–E15, COMPLETED; "
    "E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED per §24)",
    "the research program planned in §13 was then executed (E0–E15, COMPLETED; "
    "E16 PARTIALLY EXECUTED per §24 with the §25 recovery prepared, not "
    "authorized, not executed)",
)

replace_sub(
    "context.md",
    "**E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED** (`docs/authorization.md` "
    "§24: second model installed with approval 2026-10-06, infrastructure + "
    "sheet ready, no authorized batch, 0 calls)",
    "**E16 PARTIALLY EXECUTED** (2026-10-06, `docs/authorization.md` §24 "
    "authorized and spent: arm `qwen1_5b` COMPLETED 48/99 calls, arm "
    "`llama3_2` INCOMPLETE 54/99 calls, no `result.json`; §25 recovery "
    "PREPARED / NOT AUTHORIZED / NOT EXECUTED, 0 calls); **1,822 provider "
    "calls total**",
)

replace_sub(
    "context.md",
    "| Cross-model comparison (second local model) | **E16 PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED** — `llama3.2:latest` (2.02 GB, the documented "
    "alternative) installed with user approval on 2026-10-06; E16 module, "
    "driver, preflight, tests and §24 sheet exist; the sheet's confirmation "
    "string has never been typed and no batch is authorized (`ollama pull` "
    "still requires user approval for any further model) |",
    "| Cross-model comparison (second local model) | **E16 PARTIALLY EXECUTED** "
    "— `llama3.2:latest` (2.02 GB, the documented alternative) installed with "
    "user approval on 2026-10-06; §24 authorized in-session and SPENT the same "
    "day; arm `qwen1_5b` COMPLETED 48/99 calls (best 0.8333), arm `llama3_2` "
    "INCOMPLETE 54/99 calls (51 ok, 3 non-retryable `TimeoutError`, no "
    "`result.json`); gate closed again; §25 recovery prepared, not authorized, "
    "not executed (`ollama pull` still requires user approval for any further "
    "model) |",
)

replace_sub(
    "context.md",
    "the E0–E16 matrix — 27 completed `result.json` artifacts under "
    "`results/final/`, 1,720 provider calls, all under per-sheet in-session "
    "authorization with the gate closed afterwards.",
    "the E0–E16 matrix — 28 completed `result.json` artifacts plus 1 honest "
    "`failure.json` under `results/final/`, 1,822 provider calls (1,720 for "
    "E0–E15 + 102 for E16), all under per-sheet in-session authorization with "
    "the gate closed afterwards.",
)

replace_sub(
    "context.md",
    "**Research status: the authorized program is finished.** E0–E15 are "
    "COMPLETED and their evidence is immutable; E16 (cross-model) is "
    "**PREPARED / NOT AUTHORIZED / NOT EXECUTED** (`docs/authorization.md` "
    "§24) — infrastructure and sheet exist, but nothing awaits authorization: "
    "the §24 confirmation string has never been typed and the gate is closed.",
    "**Research status: E0–E15 finished and immutable; E16 partial.** E0–E15 "
    "are COMPLETED and their evidence is immutable; E16 (cross-model) is "
    "**PARTIALLY EXECUTED** (`docs/authorization.md` §24 — authorized "
    "in-session and spent 2026-10-06: arm `qwen1_5b` COMPLETED 48/99 calls, "
    "arm `llama3_2` INCOMPLETE 54/99 calls with no `result.json`) — the gate "
    "is closed again and §24 never resumes an incomplete batch; the §25 "
    "recovery sheet exists but its confirmation string has never been typed, "
    "so recovery requires a fresh in-session authorization.",
)

replace_sub(
    "context.md",
    "**The cycle is complete except for E16 (prepared, not authorized, not "
    "executed — `docs/authorization.md` §24).**",
    "**The cycle is complete except for the second E16 arm (arm `llama3_2` "
    "incomplete — `docs/authorization.md` §24) and its §25 recovery (prepared, "
    "not authorized, not executed).**",
)

replace_sub(
    "context.md",
    "**E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED** (§24); analysis (E12) "
    "and synthesis",
    "**E16 PARTIALLY EXECUTED** (§24, 102 calls; §25 recovery prepared, not "
    "authorized, not executed); analysis (E12) and synthesis",
)

replace_sub(
    "context.md",
    "| B6 | E16 cross-model | **PREPARED / NOT AUTHORIZED / NOT EXECUTED** "
    "(`docs/authorization.md` §24) — alternative second model `llama3.2` "
    "pulled 2026-10-06 with user approval; E16 module/driver/preflight/test/"
    "sheet now exist; no batch authorized, 0 provider calls, confirmation "
    "string on file but never typed |",
    "| B6 | E16 cross-model | **PARTIALLY EXECUTED** (`docs/authorization.md` "
    "§24, authorized and spent 2026-10-06) — arm `qwen1_5b` COMPLETED 48/99 "
    "provider calls (best 0.8333); arm `llama3_2` INCOMPLETE 54/99 provider "
    "calls (51 ok, 3 non-retryable `TimeoutError`), no `result.json`, driver "
    "exit 4; gate closed again; §25 recovery prepared, not authorized, not "
    "executed, 0 provider calls |",
)

# ------------------------------------------------- docs/PACKAGE_MANIFEST.md --
replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "**Research status:** E0–E15 **COMPLETED** (27 result artifacts, 1,720 "
    "provider calls); E16 **PREPARED / NOT AUTHORIZED / NOT EXECUTED** "
    "(`docs/authorization.md` §24, 0 calls); RQ-1 answered *not demonstrated*; "
    "RQ-S4 **unanswered**",
    "**Research status:** E0–E15 **COMPLETED** (27 result artifacts, 1,720 "
    "provider calls); E16 **PARTIALLY EXECUTED** (`docs/authorization.md` §24, "
    "2026-10-06 — arm `qwen1_5b` COMPLETED 48/99, arm `llama3_2` INCOMPLETE "
    "54/99, no `result.json`; §25 recovery PREPARED / NOT AUTHORIZED / NOT "
    "EXECUTED, 0 calls); **1,822 provider calls total**; RQ-1 answered *not "
    "demonstrated*; RQ-S4 **unanswered**",
)

replace_sub(
    "docs/PACKAGE_MANIFEST.md",
    "| Cross-model (E16) | **PREPARED / NOT AUTHORIZED / NOT EXECUTED** — "
    "second model (`llama3.2:latest`) installed with user approval 2026-10-06; "
    "E16 module/driver/preflight/tests/§24 sheet exist; gate closed, 0 calls |",
    "| Cross-model (E16) | **PARTIALLY EXECUTED** (§24, 2026-10-06) — second "
    "model (`llama3.2:latest`) installed with user approval 2026-10-06; arm "
    "`qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls "
    "(no `result.json`); gate closed again; §25 recovery prepared, not "
    "authorized, not executed, 0 calls |",
)

# ------------------------------------------------------ docs/architecture.md --
replace_sub(
    "docs/architecture.md",
    "cross-model comparison (E16) is **E16 PREPARED / NOT AUTHORIZED / NOT "
    "EXECUTED** (`docs/authorization.md` §24) — the alternative second model "
    "`llama3.2` was installed with user approval on 2026-10-06 and the E16 "
    "module, driver, preflight, tests and sheet were built on 2026-10-06; "
    "what is still missing is an authorized batch and an in-session "
    "confirmation (gate closed, 0 calls).",
    "cross-model comparison (E16) is **E16 PARTIALLY EXECUTED** "
    "(`docs/authorization.md` §24, authorized in-session and spent "
    "2026-10-06) — the alternative second model `llama3.2` was installed with "
    "user approval on 2026-10-06 and batch B6 then ran: arm `qwen1_5b` "
    "COMPLETED (48/99 calls), arm `llama3_2` INCOMPLETE (54/99 calls, no "
    "`result.json`). The gate is closed again and §24 never resumes that "
    "batch; the **§25** recovery sheet is PREPARED / NOT AUTHORIZED / NOT "
    "EXECUTED (0 calls).",
)

replace_sub(
    "docs/architecture.md",
    "asserted unchanged by `tests/experiments/test_b3_batch.py::"
    "test_protected_artifacts_intact`.",
    "asserted unchanged by `tests/experiments/test_b3_batch.py::"
    "test_protected_artifacts_are_unchanged`.",
)

# ------------------------------------------------------ docs/authorization.md --
replace_sub(
    "docs/authorization.md",
    "> Status: **ACTIVE and successfully used twice.** (1)",
    "> Status: **ACTIVE and successfully used for every executed batch "
    "(Phase 12 pilot, E0, E1, E2/E4, B3A, E8 ×3, E13, E14, E15, E16 §24); "
    "the first two uses are enumerated here.** (1)",
)

replace_sub(
    "docs/authorization.md",
    "E16 (cross-model) is **PREPARED / NOT AUTHORIZED / NOT EXECUTED** (§24): "
    "its second model (`llama3.2`, the design's documented alternative) was "
    "installed with explicit user approval on 2026-10-06, E16 infrastructure "
    "now exists, and the §24 confirmation string has never been typed — gate "
    "`E16_AUTHORIZATION_GRANTED` stays `False`.",
    "E16 (cross-model) is **PARTIALLY EXECUTED** (§24): its second model "
    "(`llama3.2`, the design's documented alternative) was installed with "
    "explicit user approval on 2026-10-06 and batch B6 was authorized "
    "in-session the same day — the §24 confirmation string was **SPENT** — "
    "after which arm `qwen1_5b` COMPLETED (48/99 calls) and arm `llama3_2` "
    "ran INCOMPLETE (54/99 calls, no `result.json`). Gate "
    "`E16_AUTHORIZATION_GRANTED` is `False` again and §24 never resumes an "
    "incomplete batch; the **§25** recovery sheet is PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED (0 calls) and its confirmation string has "
    "never been typed.",
)

replace_sub(
    "docs/authorization.md",
    "E16 (cross-model) was BLOCKED until a second local model was installed "
    "with user approval (`ollama pull`) — **update (2026-10-06):** the "
    "approved pull happened (`llama3.2`, the design's documented alternative) "
    "and E16 now has its own prepared sheet (§24), still untyped and "
    "unauthorized.",
    "E16 (cross-model) was BLOCKED until a second local model was installed "
    "with user approval (`ollama pull`) — **update (2026-10-06):** the "
    "approved pull happened (`llama3.2`, the design's documented "
    "alternative), E16 got its own sheet (§24), and that sheet was typed "
    "in-session and **SPENT** on 2026-10-06: arm `qwen1_5b` COMPLETED (48/99 "
    "calls), arm `llama3_2` INCOMPLETE (54/99 calls, no `result.json`). §24 is "
    "spent and never resumes that batch; the **§25** recovery sheet (0 calls) "
    "is the only remaining path and its string has never been typed.",
)

replace_sub(
    "docs/authorization.md",
    "§23 above is kept as the dated record of the blocked state; the current "
    "E16 status is **§24: PREPARED / NOT AUTHORIZED / NOT EXECUTED**. "
    "Cross-model claims still require an executed E16 (validity rule 7).",
    "§23 above is kept as the dated record of the blocked state; the current "
    "E16 status is **§24: EXECUTED 2026-10-06 — arm 1 COMPLETED / arm 2 "
    "INCOMPLETE**, with **§25** the prepared-but-unauthorized recovery. "
    "Cross-model claims still require a *completed* E16 (validity rule 7).",
)

# --------------------------------------------------------- docs/review1_*.md --
replace_sub(
    "docs/review1_demo.md",
    "no demo step was changed. Research (E0–E16) status is in "
    "`docs/experiment.md` and `results/final/final_research/`.",
    "no demo step was changed. Research (E0–E16) status is in "
    "`docs/experiment.md` and `results/final/final_research/`. "
    "**Update (2026-10-09):** E16 status reconciled from PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED to **PARTIALLY EXECUTED** (§24 authorized and "
    "spent 2026-10-06 — arm `qwen1_5b` COMPLETED 48/99, arm `llama3_2` "
    "INCOMPLETE 54/99, no `result.json`; §25 recovery prepared, not "
    "authorized, not executed); see "
    "`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.",
)

replace_sub(
    "docs/review1_demo.md",
    "E0–E15 COMPLETED (27 artifacts, 1,720 calls), E16 PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED, RQ-S4 unanswered",
    "E0–E15 COMPLETED (27 artifacts, 1,720 calls), E16 PARTIALLY EXECUTED "
    "(§24, 102 calls — arm `qwen1_5b` COMPLETED, arm `llama3_2` INCOMPLETE; "
    "§25 recovery prepared, not authorized, not executed), 1,822 calls total, "
    "RQ-S4 unanswered",
)

replace_sub(
    "docs/review1_evidence.md",
    "test count 881 → 910 and E16 status reconciled to PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED after the 2026-10-06 E16 preparation pass).",
    "test count 881 → 910 and E16 status reconciled to PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED after the 2026-10-06 E16 preparation pass; "
    "**E16 status reconciled again 2026-10-09 to PARTIALLY EXECUTED** — §24 "
    "authorized in-session and spent 2026-10-06, arm `qwen1_5b` COMPLETED "
    "48/99, arm `llama3_2` INCOMPLETE 54/99, no `result.json`, §25 recovery "
    "prepared but not authorized and not executed; see "
    "`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`).",
)

replace_sub(
    "docs/review1_evidence.md",
    "experiment matrix **E0–E15 COMPLETED** (2026-09-27 → 2026-09-30) and "
    "**E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED** (`docs/experiment.md`, "
    "`docs/authorization.md` §24); no cloud or paid API fallback is permitted",
    "experiment matrix **E0–E15 COMPLETED** (2026-09-27 → 2026-09-30) and "
    "**E16 PARTIALLY EXECUTED** (2026-10-06, `docs/experiment.md`, "
    "`docs/authorization.md` §24 — arm `qwen1_5b` COMPLETED 48/99, arm "
    "`llama3_2` INCOMPLETE 54/99; §25 recovery prepared, not authorized, not "
    "executed); no cloud or paid API fallback is permitted",
)

replace_sub(
    "docs/review1_evidence.md",
    "RQ-S4 unanswered; E16 prepared but not authorized and not executed; small "
    "benchmark tasks;",
    "RQ-S4 unanswered; E16 only partially executed (one arm complete, one "
    "incomplete) with its recovery neither authorized nor executed; small "
    "benchmark tasks;",
)

replace_sub(
    "docs/review1_evidence.md",
    "experiment matrix **E0–E15 EXECUTED / COMPLETED**, **E16 cross-model "
    "PREPARED / NOT AUTHORIZED / NOT EXECUTED**;",
    "experiment matrix **E0–E15 EXECUTED / COMPLETED**, **E16 cross-model "
    "PARTIALLY EXECUTED (arm 1 complete, arm 2 incomplete)**, **§25 recovery "
    "PREPARED / NOT AUTHORIZED / NOT EXECUTED**;",
)

replace_sub(
    "docs/review1_evidence.md",
    "and from the E0–E16 matrix (planned, unperformed)",
    "and from the E0–E16 matrix (E0–E15 executed, E16 partially executed)",
)

# ----------------------------------------- R-05 broken integrity citations --
replace_sub(
    "results/final/final_research/INTEGRITY_AUDIT.md",
    "**All 24 protected artifacts md5-identical** (verified by "
    "`tests/experiments/test_b3_batch.py::test_protected_artifacts_intact` — "
    "2 passed)",
    "**All 24 protected artifacts md5-identical** (verified by "
    "`tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged` "
    "— 1 passed)",
)
replace_sub(
    "results/final/final_research/INTEGRITY_AUDIT.md",
    "**Verification:** `tests/experiments/test_b3_batch.py::"
    "test_protected_artifacts_intact` — 2 PASSED",
    "**Verification:** `tests/experiments/test_b3_batch.py::"
    "test_protected_artifacts_are_unchanged` — 1 PASSED",
)
replace_sub(
    "results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md",
    "(verified by `tests/experiments/test_b3_batch.py::"
    "test_protected_artifacts_intact` — 2 passed)",
    "(verified by `tests/experiments/test_b3_batch.py::"
    "test_protected_artifacts_are_unchanged` — 1 passed)",
)

print("part 2 done")
