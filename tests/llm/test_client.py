import json
from urllib import error as url_error

import pytest

from evoagent.llm.client import (
    LLMError,
    OpenAICompatibleClient,
)
from evoagent.llm.config import LLMSettings


class FakeResponse:
    def __init__(self, payload) -> None:
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None


def make_response_payload(content: str) -> dict:
    return {
        "choices": [
            {"message": {"role": "assistant", "content": content}}
        ]
    }


def test_client_sends_openai_compatible_payload(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse(
            make_response_payload("hello")
        )

    monkeypatch.setattr(
        "evoagent.llm.client.url_request.urlopen",
        fake_urlopen,
    )

    client = OpenAICompatibleClient(
        settings=LLMSettings(
            base_url="http://test.local/v1",
            api_key="secret-key",
            timeout_seconds=15.0,
        )
    )

    output = client.complete(
        model="gpt-test",
        system_prompt="system text",
        user_prompt="user text",
        temperature=0.3,
        max_tokens=128,
    )

    assert output == "hello"

    assert (
        captured["request"].full_url
        == "http://test.local/v1/chat/completions"
    )

    body = json.loads(captured["request"].data)
    assert body["model"] == "gpt-test"
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][0]["content"] == "system text"
    assert body["messages"][1]["role"] == "user"
    assert body["messages"][1]["content"] == "user text"
    assert body["temperature"] == 0.3
    assert body["max_tokens"] == 128

    assert (
        captured["request"].get_header("Authorization")
        == "Bearer secret-key"
    )


def test_client_omits_auth_without_key(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["request"] = request
        return FakeResponse(make_response_payload("ok"))

    monkeypatch.setattr(
        "evoagent.llm.client.url_request.urlopen",
        fake_urlopen,
    )

    client = OpenAICompatibleClient(
        settings=LLMSettings(base_url="http://test.local/v1")
    )

    client.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )

    assert captured["request"].get_header("Authorization") is None


def test_client_raises_on_http_error(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise url_error.HTTPError(
            "http://test.local/v1/chat/completions",
            500,
            "Internal Server Error",
            None,
            None,
        )

    monkeypatch.setattr(
        "evoagent.llm.client.url_request.urlopen",
        fake_urlopen,
    )

    client = OpenAICompatibleClient(
        settings=LLMSettings(base_url="http://test.local/v1")
    )

    with pytest.raises(LLMError):
        client.complete(
            model="m",
            system_prompt="s",
            user_prompt="u",
            temperature=0.5,
            max_tokens=10,
        )


def test_client_raises_on_connection_error(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise url_error.URLError("connection refused")

    monkeypatch.setattr(
        "evoagent.llm.client.url_request.urlopen",
        fake_urlopen,
    )

    client = OpenAICompatibleClient(
        settings=LLMSettings(base_url="http://test.local/v1")
    )

    with pytest.raises(LLMError):
        client.complete(
            model="m",
            system_prompt="s",
            user_prompt="u",
            temperature=0.5,
            max_tokens=10,
        )


def test_client_raises_on_invalid_response(monkeypatch):
    def fake_urlopen(request, timeout=None):
        return FakeResponse({"unexpected": "payload"})

    monkeypatch.setattr(
        "evoagent.llm.client.url_request.urlopen",
        fake_urlopen,
    )

    client = OpenAICompatibleClient(
        settings=LLMSettings(base_url="http://test.local/v1")
    )

    with pytest.raises(LLMError):
        client.complete(
            model="m",
            system_prompt="s",
            user_prompt="u",
            temperature=0.5,
            max_tokens=10,
        )


def test_client_raises_on_invalid_json(monkeypatch):
    def fake_urlopen(request, timeout=None):
        class BadResponse(FakeResponse):
            def read(self) -> bytes:
                return b"not-json"

        return BadResponse({"choices": []})

    monkeypatch.setattr(
        "evoagent.llm.client.url_request.urlopen",
        fake_urlopen,
    )

    client = OpenAICompatibleClient(
        settings=LLMSettings(base_url="http://test.local/v1")
    )

    with pytest.raises(LLMError):
        client.complete(
            model="m",
            system_prompt="s",
            user_prompt="u",
            temperature=0.5,
            max_tokens=10,
        )
