"""Чтение клипа по времени: общая машинерия для видео-слоя и анимированных масок.

Изначально жила внутри video_layer, но нужна и там, где клип работает маской, а
не картинкой. Вынесена как есть - поведение видео-слоя не менялось.

Клип целиком в память не поднимается: чтение последовательное, перемотка только
на прыжке назад, последний кадр кэшируется (fps проекта обычно выше fps клипа,
и один кадр отдаётся несколько раз подряд).
"""
from __future__ import annotations

import os

import cv2
import numpy as np


_GIF_EXTS = {'.gif', '.webp'}


class ClipReader:
    """Ленивое чтение клипа: кадр по времени, без загрузки клипа в память.

    Клип целиком в RAM не поднимаем сознательно - на этом уже обжигались в
    `overlay._LazyVideoFrame` (минутный 1080p ~ 11 ГБ). Здесь чтение
    последовательное: держим один открытый VideoCapture и идём вперёд, а
    перематываем только на прыжке назад (зацикливание) или на большом скачке.
    """

    def __init__(self, path: str, max_w: int = 1920):
        self.path = path
        self.max_w = max_w
        self.ok = False
        self.fps = 0.0
        self.n_frames = 0
        self.duration = 0.0
        self.has_alpha = False

        self._cap = None
        self._gif = None            # список RGBA-кадров для GIF/WebP
        self._gif_times = None      # накопленные времена начала кадров
        self._cache_idx = -1
        self._cache = None
        self._next_idx = 0

        if not path or not os.path.isfile(path):
            return
        ext = os.path.splitext(path)[1].lower()
        if ext in _GIF_EXTS:
            self._open_gif(path)
        else:
            self._open_video(path)

    # ── открытие ────────────────────────────────────────────────────────────
    def _open_gif(self, path: str):
        """GIF/анимированный WebP через PIL: здесь есть и альфа, и длительности кадров."""
        try:
            from PIL import Image as PILImage, ImageSequence
        except Exception:
            return
        try:
            im = PILImage.open(path)
            frames, times, t = [], [], 0.0
            for fr in ImageSequence.Iterator(im):
                rgba = np.array(fr.convert('RGBA'))
                h, w = rgba.shape[:2]
                if w > self.max_w:
                    nh = max(1, int(h * self.max_w / w))
                    rgba = cv2.resize(rgba, (self.max_w, nh), interpolation=cv2.INTER_AREA)
                frames.append(rgba)
                times.append(t)
                # duration в мс; у битых GIF бывает 0 - подставляем 100 мс, как браузеры
                t += max(0.02, float(fr.info.get('duration', 100)) / 1000.0)
            if not frames:
                return
            self._gif = frames
            self._gif_times = times
            self.duration = t
            self.n_frames = len(frames)
            self.fps = self.n_frames / t if t > 0 else 10.0
            self.has_alpha = any(f.shape[2] == 4 and f[:, :, 3].min() < 255 for f in frames)
            self.ok = True
        except Exception:
            self._gif = None

    def _open_video(self, path: str):
        try:
            cap = cv2.VideoCapture(path)
            if not cap.isOpened():
                cap.release()
                return
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if fps <= 0.1 or fps > 240.0:
                fps = 25.0
            if n <= 0:
                cap.release()
                return
            self._cap = cap
            self.fps = fps
            self.n_frames = n
            self.duration = n / fps
            # cv2.VideoCapture всегда отдаёт BGR без альфы, поэтому прозрачность
            # у видео-слоя достигается только хромакеем. Для клипов с реальным
            # альфа-каналом (WebM VP9 alpha, ProRes 4444) нужен PyAV - это
            # отдельный шаг, здесь честно сообщаем, что альфы нет.
            self.has_alpha = False
            self.ok = True
        except Exception:
            self._cap = None

    # ── выборка кадра ───────────────────────────────────────────────────────
    def frame_at(self, t: float):
        """Кадр в момент `t` секунд от начала клипа. RGB HxWx3 или RGBA HxWx4."""
        if not self.ok:
            return None
        if self._gif is not None:
            return self._gif_frame(t)
        return self._video_frame(t)

    def _gif_frame(self, t: float):
        # Кадров у GIF мало, поэтому простой линейный поиск дешевле бисекции
        # и не требует лишних импортов.
        idx = 0
        for i, start in enumerate(self._gif_times):
            if start <= t:
                idx = i
            else:
                break
        return self._gif[idx]

    def _video_frame(self, t: float):
        idx = int(t * self.fps)
        if idx < 0:
            idx = 0
        if idx >= self.n_frames:
            idx = self.n_frames - 1
        if idx == self._cache_idx and self._cache is not None:
            return self._cache          # fps проекта обычно выше fps клипа

        cap = self._cap
        if cap is None:
            return self._cache

        # Вперёд на небольшой шаг дочитываем последовательно - это заметно
        # дешевле seek'а и не ломает межкадровое предсказание кодека.
        if 0 <= idx - self._next_idx <= 8:
            for _ in range(idx - self._next_idx):
                cap.grab()
                self._next_idx += 1
        elif idx != self._next_idx:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            self._next_idx = idx

        ret, bgr = cap.read()
        self._next_idx += 1
        if not ret or bgr is None:
            return self._cache
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        if w > self.max_w:
            nh = max(1, int(h * self.max_w / w))
            rgb = cv2.resize(rgb, (self.max_w, nh), interpolation=cv2.INTER_AREA)
        self._cache_idx = idx
        self._cache = rgb
        return rgb

    def release(self):
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None


