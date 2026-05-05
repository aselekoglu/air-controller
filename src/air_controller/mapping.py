"""Axis calibration, relative/absolute mode, invert, contrast, output dead zone."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal


Mode = Literal["absolute", "relative"]


@dataclass
class Calibration:
    neutral_x: float = 0.5
    neutral_y: float = 0.5
    saved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "Calibration":
        if not d:
            return cls()
        return cls(
            neutral_x=float(d.get("neutral_x", 0.5)),
            neutral_y=float(d.get("neutral_y", 0.5)),
            saved=bool(d.get("saved", False)),
        )


@dataclass
class MappingConfig:
    mode: Mode = "absolute"
    relative_span: float = 0.28
    invert_x: bool = True
    invert_y: bool = True
    contrast: float = 1.0
    output_dead_zone: float = 0.02

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["mode"] = self.mode
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "MappingConfig":
        if not d:
            return cls()
        mode_raw = str(d.get("mode", "absolute"))
        mode: Mode = mode_raw if mode_raw in ("absolute", "relative") else "absolute"
        return cls(
            mode=mode,
            relative_span=float(d.get("relative_span", 0.28)),
            invert_x=bool(d.get("invert_x", True)),
            invert_y=bool(d.get("invert_y", True)),
            contrast=float(d.get("contrast", 1.0)),
            output_dead_zone=float(d.get("output_dead_zone", 0.02)),
        )


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, float(v)))


def _output_dead_zone(v: float, dz: float) -> float:
    c = v - 0.5
    if abs(c) < dz:
        return 0.5
    return v


def _map_unit(v: float, *, invert: bool, contrast: float, odz: float) -> float:
    v = _clamp01(v)
    if invert:
        v = 1.0 - v
    v = 0.5 + (v - 0.5) * contrast
    v = _clamp01(v)
    v = _output_dead_zone(v, odz)
    return v


class AxisMapper:
    """Gesture-space (0..1 smoothed wrist) → MIDI-ish 0..1 before int scaling."""

    def __init__(self, cfg: MappingConfig, calib: Calibration) -> None:
        self.cfg = cfg
        self.calib = calib

    def map_xy(self, axis_x: float, axis_y: float) -> tuple[float, float]:
        ax, ay = float(axis_x), float(axis_y)
        if self.cfg.mode == "relative" and self.calib.saved:
            span = max(1e-6, self.cfg.relative_span)
            ux = (ax - self.calib.neutral_x) / span + 0.5
            uy = (ay - self.calib.neutral_y) / span + 0.5
        else:
            ux, uy = ax, ay
        ux = _clamp01(ux)
        uy = _clamp01(uy)
        ux = _map_unit(
            ux,
            invert=self.cfg.invert_x,
            contrast=self.cfg.contrast,
            odz=self.cfg.output_dead_zone,
        )
        uy = _map_unit(
            uy,
            invert=self.cfg.invert_y,
            contrast=self.cfg.contrast,
            odz=self.cfg.output_dead_zone,
        )
        return ux, uy


def unit_to_midi7(v: float) -> int:
    v = _clamp01(v)
    return int(round(v * 127.0))
