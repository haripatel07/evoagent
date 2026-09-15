import hashlib
import json
from pathlib import Path

from evoagent.llm.client import LLMClient


def cache_key(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
) -> str:
    """
    Build a deterministic cache key for a completion call.

    The key covers every input that influences the provider response, so
    identical calls always share a key and different calls never collide.
    """
    payload = json.dumps(
        {
            "model": model,
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        sort_keys=True,
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class LLMCache:
    """
    In-memory completion cache with optional JSON write-through persistence.

    Only successful outputs are stored; failures are never cached. When a
    storage path is provided the cache is loaded lazily on first access and
    each new entry is written through to disk immediately.
    """

    def __init__(
        self,
        storage_path: str | Path | None = None,
    ) -> None:
        self._entries: dict[str, str] = {}
        self._loaded = False
        self.storage_path = (
            Path(storage_path) if storage_path else None
        )

    def get(self, key: str) -> str | None:
        """Return the cached output for a key, or None on a miss."""
        if not self._loaded:
            self._load()
        return self._entries.get(key)

    def put(self, key: str, value: str) -> None:
        """Store an output and write it through to disk when configured."""
        if not self._loaded:
            self._load()
        self._entries[key] = value
        self._save()

    def _load(self) -> None:
        self._loaded = True
        if self.storage_path is None or not self.storage_path.exists():
            return
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        if isinstance(raw, dict):
            for key, value in raw.items():
                if isinstance(key, str) and isinstance(value, str):
                    self._entries[key] = value

    def _save(self) -> None:
        if self.storage_path is None:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_path.write_text(
            json.dumps(self._entries, sort_keys=True, indent=2),
            encoding="utf-8",
        )


class CachingLLMClient(LLMClient):
    """
    Wraps a client and serves repeated identical calls from cache.

    Tracks the number of cache hits and misses so call accounting stays
    observable. Only the wrapped client's successful outputs are cached.
    """

    def __init__(
        self,
        client: LLMClient,
        cache: LLMCache | None = None,
    ) -> None:
        self.client = client
        self.cache = cache or LLMCache()
        self.cache_hits = 0
        self.cache_misses = 0

    def complete(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        key = cache_key(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        cached = self.cache.get(key)
        if cached is not None:
            self.cache_hits += 1
            return cached

        self.cache_misses += 1

        output = self.client.complete(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        self.cache.put(key, output)

        return output