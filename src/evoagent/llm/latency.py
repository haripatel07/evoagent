"""
Per-call latency instrumentation at the provider-call boundary (A8).

Records latency_ms for each provider call using time.perf_counter.
Cache hits are not provider latency and are not recorded here.
Timeout attempts still produce a latency sample (time until exception).
"""

import statistics
import threading
import time
from typing import Callable


class LatencyRecorder:
    """
    Collects provider-call latency samples (milliseconds).

    Thread-safe: record() and aggregate() are guarded so a bounded
    ThreadPool evaluator can share one recorder. aggregate() snapshots
    the samples under the lock so concurrent record() calls cannot
    mutate the list mid-aggregation.
    """

    def __init__(self) -> None:
        self.samples_ms: list[float] = []
        self._lock = threading.Lock()

    def record(self, latency_ms: float) -> None:
        if latency_ms >= 0:
            with self._lock:
                self.samples_ms.append(latency_ms)

    def aggregate(self) -> dict:
        with self._lock:
            samples = list(self.samples_ms)
        if not samples:
            return {
                "count": 0,
                "mean_ms": None,
                "median_ms": None,
                "p95_ms": None,
                "max_ms": None,
                "total_ms": 0.0,
            }

        sorted_samples = sorted(samples)
        p95_index = min(
            len(sorted_samples) - 1,
            int(round(0.95 * (len(sorted_samples) - 1))),
        )

        return {
            "count": len(samples),
            "mean_ms": round(statistics.mean(samples), 3),
            "median_ms": round(statistics.median(samples), 3),
            "p95_ms": round(sorted_samples[p95_index], 3),
            "max_ms": round(max(samples), 3),
            "total_ms": round(sum(samples), 3),
        }

    def timed(self, fn: Callable, *args, **kwargs):
        """
        Execute fn, record elapsed time in ms, return fn's result.
        On exception, still record the elapsed sample, then re-raise.
        """
        start = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
        except Exception:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            self.record(elapsed_ms)
            raise
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        self.record(elapsed_ms)
        return result
