import time
from typing import TYPE_CHECKING, Callable
from urllib import error as url_error

from evoagent.llm.client import LLMClient, LLMError

if TYPE_CHECKING:
    from evoagent.llm.failures import FailureRecorder


def is_retryable(error: Exception) -> bool:
    """
    Return True when an error is transient and a retry may succeed.

    LLMError instances carry an explicit retryable flag set by the client.
    Raw connection errors are also treated as retryable for callers whose
    clients do not wrap urllib errors. A bare TimeoutError (urlopen read
    timeout; socket.timeout is an alias since 3.10) is retryable for the
    same reason.
    """
    if isinstance(error, LLMError):
        return error.retryable
    if isinstance(error, url_error.URLError):
        return True
    if isinstance(error, TimeoutError):
        return True
    return False


class RetryingLLMClient(LLMClient):
    """
    Retries transient LLM failures on behalf of a wrapped client.

    max_retries is the number of retry attempts after the initial call.
    Permanent errors are re-raised immediately, never retried. The delay
    between attempts is configurable and injectable for tests.

    When a FailureRecorder is provided, each retry decision is recorded
    as a RETRY_EVENT / RETRYABLE_ATTEMPT failure event (A6).
    """

    def __init__(
        self,
        client: LLMClient,
        max_retries: int = 0,
        retry_delay_seconds: float = 0.0,
        sleep_fn: Callable[[float], None] = time.sleep,
        failure_recorder: "FailureRecorder | None" = None,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds must be >= 0")
        self.client = client
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds
        self.sleep_fn = sleep_fn
        self.failure_recorder = failure_recorder
        self.retries = 0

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
        attempts = 0

        while True:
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
                return self.client.complete(**call_kwargs)
            except Exception as exc:
                if not is_retryable(exc) or attempts >= self.max_retries:
                    raise

                self.retries += 1
                attempts += 1

                if self.failure_recorder is not None:
                    from evoagent.llm.failures import (
                        FailureCategory,
                        FailureLayer,
                    )

                    self.failure_recorder.record(
                        layer=FailureLayer.RETRY_EVENT,
                        category=FailureCategory.RETRYABLE_ATTEMPT,
                        error_class=type(exc).__name__,
                        message=str(exc),
                        retryable=True,
                        attempt=attempts,
                    )

                if self.retry_delay_seconds > 0:
                    self.sleep_fn(self.retry_delay_seconds)