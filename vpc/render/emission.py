"""ступень PROJECTOR: тональная кривая под проектор."""

from __future__ import annotations

from typing import Optional

import cv2
import numpy as np


MODE_OFF = 'off'
MODE_PROJECTOR = 'projector'
MODES = (MODE_OFF, MODE_PROJECTOR)


class Emission:
    """подрезка чёрного, гамма и разгон светов, свёрнутые в один LUT."""

    def __init__(self, black: float = 0.0, gamma: float = 1.0,
                 gain: float = 1.0):
        self.black = max(0.0, min(0.5, float(black)))
        self.gamma = max(0.1, min(4.0, float(gamma)))
        self.gain = max(1.0, min(4.0, float(gain)))
        self._lut = self._build()

    def _build(self) -> np.ndarray:
        x = np.arange(256, dtype=np.float32) / 255.0
        y = (x - self.black) / max(1e-3, 1.0 - self.black)
        np.clip(y, 0.0, 1.0, out=y)
        y **= self.gamma
        # множитель взвешен квадратом яркости: тянет верх, не трогая середину
        y *= 1.0 + (self.gain - 1.0) * y * y
        np.clip(y, 0.0, 1.0, out=y)
        return (y * 255.0 + 0.5).astype(np.uint8).reshape(256, 1)

    @property
    def is_identity(self) -> bool:
        return bool((self._lut.ravel() == np.arange(256, dtype=np.uint8)).all())

    def apply(self, frame: np.ndarray) -> np.ndarray:
        return cv2.LUT(frame, self._lut)


def make_emission(rc) -> Optional[Emission]:
    """None - ступень выключена или ничего не меняет."""
    if rc.emit_mode != MODE_PROJECTOR:
        return None
    st = Emission(rc.emit_black, rc.emit_gamma, rc.emit_gain)
    return None if st.is_identity else st
