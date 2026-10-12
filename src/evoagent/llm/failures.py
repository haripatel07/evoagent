"""
Structured failure taxonomy and event recording (A6).

Separates infrastructure failures (provider, retry, execution, run) from
task-level incorrect answers (correct=false from deterministic evaluation),
which are NOT infrastructure failures.
"""

from datetime import datetime, timezone
from enum import Enum
import threading

from pydantic import BaseModel, Field


class FailureLayer(str, Enum):
    PROVIDER_CALL = "provider_call"
    RETRY_EVENT = "retry_event"
    EXECUTION = "execution"
    TASK = "task"
    RUN = "run"
    EVALUATION_FAILURE = "evaluation_failure"


class FailureCategory(str, Enum):
    # provider_call
    TIMEOUT = "timeout"
    HTTP_ERROR = "http_error"
    CONNECTION_FAILED = "connection_failed"
    INVALID_RESPONSE = "invalid_response"
    BUDGET_EXHAUSTED = "budget_exhausted"
    NON_RETRYABLE = "non_retryable"
    # retry_event
    RETRYABLE_ATTEMPT = "retryable_attempt"
    # execution
    EXECUTOR_FAILURE = "executor_failure"
    # task
    TASK_INCORRECT = "task_incorrect"
    # run
    PROBE_FAILURE = "probe_failure"
    POST_RUN_VALIDATION_FAILURE = "post_run_validation_failure"
    # evaluation_failure (documented as not applicable; scoring is deterministic)
    NOT_APPLICABLE = "not_applicable"


class FailureEvent(BaseModel):
    """
    One structured failure event.

    Bound to a maximum of 200 events per executor lifetime.
    """

    event_id: str = Field(min_length=1)
    layer: FailureLayer
    category: FailureCategory
    agent_id: str | None = None
    task_id: str | None = None
    error_class: str = Field(min_length=1)
    message: str = Field(default="")
    retryable: bool = False
    attempt: int = Field(default=1, ge=1)
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


MAX_FAILURE_EVENTS = 200


class FailureRecorder:
    """
    Collects FailureEvents up to MAX_FAILURE_EVENTS, then drops silently
    (keeps the first 200). Also maintains failure_counts by
    (layer, category).

    Thread-safe: record() and stats() are guarded so a bounded ThreadPool
    evaluator can share one recorder.
    """

    def __init__(self) -> None:
        self.events: list[FailureEvent] = []
        self.failure_counts: dict[str, int] = {}
        self._next_id = 1
        self._lock = threading.Lock()

    def record(
        self,
        *,
        layer: FailureLayer,
        category: FailureCategory,
        error_class: str,
        message: str = "",
        retryable: bool = False,
        attempt: int = 1,
        agent_id: str | None = None,
        task_id: str | None = None,
    ) -> FailureEvent | None:
        with self._lock:
            if len(self.events) >= MAX_FAILURE_EVENTS:
                return None

            event = FailureEvent(
                event_id=f"fail_{self._next_id:04d}",
                layer=layer,
                category=category,
                agent_id=agent_id,
                task_id=task_id,
                error_class=error_class,
                message=message,
                retryable=retryable,
                attempt=attempt,
            )
            self._next_id += 1
            self.events.append(event)

            key = f"{layer.value}:{category.value}"
            self.failure_counts[key] = (
                self.failure_counts.get(key, 0) + 1
            )

            return event

    def stats(self) -> dict:
        with self._lock:
            return {
                "failure_events": [e.model_dump() for e in self.events],
                "failure_counts": dict(self.failure_counts),
            }
