from evoagent.llm.cache import (
    CachingLLMClient,
    LLMCache,
    cache_key,
)
from evoagent.llm.client import LLMClient, LLMError


class StubLLMClient(LLMClient):
    def __init__(
        self,
        output: str = "14",
        error: Exception | None = None,
    ) -> None:
        self.output = output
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

        return self.output


def test_cache_key_is_deterministic():
    args = dict(
        model="gpt-test",
        system_prompt="system",
        user_prompt="user",
        temperature=0.3,
        max_tokens=128,
    )

    assert cache_key(**args) == cache_key(**args)


def test_cache_key_changes_with_each_input():
    base = dict(
        model="gpt-test",
        system_prompt="system",
        user_prompt="user",
        temperature=0.3,
        max_tokens=128,
    )

    for key, value in [
        ("model", "other-model"),
        ("system_prompt", "other system"),
        ("user_prompt", "other user"),
        ("temperature", 0.9),
        ("max_tokens", 256),
    ]:
        changed = dict(base, **{key: value})
        assert cache_key(**base) != cache_key(**changed)


def test_caching_client_serves_identical_calls_from_cache():
    stub = StubLLMClient(output="42")
    client = CachingLLMClient(stub)

    first = client.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )
    second = client.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )

    assert first == second == "42"
    assert stub.calls == 1
    assert client.cache_hits == 1
    assert client.cache_misses == 1


def test_caching_client_misses_for_different_calls():
    stub = StubLLMClient(output="42")
    client = CachingLLMClient(stub)

    client.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )
    client.complete(
        model="m",
        system_prompt="s",
        user_prompt="u2",
        temperature=0.5,
        max_tokens=10,
    )

    assert stub.calls == 2
    assert client.cache_hits == 0
    assert client.cache_misses == 2


def test_caching_client_does_not_cache_failures():
    stub = StubLLMClient(
        error=LLMError("provider down", retryable=True)
    )
    client = CachingLLMClient(stub)

    for _ in range(2):
        try:
            client.complete(
                model="m",
                system_prompt="s",
                user_prompt="u",
                temperature=0.5,
                max_tokens=10,
            )
        except LLMError:
            pass

    assert stub.calls == 2


def test_cache_persists_across_instances(tmp_path):
    path = tmp_path / "cache.json"
    stub = StubLLMClient(output="persisted")

    first = CachingLLMClient(
        stub,
        LLMCache(storage_path=path),
    )
    first.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )

    fresh_stub = StubLLMClient(output="persisted")
    second = CachingLLMClient(
        fresh_stub,
        LLMCache(storage_path=path),
    )

    output = second.complete(
        model="m",
        system_prompt="s",
        user_prompt="u",
        temperature=0.5,
        max_tokens=10,
    )

    assert output == "persisted"
    assert fresh_stub.calls == 0
    assert second.cache_hits == 1
    assert second.cache_misses == 0