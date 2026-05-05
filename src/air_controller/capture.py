"""Webcam capture with latest-frame-only draining."""

from __future__ import annotations

import os
from time import monotonic_ns

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2

try:
    import cv2.utils.logging as cv2_log

    cv2_log.setLogLevel(cv2_log.LOG_LEVEL_SILENT)
except Exception:
    pass

import numpy as np


# Upper bound for grab-drain per read; an unbounded ``while grab()`` never exits on a
# live stream (each grab may wait for the next frame), which freezes the GUI thread.
_MAX_GRAB_DRAIN = 16


class Camera:
    def __init__(self, device_index: int = 0) -> None:
        self.device_index = int(device_index)
        self._cap = cv2.VideoCapture(self.device_index)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open camera device_index={self.device_index}")
        try:
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except (cv2.error, TypeError, AttributeError):
            pass

    @staticmethod
    def probe(device_index: int) -> bool:
        """Return True if OpenCV can open this capture index (opens and closes)."""
        cap = cv2.VideoCapture(int(device_index))
        ok = bool(cap.isOpened())
        cap.release()
        return ok

    @staticmethod
    def next_available_index(
        current: int,
        direction: int,
        *,
        probe_max_index: int,
    ) -> int | None:
        """Next openable index in 0..probe_max_index; direction +1 or -1 (wraps)."""
        ring = int(probe_max_index) + 1
        if ring < 1:
            return None
        cur = int(current) % ring
        step = 1 if direction > 0 else -1
        for dist in range(1, ring + 1):
            nxt = (cur + step * dist) % ring
            if Camera.probe(nxt):
                return nxt
        return None

    def read_latest(self) -> tuple[bool, np.ndarray | None, int | None]:
        """Return (ok, bgr_frame, frame_monotonic_ns).

        Drains buffered frames so the returned image is the freshest available.
        ``frame_monotonic_ns`` is the host time after decode (camera SDK timestamps
        are not used here).
        """
        grabbed = 0
        while grabbed < _MAX_GRAB_DRAIN:
            ret = self._cap.grab()
            if not ret:
                break
            grabbed += 1

        if grabbed:
            ok, frame = self._cap.retrieve()
            t = monotonic_ns()
            return ok and frame is not None, frame, t

        ok, frame = self._cap.read()
        t = monotonic_ns()
        return ok and frame is not None, frame, t

    def release(self) -> None:
        self._cap.release()
