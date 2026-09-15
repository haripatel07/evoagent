from urllib import error as url_error

import pytest

from evoagent.llm.client import LLMClient, LLMError
from evoagent.llm.retry import (
    RetryingLLMClient,
    is_retryable,
)


class StubLLMClient(LLMClient):
    def __init__(
        self,
        failures: int = 0,
        error: LLMError | None = None,
    ) -> None:
        self.failures = failures
        self.error = error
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

        if self.error is not None:
            raise self.error

        if self.calls <= self.failures:
            raise LLMError("transient", retryable=True)

        return "14"


def call(client) -> str:
    return client.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )


def test_is_retryable_classifies_errors():
    assert is_retryable(LLMError("transient", retryable=True))
    assert not is_retryable(LLMError("permanent"))
    assert is_retryable(url_error.URLError("boom"))
    assert not is_retryable(RuntimeError("boom"))


def test_retrying_client_retries_then_succeeds():
    stub = StubLLMClient(failures=2)

    client = RetryingLLMClient(
        stub,
        max_retries=3,
        retry_delay_seconds=0.0,
    )

    assert call(client) == "14"
    assert stub.calls == 3
    assert client.retries == 2


def test_retrying_client_gives_up_after_retry_limit():
    stub = StubLLMClient(failures=100)

    client = RetryingLLMClient(
        stub,
        max_retries=2,
        retry_delay_seconds=0.0,
    )

    with pytest.raises(LLMError):
        call(client)

    assert stub.calls == 3
    assert client.retries == 2


def test_retrying_client_does_not_retry_permanent_error():
    stub = StubLLMClient(
        error=LLMError("bad request", retryable=False)
    )

    client = RetryingLLMClient(
        stub,
        max_retries=5,
        retry_delay_seconds=0.0,
    )

    with pytest.raises(LLMError) as exc_info:
        call(client)

    assert exc_info.value.retryable is False
    assert stub.calls == 1
    assert client.retries == 0


def test_retrying_client_default_raises_immediately():
    stub = StubLLMClient(failures=1)

    client = RetryingLLMClient(stub)

    with pytest.raises(LLMError):
        call(client)

    assert stub.calls == 1


def test_retrying_client_sleeps_between_attempts():
    stub = StubLLMClient(failures=2)
    sleeps: list[float] = []

    client = RetryingLLMClient(
        stub,
        max_retries=2,
        retry_delay_seconds=0.5,
        sleep_fn=sleeps.append,
    )

    assert call(client) == "14"
    assert sleeps == [0.5, 0.5]