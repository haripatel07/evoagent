"""Task 2b — repair the stale current-status E16 record in living documents.

Two primitives:
  * ``replace_containing(path, marker, text)`` — replace the unique whole line
    whose content contains ``marker``.
  * ``replace_sub(path, old, new)`` — replace the unique exact substring ``old``.

Every call asserts the anchor is unique, so a shifted file fails loudly instead
of silently corrupting text. Dated snapshot documents under
results/final/final_research/ are handled by a separate notice script.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def replace_containing(path: str, marker: str, new_text: str) -> None:
    p = ROOT / path
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    hits = [i for i, ln in enumerate(lines) if marker in ln]
    if len(hits) != 1:
        sys.exit(f"{path}: {len(hits)} lines contain {marker!r}")
    i = hits[0]
    ending = "\n" if lines[i].endswith("\n") else ""
    body = new_text[:-1] if new_text.endswith("\n") else new_text
    lines[i] = body + ending
    p.write_text("".join(lines), encoding="utf-8")
    print(f"OK line  {path}:{i + 1}")


def replace_sub(path: str, old: str, new: str) -> None:
    p = ROOT / path
    text = p.read_text(encoding="utf-8")
    n = text.count(old)
    if n != 1:
        sys.exit(f"{path}: {n} occurrences of {old[:120]!r}")
    p.write_text(text.replace(old, new), encoding="utf-8")
    print(f"OK sub  {path}: {old[:70]!r}")


# ---------------------------------------------------------------- README --
replace_sub(
    "README.md",
    "\n\n\n**Completed — all EXECUTED",
    "\n\n**Completed — all EXECUTED",
)

replace_sub(
    "README.md",
    "**Total provider calls (E0–E15):** 1,720, summed from the 27 completed "
    "`result.json` artifacts.",
    "**Total provider calls:** 1,822 — 1,720 across the 27 completed E0–E15 "
    "`result.json` artifacts, plus 48 (E16 arm `qwen1_5b`, COMPLETED) and 54 "
    "(E16 arm `llama3_2`, INCOMPLETE, recorded in its `failure.json`). "
    "Per-scope reconciliation: "
    "[`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`]"
    "(results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md).",
)

replace_sub(
    "README.md",
    "**Prepared, not executed:** **E16 (cross-model)** — the alternative second "
    "model (`llama3.2`, 2.02 GB) was pulled on 2026-10-06 with explicit user "
    "approval, and E16 infrastructure now exists (`src/evoagent/experiments/"
    "e16_crossmodel.py`, `scripts/run_e16.py`, `scripts/preflight_e16.py`, "
    "`tests/experiments/test_e16_preparation.py`) with its sheet at "
    "`docs/authorization.md` **§24**. The sheet's exact confirmation string has "
    "**never been typed**, the gate is closed and no batch has been "
    "authorized: **E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED**, 0 provider "
    "calls. Cross-model conclusions remain unavailable until E16 actually "
    "executes under a fresh in-session authorization (validity rule 7).",
    "**Partially executed:** **E16 (cross-model)** — the alternative second "
    "model (`llama3.2`, 2.02 GB) was pulled on 2026-10-06 with explicit user "
    "approval, and the batch was authorized and run the same day under "
    "`docs/authorization.md` **§24** (confirmation string SPENT; gate "
    "`E16_AUTHORIZATION_GRANTED` is closed again and ships `False`). Arm "
    "`qwen1_5b` **COMPLETED** (48/99 calls, best 0.8333, mean 0.7604); arm "
    "`llama3_2` is **INCOMPLETE** (54/99 calls used, 51 ok / 3 non-retryable "
    "`TimeoutError`, 4/4 generations, no `result.json`); the driver exited 4. "
    "The **§25** recovery sheet is **PREPARED / NOT AUTHORIZED / NOT "
    "EXECUTED**, 0 provider calls, and its confirmation string has never been "
    "typed. Cross-model conclusions remain unavailable until that recovery "
    "executes under a fresh in-session authorization (validity rule 7).",
)

replace_sub(
    "README.md",
    "- Cross-model generalization (E16) is **prepared but not authorized and "
    "not executed** (`docs/authorization.md` §24); the second model was "
    "installed with user approval on 2026-10-06, so no claim generalizes "
    "beyond `qwen2.5:1.5b` until E16 runs.",
    "- Cross-model generalization (E16) is **only partially executed** "
    "(`docs/authorization.md` §24, 2026-10-06): arm `qwen2.5:1.5b` completed "
    "(48 calls), arm `llama3.2` is incomplete (54 calls, no `result.json`), "
    "and the §25 recovery is prepared but **not authorized and not executed** "
    "(0 calls) — so no claim generalizes beyond `qwen2.5:1.5b`.",
)

# ------------------------------------------------------- docs/experiment.md --
replace_containing(
    "docs/experiment.md",
    "UNANSWERED — E16 PREPARED",
    "| **Cross-model generalization** | Does the conclusion hold on a second "
    "model? | **UNANSWERED — E16 PARTIALLY EXECUTED** (§24 authorized and "
    "spent 2026-10-06; arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` "
    "INCOMPLETE 54/99 calls, no `result.json`; §25 recovery PREPARED / NOT "
    "AUTHORIZED / NOT EXECUTED) | E16 |",
)

replace_containing(
    "docs/experiment.md",
    "**Prepared, not yet executable:** E16 (cross-model)",
    "**Partially executed:** E16 (cross-model) — **E16 PARTIALLY EXECUTED** "
    "(`docs/authorization.md` §24, authorized in-session and spent 2026-10-06): "
    "arm `qwen1_5b` **COMPLETED** with 48/99 provider calls (best 0.8333, mean "
    "0.7604); arm `llama3_2` is **INCOMPLETE** after 54/99 provider calls "
    "(51 ok, 3 non-retryable `TimeoutError`, 4/4 generations) and never wrote "
    "`result.json`. The gate ships closed again. The **§25 recovery sheet is "
    "PREPARED / NOT AUTHORIZED / NOT EXECUTED** (0 provider calls), so "
    "cross-model claims stay unavailable under validity rule 7.",
)

replace_sub(
    "docs/experiment.md",
    "**E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED** (`docs/authorization.md` "
    "§24: infrastructure + sheet exist, second model available since "
    "2026-10-06, 0 authorized batches, 0 provider calls).",
    "**E16 PARTIALLY EXECUTED** (`docs/authorization.md` §24: batch authorized "
    "in-session and spent 2026-10-06 — arm `qwen1_5b` COMPLETED 48/99 calls, "
    "arm `llama3_2` INCOMPLETE 54/99 calls with no `result.json`; §25 recovery "
    "PREPARED / NOT AUTHORIZED / NOT EXECUTED, 0 calls).",
)

replace_sub(
    "docs/experiment.md",
    "E16 PLANNED / UNPERFORMED (BLOCKED — second model not installed). Never "
    "present unexecuted or partial rows as completed.",
    "**E16 PARTIALLY EXECUTED (§24, 2026-10-06)** — batch B6 authorized "
    "in-session, confirmation string SPENT; `qwen1_5b` COMPLETED (48/99 calls) "
    "and `llama3_2` INCOMPLETE (54/99 calls, 3 non-retryable timeouts, no "
    "`result.json`); §25 recovery prepared, not authorized, not executed. "
    "Never present unexecuted or partial rows as completed.",
)

replace_sub(
    "docs/experiment.md",
    "B6 (E16, **PREPARED / NOT AUTHORIZED / NOT EXECUTED**, "
    "`docs/authorization.md` §24)",
    "B6 (E16, **PARTIALLY EXECUTED** per §24, §25 recovery prepared and not "
    "authorized, `docs/authorization.md`)",
)

replace_sub(
    "docs/experiment.md",
    "**E16 PREPARED (2026-10-06) / NOT AUTHORIZED / NOT EXECUTED** — ",
    "**E16 PARTIALLY EXECUTED (2026-10-06, §24)** — ",
)

replace_sub(
    "docs/experiment.md",
    "`docs/authorization.md` §24 sheet with its exact string on file but never "
    "typed, gate closed)",
    "`docs/authorization.md` §24 sheet, exact string **SPENT**, gate closed "
    "again after the run)",
)

replace_sub(
    "docs/experiment.md",
    "budgets recomputed from source: **198 max / 156 expected** for the fresh "
    "pair;",
    "budgets recomputed from source: **198 max / 156 expected** for the fresh "
    "pair (arm `qwen1_5b` **COMPLETED 48/99**; arm `llama3_2` **INCOMPLETE "
    "54/99**, no `result.json`);",
)

replace_sub(
    "docs/experiment.md",
    "**no batch authorized, 0 provider calls, cross-model conclusions still "
    "unavailable** (validity rule 7 requires an executed E16)",
    "**102 provider calls spent (48 + 54), cross-model conclusions still "
    "unavailable** (validity rule 7 requires a *completed* E16; §25 recovery "
    "prepared, not authorized, not executed)",
)

replace_sub(
    "docs/experiment.md",
    "so E16 is **E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED**; the sheet's "
    "exact confirmation string has never been typed, no batch has been "
    "authorized and no provider call has been made. The §23 status above is "
    "kept as the dated record of the blocked state.",
    "so E16 was **PREPARED / NOT AUTHORIZED / NOT EXECUTED** as of that pass. "
    "The §23 status above is kept as the dated record of the blocked state. "
    "**Execution update (2026-10-06, CURRENT):** §24 was then authorized "
    "in-session and its exact confirmation string was **SPENT**; batch B6 ran "
    "sequentially — arm `qwen1_5b` **COMPLETED** (48/99 calls, best 0.8333, "
    "mean 0.7604), arm `llama3_2` **INCOMPLETE** (54/99 calls, 51 ok / 3 "
    "non-retryable `TimeoutError`, 4/4 generations, no `result.json`, driver "
    "exit 4). The gate ships closed again (`E16_AUTHORIZATION_GRANTED = "
    "False`) and this sheet never resumes an incomplete batch; the **§25 "
    "recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls)**, "
    "so cross-model claims remain unavailable under validity rule 7. "
    "Reconciliation: "
    "`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.",
)

replace_sub(
    "docs/experiment.md",
    "**Totals (measured, 2026-09-30):** **1,720 provider calls** — the exact "
    "sum of `budget_used_calls` across the 27 completed `result.json` "
    "artifacts under `results/final/` (E0–E15).",
    "**Totals (measured):** **1,720 provider calls for E0–E15** (measured "
    "2026-09-30) — the exact sum of `budget_used_calls` across the 27 "
    "completed `result.json` artifacts under `results/final/`; **+102 for "
    "E16** (48 arm `qwen1_5b` + 54 arm `llama3_2`, measured 2026-10-06) = "
    "**1,822 total**.",
)

replace_sub(
    "docs/experiment.md",
    "E16 excluded — **E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED** (§24, 0 "
    "calls). Latency",
    "E16's 102 calls are reported separately because one arm is incomplete; "
    "per-scope reconciliation: "
    "`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`. "
    "Latency",
)

replace_sub(
    "docs/experiment.md",
    "E16 (cross-model) is **E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED** "
    "(§24); until it executes, no claim generalizes beyond this model.",
    "E16 (cross-model) is **PARTIALLY EXECUTED** (§24: `qwen1_5b` COMPLETED "
    "48/99, `llama3_2` INCOMPLETE 54/99; §25 recovery prepared, not "
    "authorized, not executed); until both arms complete, no claim generalizes "
    "beyond this model.",
)

print("README.md + docs/experiment.md done")
