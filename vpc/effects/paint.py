"""Paint Canvas: применяет нарисованную пользователем бинарную маску к цветовому оверлею, лагу кадров или искажению."""
from __future__ import annotations

import collections
import base64
import io
import cv2
import numpy as np
from PIL import Image

from vpc.analyzer import Segment, SegmentType
from .base import BaseEffect
from .mask_modes import apply_mask_mode


def decode_paint_canvas(base64_str: str) -> np.ndarray | None:
    """Декодирует base64-строку PNG в 2D grayscale-массив NumPy."""
    if not base64_str or not isinstance(base64_str, str):
        return None
    try:
        if ',' in base64_str:
            base64_str = base64_str.split(',')[1]
        img_bytes = base64.b64decode(base64_str)
        img = Image.open(io.BytesIO(img_bytes)).convert('L')
        return np.array(img)
    except Exception as e:
        print(f"[PAINT] Failed to decode canvas: {e}")
        return None


class PaintCanvasEffect(BaseEffect):
    """Использует пользовательский рисунок как маску для цветовых оверлеев, задержки кадров (lag) или искажения (warp)."""

    trigger_types = [
        SegmentType.IMPACT, SegmentType.NOISE, SegmentType.DROP,
        SegmentType.SUSTAIN, SegmentType.BUILD, SegmentType.SILENCE
    ]

    def __init__(self, canvas_mask: np.ndarray | None = None, mode: str = 'lag',
                 delay_frames: int = 10, warp_intensity: float = 0.3,
                 color_r: int = 0, color_g: int = 255, color_b: int = 0,
                 clip_mask=None, **kw):
        super().__init__(**kw)
        self.canvas_mask = canvas_mask
        # Живая маска из видео/GIF. Если она задана, рисунок с холста не
        # используется: маска берётся из силуэтов клипа и меняется покадрово.
        # Настройки у неё СВОИ, независимые от такой же маски у FX Region -
        # так же, как хромакей оверлеев независим от хромакея гейта.
        self.clip_mask = clip_mask
        self.mode = mode
        self.delay_frames = max(1, int(delay_frames))
        self.warp_intensity = warp_intensity
        self.color_r = color_r
        self.color_g = color_g
        self.color_b = color_b
        
        self.history: collections.deque[np.ndarray] | None = None
        self._t = 0

    def _current_mask(self, w: int, h: int):
        """Маска на текущий кадр: живой силуэт клипа либо статичный рисунок.

        Клип имеет приоритет: если он задан и отдал кадр, холст не смотрим.
        Если клип кончился (playback='once'), возвращаем None - эффект просто
        пропускает кадр, а не подставляет молча другую маску.
        """
        if self.clip_mask is not None:
            m = self.clip_mask.mask(float(getattr(self, 'frame_time', 0.0)), h, w)
            if m is None:
                return None
            # Внутренний контракт paint: 0 - внутри рисунка. Инвертируем, чтобы
            # силуэт клипа читался как "рисунок здесь".
            return (255 - (m[:, :, 0] * 255.0)).astype(np.uint8)
        if self.canvas_mask is None:
            return None
        return cv2.resize(self.canvas_mask, (w, h), interpolation=cv2.INTER_NEAREST)

    def apply(self, frame: np.ndarray, seg: Segment, draft: bool) -> np.ndarray:
        # Очередь истории нужно обновлять на каждом кадре без исключений, иначе
        # lag будет прерываться из-за gating по trigger/chance.
        h, w = frame.shape[:2]
        if self.history is None or not self.history or self.history[0].shape != frame.shape:
            self.history = collections.deque(maxlen=self.delay_frames)
            for _ in range(self.delay_frames):
                self.history.append(frame.copy())
        else:
            if self.history.maxlen != self.delay_frames:
                new_hist = collections.deque(maxlen=self.delay_frames)
                new_hist.extend(self.history)
                self.history = new_hist
            self.history.append(frame.copy())

        return super().apply(frame, seg, draft)

    def _apply(self, frame: np.ndarray, seg: Segment, draft: bool) -> np.ndarray:
        # Маска может прийти либо с холста, либо из клипа - проверять только
        # холст нельзя, иначе живая маска не сработает при пустом рисунке.
        # Само наличие маски проверяется ниже, у _current_mask.
        if self.canvas_mask is None and self.clip_mask is None:
            return frame

        h, w = frame.shape[:2]

        # NEAREST, а не линейная интерполяция - иначе края штриха размажутся.
        mask_resized = self._current_mask(w, h)
        if mask_resized is None:
            return frame

        self._t += 1
        intensity_factor = 0.2 + 0.8 * self.scaled_intensity(seg)
        amp = self.warp_intensity * 25.0 * intensity_factor
        delayed_frame = self.history[0] if self.history else frame

        result = apply_mask_mode(
            frame, mask_resized, self.mode,
            delayed_frame=delayed_frame,
            color=(self.color_r, self.color_g, self.color_b),
            amp=amp, t=self._t)

        return self._blend_by_intensity(seg, result, frame)
