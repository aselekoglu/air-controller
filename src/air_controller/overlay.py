"""OpenCV debug overlay: bbox, labels, latency readout."""

from __future__ import annotations

import cv2
import numpy as np

from air_controller.gestures import GestureOutput
from air_controller.latency import LatencyStats, frame_age_ms
from air_controller.tracking import HandResult

# BGR — distinct colors per CC so movement ↔ knob is obvious on the overlay.
_COLOR_CC_X = (50, 180, 255)
_COLOR_CC_Y = (80, 230, 100)
_COLOR_CC_OPEN = (220, 90, 255)
# Reserve enough bottom rows for three CC bars + footer (scaled for small previews).
_LEGEND_PANEL_RESERVED = 118


def _landmark_bbox_pixels(
    lm, frame_w: int, frame_h: int, pad: int = 12
) -> tuple[int, int, int, int]:
    xs: list[float] = []
    ys: list[float] = []
    for p in lm.landmark:
        xs.append(p.x * frame_w)
        ys.append(p.y * frame_h)
    x0 = int(max(0, min(xs) - pad))
    y0 = int(max(0, min(ys) - pad))
    x1 = int(min(frame_w - 1, max(xs) + pad))
    y1 = int(min(frame_h - 1, max(ys) + pad))
    return x0, y0, x1, y1


def _darken_bottom_strip(bgr: np.ndarray, panel_top_y: int, alpha: float = 0.52) -> None:
    """Dim the bottom rows so colored CC legend text stays readable."""
    roi = bgr[panel_top_y :, :]
    dim = np.full_like(roi, (32, 32, 40))
    cv2.addWeighted(dim, alpha, roi, 1.0 - alpha, 0, roi)


def _draw_cc_row(
    bgr: np.ndarray,
    *,
    y_text: int,
    bar_x: int,
    bar_y: int,
    bar_w: int,
    bar_h: int,
    label: str,
    val: int,
    bar_color: tuple[int, int, int],
) -> None:
    cv2.putText(
        bgr,
        label,
        (8, y_text),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        bar_color,
        1,
        cv2.LINE_AA,
    )
    v = max(0, min(127, int(val)))
    cv2.rectangle(bgr, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (48, 48, 56), -1)
    fill_w = max(0, int(round(bar_w * v / 127.0)))
    if fill_w > 0:
        cv2.rectangle(bgr, (bar_x, bar_y), (bar_x + fill_w, bar_y + bar_h), bar_color, -1)
    cv2.rectangle(bgr, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h), (170, 170, 180), 1)
    cv2.putText(
        bgr,
        f"{v}",
        (bar_x + bar_w + 6, y_text),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.42,
        (230, 230, 235),
        1,
        cv2.LINE_AA,
    )


def draw_overlay(
    bgr: np.ndarray,
    hand: HandResult | None,
    gesture: GestureOutput | None,
    fps: float,
    latency: LatencyStats,
    frame_monotonic_ns: int | None,
    cc_x: int,
    cc_y: int,
    cc_open: int,
    midi_x: int,
    midi_y: int,
    midi_open: int,
    camera_index: int,
    midi_channel: int,
    *,
    mapping_mode: str = "absolute",
    calibration_saved: bool = False,
    relative_span: float = 0.28,
    smoothing_preset: str = "custom",
    smoothing_alpha: float = 0.35,
    filter_lag_hint_ms: float = 0.0,
) -> None:
    h, w = bgr.shape[:2]
    snap = latency.snapshot()
    (c2i_p50, c2i_p95) = snap["cap_to_infer"]
    (i2m_p50, i2m_p95) = snap["infer_to_midi"]
    (c2m_p50, c2m_p95) = snap["cap_to_midi"]
    age = frame_age_ms(frame_monotonic_ns)

    cal_txt = "neutral captured" if calibration_saved else "n = save wrist neutral"
    lines = [
        f"camera idx {camera_index}   [/] cycle cfg   0-9 jump",
        f"map {mapping_mode} span={relative_span:.2f}  {cal_txt}  |  o = dump profile",
        f"smooth {smoothing_preset} alpha={smoothing_alpha:.2f}  ~EMA lag {filter_lag_hint_ms:.0f} ms (rule-of-thumb)",
        f"FPS {fps:5.1f}  |  infer CPU (MediaPipe Python; no Metal delegate)",
        f"cap->infer p50/p95 {c2i_p50:4.1f}/{c2i_p95:4.1f} ms",
        f"infer->midi p50/p95 {i2m_p50:4.1f}/{i2m_p95:4.1f} ms",
        f"cap->midi p50/p95 {c2m_p50:4.1f}/{c2m_p95:4.1f} ms",
    ]
    if age is not None:
        lines.append(f"frame_age {age:4.1f} ms")

    if hand is not None and gesture is not None:
        x0, y0, x1, y1 = _landmark_bbox_pixels(hand.landmarks, w, h)
        cv2.rectangle(bgr, (x0, y0), (x1, y1), (0, 255, 0), 2)
        lines += [
            f"hand {hand.handedness} ({hand.handedness_score:.2f})",
            f"wrist norm x/y {gesture.axis_x:.2f} {gesture.axis_y:.2f}  open_scr {gesture.open_score:.2f}",
            f"open state = {gesture.is_open} (hysteresis)",
        ]
    else:
        lines.append("no hand — bars / CCs idle at 0")

    y = 18
    for line in lines:
        cv2.putText(
            bgr,
            line,
            (8, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 255, 255),
            1,
            cv2.LINE_AA,
        )
        y += 18

    # --- MIDI map: color-coded rows + bars (Analog Lab etc. pick which CC drives which knob).
    panel_h = min(_LEGEND_PANEL_RESERVED, max(96, h // 3))
    panel_top = max(0, h - panel_h)
    _darken_bottom_strip(bgr, panel_top)
    bar_w = max(64, min(168, w - 128))
    bar_x = max(8, w - bar_w - 44)
    bar_h = 10
    row_step = 28
    y0l = panel_top + 20

    host_ch = int(midi_channel) % 16 + 1
    _draw_cc_row(
        bgr,
        y_text=y0l,
        bar_x=bar_x,
        bar_y=y0l - 11,
        bar_w=bar_w,
        bar_h=bar_h,
        label=f"CC{cc_x} L/R wrist: LEFT=higher MIDI, RIGHT=lower (orange)",
        val=midi_x,
        bar_color=_COLOR_CC_X,
    )
    y0l += row_step
    _draw_cc_row(
        bgr,
        y_text=y0l,
        bar_x=bar_x,
        bar_y=y0l - 11,
        bar_w=bar_w,
        bar_h=bar_h,
        label=f"CC{cc_y} up/down wrist TOP=higher (green)",
        val=midi_y,
        bar_color=_COLOR_CC_Y,
    )
    y0l += row_step
    _draw_cc_row(
        bgr,
        y_text=y0l,
        bar_x=bar_x,
        bar_y=y0l - 11,
        bar_w=bar_w,
        bar_h=bar_h,
        label=f"CC{cc_open} hand open vs fist (purple)",
        val=midi_open,
        bar_color=_COLOR_CC_OPEN,
    )
    cv2.putText(
        bgr,
        f"MIDI ch {host_ch} — map CCs in plugin (Analog Lab: MIDI learn); CC{cc_x} may not mean time",
        (8, h - 6),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.36,
        (160, 200, 220),
        1,
        cv2.LINE_AA,
    )
