import json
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
    ) -> str:
        """
        Generate a completion from the provider.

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
        self.last_response_data: dict | None = None

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        text, data = self.complete_with_metadata(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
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

        headers = {"Content-Type": "application/json"}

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
