"""Monotonic timing helpers and rolling latency statistics (p50 / p95)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from time import monotonic_ns


def now_ns() -> int:
    return monotonic_ns()


@dataclass
class LatencyStats:
    """Rolling window of durations in milliseconds."""

    window: int = 120
    cap_to_infer_ms: deque[float] | None = None
    infer_to_midi_ms: deque[float] | None = None
    cap_to_midi_ms: deque[float] | None = None

    def __post_init__(self) -> None:
        w = self.window
        self.cap_to_infer_ms = deque(maxlen=w)
        self.infer_to_midi_ms = deque(maxlen=w)
        self.cap_to_midi_ms = deque(maxlen=w)

    def record_stages(self, t_cap_ns: int, t_infer_ns: int, t_midi_ns: int) -> None:
        self.cap_to_infer_ms.append((t_infer_ns - t_cap_ns) / 1e6)
        self.infer_to_midi_ms.append((t_midi_ns - t_infer_ns) / 1e6)
        self.cap_to_midi_ms.append((t_midi_ns - t_cap_ns) / 1e6)

    @staticmethod
    def _p50_p95(samples: deque[float]) -> tuple[float, float]:
        if not samples:
            return 0.0, 0.0
        s = sorted(samples)
        n = len(s)

        def percentile(p: float) -> float:
            if n == 1:
                return float(s[0])
            k = (n - 1) * (p / 100.0)
            f = int(k)
            c = min(f + 1, n - 1)
            return float(s[f] + (s[c] - s[f]) * (k - f))

        return percentile(50.0), percentile(95.0)

    def snapshot(self) -> dict[str, tuple[float, float]]:
        assert self.cap_to_infer_ms is not None
        assert self.infer_to_midi_ms is not None
        assert self.cap_to_midi_ms is not None
        return {
            "cap_to_infer": self._p50_p95(self.cap_to_infer_ms),
            "infer_to_midi": self._p50_p95(self.infer_to_midi_ms),
            "cap_to_midi": self._p50_p95(self.cap_to_midi_ms),
        }


def frame_age_ms(frame_monotonic_ns: int | None) -> float | None:
    """Wall age of frame if capture time was recorded; else None."""
    if frame_monotonic_ns is None:
        return None
    return (now_ns() - frame_monotonic_ns) / 1e6
