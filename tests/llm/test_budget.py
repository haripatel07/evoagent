import pytest

from evoagent.llm.budget import (
    BudgetExhaustedError,
    BudgetedLLMClient,
    ExecutionBudget,
)
from evoagent.llm.client import LLMClient, LLMError


class StubLLMClient(LLMClient):
    def __init__(
        self,
        output: str = "14",
        error: Exception | None = None,
        failures: int = 0,
    ) -> None:
        self.output = output
        self.error = error
        self.failures = failures
        self.calls = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        self.calls += 1

        if self.failures > 0:
            self.failures -= 1
            raise self.error or LLMError("boom", retryable=True)

        return self.output


def call(client, user_prompt: str = "u") -> str:
    return client.complete(
        model="m",
        system_prompt="s",
        user_prompt=user_prompt,
        temperature=0.5,
        max_tokens=10,
    )


def test_execution_budget_is_unlimited_by_default():
    budget = ExecutionBudget()

    assert budget.max_calls is None
    assert budget.remaining is None
    assert budget.exhausted is False

    for _ in range(1000):
        assert budget.consume() is True

    assert budget.exhausted is False


def test_execution_budget_rejects_invalid_max():
    with pytest.raises(ValueError):
        ExecutionBudget(max_calls=0)

    with pytest.raises(ValueError):
        ExecutionBudget(max_calls=-1)


def test_execution_budget_exhausts_at_limit():
    budget = ExecutionBudget(max_calls=2)

    assert budget.remaining == 2
    assert budget.consume() is True
    assert budget.consume() is True
    assert budget.remaining == 0
    assert budget.exhausted is True
    assert budget.consume() is False


def test_budgeted_client_counts_success_and_failure():
    stub = StubLLMClient(
        error=LLMError("boom", retryable=True),
        failures=1,
    )
    client = BudgetedLLMClient(stub, ExecutionBudget(max_calls=5))

    with pytest.raises(LLMError):
        call(client)

    assert call(client) == "14"

    assert stub.calls == 2
    assert client.successful_calls == 1
    assert client.failed_calls == 1


def test_budgeted_client_raises_exhaustion_without_calling_inner():
    stub = StubLLMClient()
    client = BudgetedLLMClient(stub, ExecutionBudget(max_calls=1))

    assert call(client) == "14"

    with pytest.raises(BudgetExhaustedError):
        call(client)

    assert stub.calls == 1
    assert client.successful_calls == 1
    assert client.failed_calls == 0


def test_budget_exhaustion_is_a_non_retryable_llm_error():
    client = BudgetedLLMClient(
        StubLLMClient(),
        ExecutionBudget(max_calls=1),
    )

    call(client)

    with pytest.raises(BudgetExhaustedError) as exc_info:
        call(client)

    assert exc_info.value.retryable is False