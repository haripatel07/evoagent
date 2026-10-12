import hashlib
import json
import threading
from pathlib import Path

from evoagent.llm.client import LLMClient


def cache_key(
    *,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    seed: int | None = None,
) -> str:
    """
    Build a deterministic cache key for a completion call.

    The key covers every input that influences the provider response, so
    identical calls always share a key and different calls never collide.

    ``seed`` participates in the key ONLY when it is not None: historical
    caches (all pre-seed runs, including the frozen E16 artifacts) were
    keyed on the original five fields alone, and their entries must keep
    resolving. Two seeded calls that differ only in seed sample
    differently and therefore never share a cached output.
    """
    payload_dict: dict = {
        "model": model,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if seed is not None:
        payload_dict["seed"] = seed
    payload = json.dumps(
        payload_dict,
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

    Thread-safe: get/put are guarded by an RLock so a bounded ThreadPool
    evaluator can share one cache. The lock is never held across a
    provider call (only get/put do I/O).
    """

    def __init__(
        self,
        storage_path: str | Path | None = None,
    ) -> None:
        self._entries: dict[str, str] = {}
        self._loaded = False
        self._lock = threading.RLock()
        self.storage_path = (
            Path(storage_path) if storage_path else None
        )

    def get(self, key: str) -> str | None:
        """Return the cached output for a key, or None on a miss."""
        with self._lock:
            if not self._loaded:
                self._load()
            return self._entries.get(key)

    def put(self, key: str, value: str) -> None:
        """Store an output and write it through to disk when configured."""
        with self._lock:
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
        key = cache_key(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            seed=seed,
        )

        cached = self.cache.get(key)
        if cached is not None:
            with self._counter_lock:
                self.cache_hits += 1
            return cached

        with self._counter_lock:
            self.cache_misses += 1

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

        self.cache.put(key, output)

        return output