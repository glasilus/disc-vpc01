"""Клип как маска: силуэты видео или GIF, меняющиеся во времени.

Статичная маска (размеченный холст) стоит на месте, а эта живёт: область
применения повторяет силуэты того, что происходит в клипе. Декодированием
занимается общая `ClipReader` - та же, что у видео-слоя, поэтому нового кода
чтения здесь нет, только превращение кадра в маску.

Откуда берётся силуэт:

    auto   альфа файла, если она есть (GIF, WebP), иначе порог по яркости
    alpha  только альфа; без неё маска пустая
    luma   только яркость с порогом - для обычного видео
    chroma порог по несходству с ключевым цветом - для съёмки на зелёнке
"""
from __future__ import annotations

import cv2
import numpy as np

from .clip_reader import ClipReader


class ClipMask:
    """Отдаёт маску 0..1 на момент времени. Ленивая: клип открывается при первом
    обращении, а не при сборке цепочки - выключенная маска ничего не стоит."""

    __slots__ = ('path', 'source', 'threshold', 'invert', 'playback',
                 'speed', 'offset', 'softness', 'key_rgb', 'key_tolerance',
                 '_reader', '_cache_t', '_cache')

    def __init__(self, path: str, source: str = 'auto', threshold: float = 0.5,
                 invert: bool = False, playback: str = 'loop', speed: float = 1.0,
                 offset: float = 0.0, softness: int = 1,
                 key_rgb=(0, 255, 0), key_tolerance: int = 30):
        self.path = path or ''
        self.source = source
        self.threshold = float(threshold)
        self.invert = bool(invert)
        self.playback = playback
        self.speed = max(0.01, float(speed))
        self.offset = float(offset)
        self.softness = int(softness)
        self.key_rgb = tuple(int(v) for v in key_rgb)
        self.key_tolerance = int(key_tolerance)
        self._reader = None
        self._cache_t = None
        self._cache = None

    @property
    def reader(self) -> ClipReader:
        if self._reader is None:
            self._reader = ClipReader(self.path)
        return self._reader

    def ok(self) -> bool:
        return bool(self.path) and self.reader.ok

    def _clip_time(self, t_sec: float):
        """Позиция внутри клипа. Правила те же, что у видео-слоя."""
        r = self.reader
        if not r.ok or r.duration <= 0:
            return None
        t = float(t_sec) * self.speed + self.offset
        d = r.duration
        if self.playback == 'once':
            return None if (t < 0 or t >= d) else t
        if self.playback == 'pingpong':
            period = d * 2.0
            t = t % period
            return t if t <= d else (period - t)
        return t % d

    def _silhouette(self, raw: np.ndarray) -> np.ndarray:
        """Кадр клипа -> маска uint8 в его собственном разрешении."""
        has_alpha = raw.ndim == 3 and raw.shape[2] == 4
        src = self.source
        if src == 'auto':
            src = 'alpha' if has_alpha else 'luma'

        if src == 'alpha':
            if not has_alpha:
                return np.zeros(raw.shape[:2], np.uint8)
            return raw[:, :, 3]

        rgb = raw[:, :, :3] if raw.ndim == 3 else cv2.cvtColor(raw, cv2.COLOR_GRAY2RGB)
        if src == 'chroma':
            # Маска = НЕсходство с ключевым цветом: силуэт там, где ключа нет.
            from .overlay import ChromaKeyEffect
            ck = ChromaKeyEffect(key_color=self.key_rgb,
                                 tolerance=self.key_tolerance,
                                 edge_softness=max(1, self.softness))
            return ck.get_mask(rgb)

        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        thr = int(np.clip(self.threshold, 0.0, 1.0) * 255)
        _, m = cv2.threshold(gray, thr, 255, cv2.THRESH_BINARY)
        return m

    def mask(self, t_sec: float, h: int, w: int):
        """Маска 0..1 формы (h, w, 1). None - показывать нечего.

        Кэш по времени кадра, а не по сегменту: клип меняется покадрово, и
        сегментный кэш заморозил бы силуэт на весь сегмент.
        """
        if not self.path:
            return None
        key = (round(float(t_sec), 4), h, w)
        if self._cache_t == key:
            return self._cache
        t = self._clip_time(t_sec)
        if t is None:
            return None
        raw = self.reader.frame_at(t)
        if raw is None or raw.size == 0:
            return None
        m = self._silhouette(raw)
        m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR)
        if self.softness > 1 and self.source != 'chroma':
            k = int(self.softness) | 1
            m = cv2.GaussianBlur(m, (k, k), 0)
        out = m.astype(np.float32) / 255.0
        if self.invert:
            out = 1.0 - out
        out = out[:, :, None]
        self._cache_t, self._cache = key, out
        return out
