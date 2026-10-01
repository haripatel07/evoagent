"""
E1 recovery manifest and conservative budget accounting (engineering only).

Supports reconstructing an AUTHORIZED_RUN_FAILED E1 attempt from preserved
cache evidence without resetting the study budget. Recovery execution is
PREPARED / NOT EXECUTED and requires a separate explicit authorization.

Provenance labels on every reconstructed field:
  PROVEN        — directly observed (disk, log, or source invariant)
  RECONSTRUCTED — derived by a documented rule from proven inputs
  UNKNOWN       — not recoverable; never invented

Fail-closed rules:
  * prior budget usage may never be decreased or zeroed
  * budget_used must equal successful + failed (BudgetedLLMClient invariant)
  * unproven prior usage is charged as a conservative accounting reserve,
    so the original ceiling holds under worst-case accounting
  * recovery safety is checked against budget_used_upper_bound, never the
    favorable point estimate; UNKNOWN conservative usage refuses execution
  * incomplete telemetry stays UNKNOWN
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from evoagent.agents.llm_executor import LLMExecutor


class EvidenceSource(str, Enum):
    PROVEN = "PROVEN"
    RECONSTRUCTED = "RECONSTRUCTED"
    UNKNOWN = "UNKNOWN"


class ProvenanceValue(BaseModel):
    """A value tagged with how it was established."""

    model_config = ConfigDict(use_enum_values=True)

    value: int | float | str | bool | list | dict | None
    source: EvidenceSource
    evidence: str = Field(min_length=1)


class CacheFileState(BaseModel):
    path: str
    exists: bool
    entry_count: int = Field(ge=0)
    md5: str | None = None


class HistoricalFailureRecord(BaseModel):
    """One failure from the historical (failed) attempt."""

    timestamp: str
    http_status: int | None = None
    layer: str = "provider_call"
    category: str = "http_error"
    error_class: str = "LLMError"
    message: str = ""
    budget_charged: bool = True
    source: EvidenceSource = EvidenceSource.PROVEN
    evidence: str = Field(min_length=1)


class PriorAttemptAccounting(BaseModel):
    """
    Conservative reconstruction of the failed attempt's call accounting.

    Three provenance levels are kept side by side:
      * ``failed_calls_lower_bound`` / successes — directly observed
      * ``failed_calls`` / ``budget_used`` / ``budget_remaining`` —
        point estimates derived by a documented rule
      * ``*_upper_bound`` / ``budget_remaining_lower_bound`` — the
        conservative (worst-case) figures the recovery safety check uses

    ``accounting_reserve_calls`` is the gap between the point estimate and
    the conservative bound: usage charged against the ceiling that could
    not be proven one way or the other.
    """

    model_config = ConfigDict(use_enum_values=True)

    max_budget_calls: ProvenanceValue
    successful_calls: ProvenanceValue
    failed_calls_lower_bound: ProvenanceValue
    failed_calls: ProvenanceValue
    failed_calls_upper_bound: ProvenanceValue
    budget_used: ProvenanceValue
    budget_used_upper_bound: ProvenanceValue
    budget_remaining: ProvenanceValue
    budget_remaining_lower_bound: ProvenanceValue
    accounting_reserve_calls: ProvenanceValue
    retries: ProvenanceValue
    budget_invariant: str = (
        "budget_used == successful_calls + failed_calls "
        "(BudgetedLLMClient: every consume is followed by success or failure)"
    )

    @model_validator(mode="after")
    def _check_invariants(self) -> "PriorAttemptAccounting":
        known = (
            self.successful_calls.source != EvidenceSource.UNKNOWN
            and self.failed_calls.source != EvidenceSource.UNKNOWN
            and self.budget_used.source != EvidenceSource.UNKNOWN
        )
        if known:
            success = int(self.successful_calls.value or 0)
            failed = int(self.failed_calls.value or 0)
            used = int(self.budget_used.value or 0)
            if used != success + failed:
                raise ValueError(
                    "budget invariant violated: "
                    f"budget_used={used} != successful={success} + "
                    f"failed={failed}"
                )

        if self.failed_calls_upper_bound.source != EvidenceSource.UNKNOWN:
            lower = int(self.failed_calls_lower_bound.value or 0)
            point = int(self.failed_calls.value or 0)
            upper = int(self.failed_calls_upper_bound.value or 0)
            if not lower <= point <= upper:
                raise ValueError(
                    "failed-call bounds violated: "
                    f"lower={lower} point={point} upper={upper}"
                )

        if self.budget_used_upper_bound.source != EvidenceSource.UNKNOWN:
            if self.successful_calls.source == EvidenceSource.UNKNOWN:
                return self
            used_point = int(self.budget_used.value or 0)
            used_upper = int(self.budget_used_upper_bound.value or 0)
            if used_upper < used_point:
                raise ValueError(
                    "budget_used_upper_bound must be >= budget_used "
                    f"({used_upper} < {used_point})"
                )
            reserve = int(self.accounting_reserve_calls.value or 0)
            if used_upper != used_point + reserve:
                raise ValueError(
                    "reserve invariant violated: budget_used_upper_bound "
                    f"({used_upper}) != budget_used ({used_point}) + "
                    f"reserve ({reserve})"
                )
        return self


class E1RecoveryManifest(BaseModel):
    """Full recovery manifest for one AUTHORIZED_RUN_FAILED E1 attempt."""

    model_config = ConfigDict(use_enum_values=True)

    schema_version: str = "1.0"
    classification: str = "AUTHORIZED_RUN_FAILED"
    recovery_status: str = "PREPARED_NOT_EXECUTED"
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    authorization_sheet: dict = Field(default_factory=dict)
    prior_attempt: PriorAttemptAccounting
    provider_log_evidence: dict = Field(default_factory=dict)
    cache_files: list[CacheFileState] = Field(default_factory=list)
    completed_seeds: list[int] = Field(default_factory=list)
    pending_phases: list[str] = Field(default_factory=list)
    historical_attempt_failures: list[HistoricalFailureRecord] = Field(
        default_factory=list
    )
    unknowns: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @property
    def prior_budget_used(self) -> int:
        return int(self.prior_attempt.budget_used.value or 0)

    @property
    def prior_budget_used_conservative(self) -> int:
        """Worst-case prior usage (point estimate + accounting reserve)."""
        if self.prior_attempt.budget_used_upper_bound.source == (
            EvidenceSource.UNKNOWN
        ):
            return -1
        return int(self.prior_attempt.budget_used_upper_bound.value or 0)

    @property
    def prior_successful_calls(self) -> int:
        return int(self.prior_attempt.successful_calls.value or 0)

    @property
    def prior_failed_calls(self) -> int:
        return int(self.prior_attempt.failed_calls.value or 0)

    @property
    def prior_accounting_reserve(self) -> int:
        return int(self.prior_attempt.accounting_reserve_calls.value or 0)

    @property
    def max_budget_calls(self) -> int:
        return int(self.prior_attempt.max_budget_calls.value or 0)

    @property
    def remaining_budget(self) -> int:
        """Point-estimate remaining calls (reporting only)."""
        return max(0, self.max_budget_calls - self.prior_budget_used)

    @property
    def conservative_remaining_budget(self) -> int | None:
        """Remaining calls proven against worst-case prior usage."""
        if self.prior_attempt.budget_remaining_lower_bound.source == (
            EvidenceSource.UNKNOWN
        ):
            return None
        return int(self.prior_attempt.budget_remaining_lower_bound.value or 0)


class RecoveryBudgetError(RuntimeError):
    """Raised when recovery accounting cannot be proven safe (fail closed)."""


def _md5_file(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_cache_entries(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        key: value
        for key, value in raw.items()
        if isinstance(key, str) and isinstance(value, str)
    }


def inspect_cache_file(path: str | Path) -> CacheFileState:
    """Read-only inspection of one cache file (never writes)."""
    file_path = Path(path)
    exists = file_path.exists()
    entries = _load_cache_entries(file_path) if exists else {}
    return CacheFileState(
        path=str(path),
        exists=exists,
        entry_count=len(entries),
        md5=_md5_file(file_path) if exists else None,
    )


def build_recovery_manifest(
    *,
    cache_dir: str | Path,
    seeds: list[int],
    max_budget_calls: int,
    historical_failed_calls: int,
    provider_http_200: int | None = None,
    provider_http_500: int | None = None,
    provider_failure_timestamp: str = "",
    provider_failure_message: str = "",
    authorization_sheet: dict | None = None,
    prior_retries: int | None = None,
    now: datetime | None = None,
) -> E1RecoveryManifest:
    """
    Build a recovery manifest from on-disk evidence.

    Successful calls are proven from cache entry counts (successes only are
    cached). Failed calls and budget usage come from explicit inputs that
    must themselves be proven (validation error message, source invariant).
    Retries and any unproven telemetry stay UNKNOWN when ``prior_retries``
    is None.
    """
    directory = Path(cache_dir)
    cache_states = [
        inspect_cache_file(directory / f"e1_cache_seed_{seed}.json")
        for seed in seeds
    ]
    baseline_state = inspect_cache_file(directory / "e1_cache_baseline.json")

    total_entries = sum(state.entry_count for state in cache_states)
    missing_seeds = [
        seed
        for seed, state in zip(seeds, cache_states)
        if not state.exists or state.entry_count == 0
    ]
    if missing_seeds:
        raise RecoveryBudgetError(
            f"Cannot prove recovery: missing/empty seed caches {missing_seeds}"
        )
    if historical_failed_calls < 1:
        raise RecoveryBudgetError(
            "Cannot prove recovery: historical failed_calls must be >= 1 "
            "for an AUTHORIZED_RUN_FAILED attempt"
        )

    successful = total_entries
    failed_lower = historical_failed_calls
    budget_used = successful + failed_lower
    if budget_used > max_budget_calls:
        raise RecoveryBudgetError(
            f"Reconstructed budget_used={budget_used} exceeds "
            f"max_budget_calls={max_budget_calls}"
        )

    # Conservative bound: every journal HTTP 200 that is not accounted for
    # by a cached success could in principle be an application response the
    # client did not accept (each such response still charges the budget).
    # Reserve them rather than assuming they are free.
    unexplained_200: int | None = None
    if provider_http_200 is not None:
        unexplained_200 = max(0, provider_http_200 - total_entries)
        failed_upper: int | None = failed_lower + unexplained_200
        budget_used_upper: int | None = successful + failed_upper
        if budget_used_upper > max_budget_calls:
            raise RecoveryBudgetError(
                f"Conservative budget_used_upper_bound={budget_used_upper} "
                f"exceeds max_budget_calls={max_budget_calls}"
            )
    else:
        failed_upper = None
        budget_used_upper = None

    if prior_retries is None:
        retries_value = ProvenanceValue(
            value=None,
            source=EvidenceSource.UNKNOWN,
            evidence=(
                "In-process retry counter was lost with the failed process; "
                "not present in cache files or preserved artifacts."
            ),
        )
    else:
        retries_value = ProvenanceValue(
            value=prior_retries,
            source=EvidenceSource.RECONSTRUCTED,
            evidence="Caller-supplied retry count treated as reconstructed.",
        )

    log_evidence: dict = {
        "http_200_total": ProvenanceValue(
            value=provider_http_200,
            source=(
                EvidenceSource.PROVEN
                if provider_http_200 is not None
                else EvidenceSource.UNKNOWN
            ),
            evidence=(
                "Ollama GIN journal HTTP 200 count for the failed attempt."
                if provider_http_200 is not None
                else "No journal count supplied."
            ),
        ).model_dump(),
        "http_500_total": ProvenanceValue(
            value=provider_http_500,
            source=(
                EvidenceSource.PROVEN
                if provider_http_500 is not None
                else EvidenceSource.UNKNOWN
            ),
            evidence=(
                "Ollama GIN journal HTTP 500 count for the failed attempt."
                if provider_http_500 is not None
                else "No journal count supplied."
            ),
        ).model_dump(),
        "cache_entry_total": ProvenanceValue(
            value=total_entries,
            source=EvidenceSource.PROVEN,
            evidence=(
                "Sum of seed-cache entries; only successful outputs are "
                "cached (LLMCache stores successes only)."
            ),
        ).model_dump(),
    }

    discrepancy_notes: list[str] = []
    if provider_http_200 is not None:
        delta = provider_http_200 - total_entries
        discrepancy_notes.append(
            f"http_200_total ({provider_http_200}) - cache_entries "
            f"({total_entries}) = {delta}. Source audit: EvoAgent issues "
            "only POST /v1/chat/completions (llm/client.py); it never sends "
            "GET/HEAD, and ensure_loopback_provider performs no network I/O. "
            "The residual HTTP 200s therefore did NOT come from EvoAgent "
            "health checks. Their origin (non-application traffic in the "
            "journal window, or application responses the client did not "
            "accept) is UNKNOWN from preserved artifacts. The conservative "
            "accounting reserves 1 budget charge per unexplained HTTP 200."
        )
        log_evidence["http_200_minus_cache"] = ProvenanceValue(
            value=delta,
            source=EvidenceSource.RECONSTRUCTED,
            evidence="Arithmetic difference; interpretation UNKNOWN.",
        ).model_dump()

    unknowns = [
        "prior retry count (in-process counter lost)",
        (
            "whether the HTTP 500 was followed by a successful retry for the "
            "same logical call (retry relationship not provable from logs "
            "and caches alone)"
        ),
        (
            "origin of the unexplained HTTP 200 responses (EvoAgent sends "
            "only POST /v1/chat/completions, so these are not EvoAgent "
            "health checks; non-application journal traffic cannot be "
            "confirmed or excluded from preserved artifacts)"
        ),
        (
            "exact in-process failed_calls / budget_used for the historical "
            "attempt (lost with the process; lower bound 1 from the journal "
            "HTTP 500, point estimate from the recorded validation "
            "rejection, upper bound from the unexplained HTTP 200 delta)"
        ),
        "exact per-call latencies and token usage for historical attempts "
        "(not stored in cache files)",
        "in-process failure event list for the historical attempt "
        "(only the aggregate failed_calls point estimate and one journal "
        "HTTP 500 are evidenced)",
    ]

    pending: list[str] = []
    if not baseline_state.exists:
        pending.append("baseline")

    completed = [
        seed
        for seed, state in zip(seeds, cache_states)
        if state.exists and state.entry_count > 0
    ]

    historical_failures: list[HistoricalFailureRecord] = []
    if provider_http_500:
        historical_failures.append(
            HistoricalFailureRecord(
                timestamp=provider_failure_timestamp or "UNKNOWN",
                http_status=500,
                message=provider_failure_message
                or "HTTP 500 from provider during failed attempt",
                budget_charged=True,
                source=EvidenceSource.PROVEN,
                evidence=(
                    "Ollama journal HTTP 500 + validate_execution_stats "
                    "error reporting failed provider calls."
                ),
            )
        )

    return E1RecoveryManifest(
        created_at=(now or datetime.now(timezone.utc)).isoformat(),
        authorization_sheet=authorization_sheet or {},
        prior_attempt=PriorAttemptAccounting(
            max_budget_calls=ProvenanceValue(
                value=max_budget_calls,
                source=EvidenceSource.PROVEN,
                evidence="E1 sheet maximum_calls / build_research_llm_guardrails.",
            ),
            successful_calls=ProvenanceValue(
                value=successful,
                source=EvidenceSource.PROVEN,
                evidence=(
                    f"Cache entries across {len(seeds)} seed files "
                    f"(successes only): {total_entries}."
                ),
            ),
            failed_calls_lower_bound=ProvenanceValue(
                value=failed_lower,
                source=EvidenceSource.PROVEN,
                evidence=(
                    "Ollama journal records 1x HTTP 500; an HTTP >= 500 is "
                    "retryable, so BudgetedLLMClient charged at least one "
                    "budget unit for it. Failed attempts are never cached."
                ),
            ),
            failed_calls=ProvenanceValue(
                value=historical_failed_calls,
                source=EvidenceSource.RECONSTRUCTED,
                evidence=(
                    "Point estimate: the recorded validation rejection "
                    "reported 1 failed provider call (WORKLOG 2026-09-23) "
                    "and the journal shows exactly 1x HTTP 500. The "
                    "in-process counter itself was lost, so this is a "
                    "reconstruction, not a direct observation."
                ),
            ),
            failed_calls_upper_bound=ProvenanceValue(
                value=failed_upper,
                source=(
                    EvidenceSource.RECONSTRUCTED
                    if failed_upper is not None
                    else EvidenceSource.UNKNOWN
                ),
                evidence=(
                    f"failed_lower ({failed_lower}) + unexplained HTTP 200 "
                    f"delta ({unexplained_200}); each unexplained journal "
                    "HTTP 200 could be an application response the client "
                    "rejected, which would charge one more budget unit."
                    if failed_upper is not None
                    else "No journal HTTP 200 count supplied; upper bound "
                    "cannot be proven."
                ),
            ),
            budget_used=ProvenanceValue(
                value=budget_used,
                source=EvidenceSource.RECONSTRUCTED,
                evidence=(
                    "BudgetedLLMClient invariant applied to the point "
                    "estimates: budget_used == successful_calls + "
                    "failed_calls (396 + 1). Budget was not exhausted "
                    "(failure mode was failed_calls > 0, not "
                    "BudgetExhausted)."
                ),
            ),
            budget_used_upper_bound=ProvenanceValue(
                value=budget_used_upper,
                source=(
                    EvidenceSource.RECONSTRUCTED
                    if budget_used_upper is not None
                    else EvidenceSource.UNKNOWN
                ),
                evidence=(
                    "successful_calls + failed_calls_upper_bound; this "
                    "worst-case figure, not the point estimate, is what "
                    "recovery safety checks are measured against."
                    if budget_used_upper is not None
                    else "No journal HTTP 200 count supplied; conservative "
                    "prior usage cannot be proven."
                ),
            ),
            budget_remaining=ProvenanceValue(
                value=max(0, max_budget_calls - budget_used),
                source=EvidenceSource.RECONSTRUCTED,
                evidence="max_budget_calls - budget_used (point estimate).",
            ),
            budget_remaining_lower_bound=ProvenanceValue(
                value=(
                    max(0, max_budget_calls - budget_used_upper)
                    if budget_used_upper is not None
                    else None
                ),
                source=(
                    EvidenceSource.RECONSTRUCTED
                    if budget_used_upper is not None
                    else EvidenceSource.UNKNOWN
                ),
                evidence=(
                    "max_budget_calls - budget_used_upper_bound; the only "
                    "remaining figure recovery execution may plan against."
                    if budget_used_upper is not None
                    else "Cannot be derived without the journal HTTP 200 "
                    "count; recovery fails closed."
                ),
            ),
            accounting_reserve_calls=ProvenanceValue(
                value=(
                    budget_used_upper - budget_used
                    if budget_used_upper is not None
                    else None
                ),
                source=(
                    EvidenceSource.RECONSTRUCTED
                    if budget_used_upper is not None
                    else EvidenceSource.UNKNOWN
                ),
                evidence=(
                    "budget_used_upper_bound - budget_used: budget units "
                    "charged to the ceiling but not provable as either a "
                    "success or a failure."
                    if budget_used_upper is not None
                    else "Unknown without the journal HTTP 200 count."
                ),
            ),
            retries=retries_value,
        ),
        provider_log_evidence={
            **log_evidence,
            "discrepancy_notes": discrepancy_notes,
        },
        cache_files=cache_states + [baseline_state],
        completed_seeds=completed,
        pending_phases=pending,
        historical_attempt_failures=historical_failures,
        unknowns=unknowns,
        notes=[
            "Recovery execution is PREPARED / NOT EXECUTED.",
            "Prior budget usage is never reset; recovery charges new calls "
            "on top of prior_budget_used.",
            "Conservative accounting rule: budget units that cannot be "
            "proven either way are charged as accounting_reserve_calls, so "
            "the 669-call ceiling holds under worst-case prior usage.",
            "Historical failures are preserved separately from recovery-run "
            "failures and are not erased.",
            "Cache files are read-only inputs for replay.",
        ],
    )


def assert_recovery_within_budget(
    manifest: E1RecoveryManifest,
    *,
    planned_new_calls: int,
) -> None:
    """
    Fail closed unless planned new calls fit in the remaining budget.

    Safety is measured against the *conservative* remaining figure:
    max_budget - budget_used_upper_bound. A favorable point estimate is
    never sufficient. Any UNKNOWN conservative prior usage means safety
    cannot be established, so recovery is refused.
    """
    if planned_new_calls < 0:
        raise RecoveryBudgetError("planned_new_calls must be >= 0")

    if manifest.prior_attempt.budget_used.source == EvidenceSource.UNKNOWN:
        raise RecoveryBudgetError(
            "Cannot prove recovery: prior budget_used is UNKNOWN"
        )

    if manifest.prior_attempt.budget_used_upper_bound.source == (
        EvidenceSource.UNKNOWN
    ):
        raise RecoveryBudgetError(
            "Cannot prove recovery: conservative prior usage "
            "(budget_used_upper_bound) is UNKNOWN"
        )

    remaining = manifest.conservative_remaining_budget
    if remaining is None:
        raise RecoveryBudgetError(
            "Cannot prove recovery: conservative remaining budget is UNKNOWN"
        )

    if planned_new_calls > remaining:
        raise RecoveryBudgetError(
            f"Planned recovery calls ({planned_new_calls}) exceed remaining "
            f"budget ({remaining} = {manifest.max_budget_calls} - "
            f"{manifest.prior_budget_used_conservative} conservative prior "
            f"usage); refusing recovery"
        )


def default_recovery_planned_calls(
    manifest: E1RecoveryManifest,
    *,
    baseline_tasks: int = 18,
    probe_allowance: int = 1,
    retry_headroom: int = 2,
    evolution_uncached_allowance: int = 3,
) -> int:
    """
    Conservative planned new-call count for recovery.

    Baseline is pending (18 tasks). Probe and evolution are expected to hit
    preserved caches; small allowances cover a non-cached historical failure
    key and retry headroom. Fail closed via assert_recovery_within_budget.
    """
    pending_baseline = 1 if "baseline" in manifest.pending_phases else 0
    return (
        pending_baseline * baseline_tasks
        + probe_allowance
        + evolution_uncached_allowance
        + retry_headroom
    )


def seed_executor_from_manifest(
    executor: LLMExecutor,
    manifest: E1RecoveryManifest,
) -> dict:
    """
    Pre-charge an executor with prior-attempt accounting (before any calls).

    Charges the *conservative* prior usage (point estimate plus accounting
    reserve) so the original ceiling can never be breached even under
    worst-case prior accounting. Keeps this-run failed_calls at 0 so
    validate_execution_stats still rejects *new* failures; historical
    failures are tracked separately. Returns the historical failure block
    for report metadata.
    """
    assert_recovery_within_budget(
        manifest,
        planned_new_calls=default_recovery_planned_calls(manifest),
    )

    executor.seed_prior_usage(
        prior_successful_calls=manifest.prior_successful_calls,
        prior_failed_calls=manifest.prior_failed_calls,
        prior_budget_used=manifest.prior_budget_used,
        accounting_reserve_calls=manifest.prior_accounting_reserve,
        reason=(
            "E1 AUTHORIZED_RUN_FAILED recovery: prior usage (plus "
            "conservative accounting reserve) charged so the 669-call "
            "study budget is never reset."
        ),
    )

    return {
        "historical_attempt_failures": [
            failure.model_dump()
            for failure in manifest.historical_attempt_failures
        ],
        "prior_attempt_accounting": manifest.prior_attempt.model_dump(),
        "recovery_status": manifest.recovery_status,
        "classification": manifest.classification,
        "unknowns": list(manifest.unknowns),
        "conservative_accounting": {
            "prior_budget_used_point_estimate": manifest.prior_budget_used,
            "prior_budget_used_conservative": (
                manifest.prior_budget_used_conservative
            ),
            "accounting_reserve_calls": manifest.prior_accounting_reserve,
            "remaining_point_estimate": manifest.remaining_budget,
            "remaining_conservative": manifest.conservative_remaining_budget,
            "rule": (
                "Recovery charges the conservative prior usage; the point "
                "estimate is reporting-only."
            ),
        },
    }


def combined_execution_stats(
    recovery_stats: dict,
    manifest: E1RecoveryManifest,
) -> dict:
    """
    Merge recovery-run stats with prior-attempt accounting for reporting.

    ``recovery_stats`` must be the executor's own ``execution_stats()``
    taken after ``seed_executor_from_manifest``: those counters are already
    cumulative (they include the conservative prior pre-charge), so they are
    used directly. When a caller supplies stats from an *unseeded* executor
    the manifest priors are added instead, and the field
    ``prior_usage_seeded`` documents which convention was used.

    failed_calls in the combined view includes historical failures so the
    artifact never hides them. Callers must validate the *recovery-run*
    stats (historical failures excluded) before combining.
    """
    combined = dict(recovery_stats)
    seeded = bool(recovery_stats.get("prior_usage_seeded"))

    if seeded:
        combined["successful_calls"] = int(
            recovery_stats.get("successful_calls", 0)
        )
        combined["budget_used_calls"] = int(
            recovery_stats.get(
                "budget_used_calls",
                manifest.prior_budget_used_conservative,
            )
        )
        combined["recovery_run_successful_calls"] = int(
            recovery_stats.get("recovery_run_successful_calls", 0)
        )
    else:
        combined["successful_calls"] = (
            manifest.prior_successful_calls
            + int(recovery_stats.get("successful_calls", 0))
        )
        combined["budget_used_calls"] = (
            manifest.prior_budget_used_conservative
            + int(recovery_stats.get("budget_used_calls", 0))
        )
        combined["recovery_run_successful_calls"] = int(
            recovery_stats.get("successful_calls", 0)
        )

    combined["failed_calls"] = (
        manifest.prior_failed_calls
        + int(recovery_stats.get("failed_calls", 0))
    )
    combined["historical_failed_calls"] = manifest.prior_failed_calls
    combined["historical_failed_calls_conservative"] = int(
        manifest.prior_attempt.failed_calls_upper_bound.value or 0
    )
    combined["recovery_run_failed_calls"] = int(
        recovery_stats.get("failed_calls", 0)
    )
    combined["prior_budget_used_calls"] = manifest.prior_budget_used
    combined["prior_budget_used_conservative"] = (
        manifest.prior_budget_used_conservative
    )
    combined["prior_accounting_reserve_calls"] = (
        manifest.prior_accounting_reserve
    )
    combined["budget_max_calls"] = manifest.max_budget_calls
    combined["budget_remaining"] = max(
        0,
        manifest.max_budget_calls
        - int(combined["budget_used_calls"]),
    )
    combined["budget_exhausted"] = (
        int(combined["budget_used_calls"]) >= manifest.max_budget_calls
    )
    combined["accounting_note"] = (
        "Combined view: prior AUTHORIZED_RUN_FAILED attempt plus recovery "
        "run. Budget usage includes the conservative accounting reserve, "
        "so the 669-call ceiling holds under worst-case prior accounting. "
        "Recovery-run failures were validated separately before this merge. "
        "Historical failures are never discarded. Historical latency/token "
        "aggregates are not reconstructable and are reported only for the "
        "recovery run."
    )
    return combined
