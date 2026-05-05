"""Map MediaPipe landmarks to axes and open / closed with hysteresis."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from air_controller.tracking import HandResult


@dataclass
class GestureOutput:
    axis_x: float  # 0..1 normalized wrist X (after dead zone centering optional)
    axis_y: float  # 0..1 normalized wrist Y (image top=0)
    open_score: float  # 0..1 raw
    is_open: bool  # hysteresis output
    open_cc: int  # 0..127 for MIDI (from open_score, smoothed)


class GestureEngine:
    _PRESET_ALPHA = {
        "responsive": 0.52,
        "steady": 0.18,
    }

    def __init__(
        self,
        open_high: float,
        open_low: float,
        smoothing_alpha: float,
        axis_dead_zone: float,
        smoothing_preset: str = "custom",
    ) -> None:
        preset = str(smoothing_preset).lower().strip()
        if preset in self._PRESET_ALPHA:
            smoothing_alpha = float(self._PRESET_ALPHA[preset])
        else:
            preset = "custom"
        self.open_high = open_high
        self.open_low = open_low
        self.smoothing_alpha = smoothing_alpha
        self.axis_dead_zone = axis_dead_zone
        self.smoothing_preset_name = preset
        self._is_open = True
        self._ema_x: float | None = None
        self._ema_y: float | None = None
        self._ema_open: float | None = None

    def reset(self) -> None:
        """Clear smoothing state when the hand leaves the frame."""
        self._ema_x = None
        self._ema_y = None
        self._ema_open = None

    @staticmethod
    def _wrist_xy(lm) -> tuple[float, float]:
        w = lm.landmark[0]
        return float(w.x), float(w.y)

    @staticmethod
    def _openness_score(lm) -> float:
        wrist = np.array([lm.landmark[0].x, lm.landmark[0].y], dtype=np.float64)
        tips = (4, 8, 12, 16, 20)
        dists = []
        for t in tips:
            p = np.array([lm.landmark[t].x, lm.landmark[t].y], dtype=np.float64)
            dists.append(float(np.linalg.norm(p - wrist)))
        m = float(np.mean(dists))
        # Heuristic scale for normalized image coords (tune via config if needed)
        scaled = (m - 0.12) / 0.38
        return float(min(max(scaled, 0.0), 1.0))

    def _apply_dead_zone(self, v: float) -> float:
        c = v - 0.5
        if abs(c) < self.axis_dead_zone:
            return 0.5
        return v

    def _ema(self, prev: float | None, sample: float) -> float:
        a = self.smoothing_alpha
        if prev is None:
            return sample
        return (1.0 - a) * prev + a * sample

    def update(self, hand: HandResult) -> GestureOutput:
        lm = hand.landmarks
        x, y = self._wrist_xy(lm)
        x = self._apply_dead_zone(x)
        y = self._apply_dead_zone(y)
        raw_open = self._openness_score(lm)

        if raw_open >= self.open_high:
            self._is_open = True
        elif raw_open <= self.open_low:
            self._is_open = False

        self._ema_x = self._ema(self._ema_x, x)
        self._ema_y = self._ema(self._ema_y, y)
        self._ema_open = self._ema(self._ema_open, raw_open)

        assert self._ema_x is not None
        assert self._ema_y is not None
        assert self._ema_open is not None

        open_cc = int(round(self._ema_open * 127.0))
        open_cc = max(0, min(127, open_cc))

        return GestureOutput(
            axis_x=self._ema_x,
            axis_y=self._ema_y,
            open_score=raw_open,
            is_open=self._is_open,
            open_cc=open_cc,
        )
