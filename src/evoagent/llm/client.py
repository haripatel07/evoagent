import json
import threading
from abc import ABC, abstractmethod
from typing import Any
from urllib import error as url_error
from urllib import request as url_request

from evoagent.llm.config import LLMSettings


class LLMError(Exception):
    """
    Raised when an LLM provider request or response is invalid.

    Attributes:
        retryable: True for transient failures (timeouts, rate limits,
            server errors, connection failures) where a retry may succeed;
            False for permanent errors where retrying cannot help.
    """

    def __init__(
        self,
        message: str,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMClient(ABC):
    """
    Provider abstraction for real LLM completion calls.
    """

    @abstractmethod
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
        """
        Generate a completion from the provider.

        ``seed``, when provided, is forwarded to the provider so sampling
        is reproducible, and participates in the response cache key.

        Returns:
            The raw text response from the model.

        Raises:
            LLMError: If the provider request fails or the response is invalid.
        """
        raise NotImplementedError


class OpenAICompatibleClient(LLMClient):
    """
    Client for any OpenAI-compatible chat completions endpoint.

    Uses the Python standard library, so no extra dependency is required.
    Works with local free providers (for example Ollama's OpenAI-compatible
    endpoint) as well as remote OpenAI-compatible services.
    """

    def __init__(
        self,
        settings: LLMSettings | None = None,
    ) -> None:
        self.settings = settings or LLMSettings()
        # Thread-local so concurrent pool evaluations never read another
        # thread's response metadata (usage extraction).
        self._local = threading.local()

    @property
    def last_response_data(self) -> dict | None:
        return getattr(self._local, "response_data", None)

    @last_response_data.setter
    def last_response_data(self, value: dict | None) -> None:
        self._local.response_data = value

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
        text, data = self.complete_with_metadata(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            seed=seed,
        )
        return text

    def complete_with_metadata(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        seed: int | None = None,
    ) -> tuple[str, dict | None]:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if seed is not None:
            payload["seed"] = seed

        data = self._post(payload)
        self.last_response_data = data

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(
                "LLM provider returned an invalid response."
            ) from exc

        if not isinstance(content, str):
            raise LLMError(
                "LLM provider returned a non-text response."
            )

        return content, data

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        url = self.settings.base_url.rstrip("/") + "/chat/completions"

        headers = {
            "Content-Type": "application/json",
            # Some remote OpenAI-compatible endpoints (e.g. Groq behind
            # Cloudflare) reject the default urllib User-Agent with HTTP 403.
            "User-Agent": "evoagent/1.0",
        }

        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"

        request = url_request.Request(
            url,
            data=body,
            headers=headers,
            method="POST",
        )

        try:
            with url_request.urlopen(
                request,
                timeout=self.settings.timeout_seconds,
            ) as response:
                raw = response.read()
        except url_error.HTTPError as exc:
            raise LLMError(
                f"LLM provider returned HTTP {exc.code}.",
                retryable=(
                    exc.code == 408
                    or exc.code == 429
                    or exc.code >= 500
                ),
            ) from exc
        except TimeoutError as exc:
            # urlopen raises a bare TimeoutError (socket.timeout is an
            # alias since 3.10) on read timeouts; without this handler the
            # error escaped the LLMError retry path as a non-retryable
            # failure (the defect that killed E16's llama arm).
            raise LLMError(
                "LLM provider request timed out "
                f"after {self.settings.timeout_seconds}s.",
                retryable=True,
            ) from exc
        except url_error.URLError as exc:
            raise LLMError(
                f"LLM provider connection failed: {exc.reason}",
                retryable=True,
            ) from exc

        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LLMError(
                "LLM provider returned invalid JSON."
            ) from exc
