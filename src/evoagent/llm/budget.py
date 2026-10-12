import threading

from evoagent.llm.client import LLMClient, LLMError


class BudgetExhaustedError(LLMError):
    """
    Raised when the execution budget has been fully consumed.

    This is a permanent error: retrying cannot help because no provider
    call was made.
    """


class ExecutionBudget:
    """
    Tracks and enforces a maximum number of provider calls.

    A max_calls of None means the budget is unlimited. Consumption is
    monotonically increasing: once exhausted the budget never allows
    another call for the lifetime of the instance.

    Thread-safe: consume() is atomic, so a bounded ThreadPool evaluator
    can share one budget without exceeding max_calls.
    """

    def __init__(self, max_calls: int | None = None) -> None:
        if max_calls is not None and max_calls < 1:
            raise ValueError("max_calls must be >= 1 or None")
        self.max_calls = max_calls
        self.used_calls = 0
        self._lock = threading.Lock()

    @property
    def exhausted(self) -> bool:
        """True when no further provider calls are allowed."""
        return (
            self.max_calls is not None
            and self.used_calls >= self.max_calls
        )

    @property
    def remaining(self) -> int | None:
        """Calls left before exhaustion; None when unlimited."""
        if self.max_calls is None:
            return None
        return max(0, self.max_calls - self.used_calls)

    def consume(self) -> bool:
        """
        Record one provider call.

        Returns True when the call is allowed and has been counted, or
        False when the budget is exhausted and the call must not happen.
        The check-and-increment is atomic under concurrent callers.
        """
        with self._lock:
            if (
                self.max_calls is not None
                and self.used_calls >= self.max_calls
            ):
                return False
            self.used_calls += 1
            return True


class BudgetedLLMClient(LLMClient):
    """
    Wraps a client with a strict per-run call budget.

    Each attempt is charged against the budget before the wrapped client
    is invoked. A budget exhaustion is raised before any provider call and
    is therefore not recorded as a failed attempt.

    Thread-safe: budget consumption and the success/failure counters are
    guarded; the wrapped client call itself is not locked, so concurrent
    provider calls still overlap.
    """

    def __init__(
        self,
        client: LLMClient,
        budget: ExecutionBudget | None = None,
    ) -> None:
        self.client = client
        self.budget = budget or ExecutionBudget()
        self.successful_calls = 0
        self.failed_calls = 0
        self._counter_lock = threading.Lock()

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        seed: int | None = None,
    ) -> str:
        if not self.budget.consume():
            raise BudgetExhaustedError(
                "Execution budget exhausted after "
                f"{self.budget.max_calls} calls."
            )

        try:
            call_kwargs = {
                "model": model,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if seed is not None:
                call_kwargs["seed"] = seed
            output = self.client.complete(**call_kwargs)
        except Exception:
            with self._counter_lock:
                self.failed_calls += 1
            raise

        with self._counter_lock:
            self.successful_calls += 1

        return output