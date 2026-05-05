"""MediaPipe hand landmark tracking."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class HandResult:
    landmarks: Any  # mediapipe.framework.formats.landmark_pb2.NormalizedLandmarkList
    handedness: str  # "Left" / "Right" / "Unknown"
    handedness_score: float


class HandTracker:
    """Thin wrapper around MediaPipe Hands (solutions API)."""

    def __init__(self, model_complexity: int = 0) -> None:
        import mediapipe as mp

        self._mp = mp
        self._hands = mp.solutions.hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            model_complexity=model_complexity,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

    def close(self) -> None:
        self._hands.close()

    def process(self, rgb_bgr: np.ndarray) -> HandResult | None:
        """``rgb_bgr`` must be RGB uint8."""
        h, w, _ = rgb_bgr.shape
        if w < 2 or h < 2:
            return None
        res = self._hands.process(rgb_bgr)
        if not res.multi_hand_landmarks:
            return None
        lm = res.multi_hand_landmarks[0]
        label = "Unknown"
        score = 0.0
        if res.multi_handedness:
            cls = res.multi_handedness[0].classification[0]
            label = cls.label
            score = float(cls.score)
        return HandResult(landmarks=lm, handedness=label, handedness_score=score)
