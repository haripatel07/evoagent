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
    """

    def __init__(self, max_calls: int | None = None) -> None:
        if max_calls is not None and max_calls < 1:
            raise ValueError("max_calls must be >= 1 or None")
        self.max_calls = max_calls
        self.used_calls = 0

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
        """
        if self.exhausted:
            return False
        self.used_calls += 1
        return True


class BudgetedLLMClient(LLMClient):
    """
    Wraps a client with a strict per-run call budget.

    Each attempt is charged against the budget before the wrapped client
    is invoked. A budget exhaustion is raised before any provider call and
    is therefore not recorded as a failed attempt.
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

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        if not self.budget.consume():
            raise BudgetExhaustedError(
                "Execution budget exhausted after "
                f"{self.budget.max_calls} calls."
            )

        try:
            output = self.client.complete(
                model=model,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception:
            self.failed_calls += 1
            raise

        self.successful_calls += 1

        return output