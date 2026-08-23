"""Видео/GIF-слой, проигрываемый поверх исходного кадра.

Отличие от `OverlayEffect`: тот берёт из клипа несколько разрозненных кадров и
показывает по одному на сегмент - движения нет by design. Здесь клип реально
ПРОИГРЫВАЕТСЯ вдоль таймлайна проекта, с прозрачностью через альфу или хромакей.

Ключевая идея маршрутизации эффектов
------------------------------------
Цепочка эффектов плоская и упорядоченная (см. `build_chain`), поэтому вопрос
"бьют ли эффекты по верхнему слою" - это вопрос ПОЗИЦИИ композита в цепочке:

    clean       склейка на своём месте в OVERLAYS: эффекты уже отработали по
                источнику, слой ложится нетронутым (paint/субтитры - выше него)
    both        склейка в 'pre': дальше вся цепочка корёжит оба слоя разом
    layer_only  две фазы, 'pre' и 'post', с общим состоянием: 'pre' прячет
                чистый источник и пускает по цепочке СЛОЙ, 'post' возвращает
                источник и склеивает его с покорёженным слоем

Последний режим намеренно сделан без второго прогона цепочки. Прогнать те же
объекты эффектов дважды за кадр нельзя: у эффектов с историей кадров (feedback,
ghost trails, семейство datamosh) внутри лежит состояние, и два разных
изображения за тик его портят. Подмена того, что течёт по цепочке, даёт тот же
результат за один проход и без дублирования состояния.
"""
from __future__ import annotations

import os

import cv2
import numpy as np

from vpc.analyzer import SegmentType
from .base import BaseEffect, _ensure_uint8
from .overlay import ChromaKeyEffect


_GIF_EXTS = {'.gif', '.webp'}


class _ClipReader:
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


def _blend(base: np.ndarray, top: np.ndarray, mode: str) -> np.ndarray:
    """Смешение двух float32 RGB-массивов в диапазоне 0..255 (без учёта альфы)."""
    if mode == 'screen':
        return 255.0 - (255.0 - base) * (255.0 - top) / 255.0
    if mode == 'multiply':
        return base * top / 255.0
    return top


class VideoLayerEffect(BaseEffect):
    """Проигрывает видео/GIF поверх кадра; см. модульную docstring про маршрутизацию."""

    trigger_types = list(SegmentType)

    def __init__(self, clip_path='', routing='clean', fit='fill',
                 transparency='auto', opacity=1.0, blend_mode='normal',
                 playback='loop', speed=1.0, start_offset=0.0,
                 scale=0.5, position='center',
                 chroma_mode='none', chroma_tolerance=30, chroma_softness=5,
                 chroma_key=None, **kw):
        super().__init__(**kw)
        self.clip_path = clip_path
        self.routing = routing
        self.fit = fit
        self.transparency = transparency
        self.opacity = float(opacity)
        self.blend_mode = blend_mode
        self.playback = playback
        self.speed = max(0.01, float(speed))
        self.start_offset = float(start_offset)
        self.scale = float(scale)
        self.position = position
        self.chroma_mode = chroma_mode
        self.chroma_tolerance = int(chroma_tolerance)
        self.chroma_softness = int(chroma_softness)
        self.chroma_key = chroma_key

        self._reader: _ClipReader | None = None
        self._stashed: np.ndarray | None = None   # чистый источник для layer_only
        self._auto_ck: ChromaKeyEffect | None = None

    # ── подключение к цепочке ───────────────────────────────────────────────
    def chain_phases(self):
        """Куда встать в цепочке. Читается `build_chain`.

        Возвращает список (slot, объект). В layer_only это ДВЕ фазы, делящие
        один self: одна прячет источник, другая возвращает его и склеивает.
        Две явные фазы, а не один объект с флагом "чётный/нечётный вызов":
        `_apply_chain` глотает исключения эффектов, и первый же сбой посреди
        цепочки сбил бы такой флаг из фазы в фазу необратимо.
        """
        if self.routing == 'both':
            return [('pre', self)]
        if self.routing == 'layer_only':
            return [('pre', _LayerStashPhase(self)), ('post', _LayerCompositePhase(self))]
        return [('normal', self)]

    # ── доступ к клипу ──────────────────────────────────────────────────────
    @property
    def reader(self) -> _ClipReader:
        if self._reader is None:
            self._reader = _ClipReader(self.clip_path)
        return self._reader

    def _clip_time(self) -> float | None:
        """Позиция внутри клипа для текущего кадра, либо None если показывать нечего.

        Маппинг идёт по ВРЕМЕНИ, а не по номерам кадров, поэтому расхождение
        fps клипа и fps проекта учитывается само: speed=1.0 всегда означает
        родную скорость клипа.
        """
        r = self.reader
        if not r.ok or r.duration <= 0:
            return None
        t = float(getattr(self, 'frame_time', 0.0)) * self.speed + self.start_offset
        d = r.duration
        if self.playback == 'once':
            return None if (t < 0 or t >= d) else t
        if self.playback == 'pingpong':
            period = d * 2.0
            t = t % period
            return t if t <= d else (period - t)
        return t % d        # loop

    def _layer_rgb_alpha(self, out_h: int, out_w: int):
        """Кадр слоя, вписанный в (out_h, out_w), плюс альфа 0..1 того же размера."""
        t = self._clip_time()
        if t is None:
            return None, None
        raw = self.reader.frame_at(t)
        if raw is None or raw.size == 0:
            return None, None

        # Разделяем цвет и альфу до масштабирования, чтобы края не тянули
        # за собой цвет прозрачных пикселей.
        if raw.ndim == 3 and raw.shape[2] == 4:
            rgb = np.ascontiguousarray(raw[:, :, :3])
            src_a = raw[:, :, 3].astype(np.float32) / 255.0
        else:
            rgb = raw if raw.ndim == 3 else cv2.cvtColor(raw, cv2.COLOR_GRAY2RGB)
            src_a = None

        lh, lw = rgb.shape[:2]
        if lh < 1 or lw < 1:
            return None, None

        canvas = np.zeros((out_h, out_w, 3), dtype=np.uint8)
        # Две РАЗНЫЕ маски, их нельзя смешивать:
        #   placement - где слой вообще лежит в кадре (геометрия);
        #   content   - насколько прозрачны его собственные пиксели (альфа/ключ).
        # Итоговая альфа = произведение. Если их спутать, 'transparency=none'
        # растянет слой на весь кадр вместо своего прямоугольника.
        placement = np.zeros((out_h, out_w), dtype=np.float32)
        content = np.zeros((out_h, out_w), dtype=np.float32)

        if self.fit == 'fill':
            # cover: заполняем кадр целиком, лишнее по длинной стороне обрезаем.
            s = max(out_w / lw, out_h / lh)
            nw, nh = max(1, int(round(lw * s))), max(1, int(round(lh * s)))
            rs = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_LINEAR)
            x0, y0 = (nw - out_w) // 2, (nh - out_h) // 2
            canvas = rs[y0:y0 + out_h, x0:x0 + out_w].copy()
            placement[:] = 1.0
            if src_a is not None:
                as_ = cv2.resize(src_a, (nw, nh), interpolation=cv2.INTER_LINEAR)
                content = as_[y0:y0 + out_h, x0:x0 + out_w].copy()
            else:
                content[:] = 1.0
        else:
            nh = max(1, int(out_h * self.scale))
            nw = max(1, int(lw * nh / lh))
            nw, nh = min(nw, out_w), min(nh, out_h)
            rs = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_LINEAR)
            x, y = self._place(out_w, out_h, nw, nh)
            canvas[y:y + nh, x:x + nw] = rs
            placement[y:y + nh, x:x + nw] = 1.0
            if src_a is not None:
                content[y:y + nh, x:x + nw] = cv2.resize(
                    src_a, (nw, nh), interpolation=cv2.INTER_LINEAR)
            else:
                content[y:y + nh, x:x + nw] = 1.0

        # Прозрачность содержимого. 'none' - полностью непрозрачные пиксели,
        # но геометрию размещения это не отменяет.
        if self.transparency == 'none':
            content = placement.copy()
        else:
            has_src_alpha = src_a is not None
            use_ck = (self.chroma_mode != 'none'
                      and (self.transparency == 'chroma'
                           or (self.transparency == 'auto' and not has_src_alpha)))
            if self.transparency == 'alpha':
                use_ck = False
            if use_ck:
                content = content * (self._chroma_mask(canvas) / 255.0)

        return canvas, placement * content

    def _place(self, ow, oh, nw, nh):
        import random
        free_x, free_y = max(0, ow - nw), max(0, oh - nh)
        if self.position == 'center':
            return free_x // 2, free_y // 2
        if self.position == 'random_corner':
            return (random.choice([0, free_x]), random.choice([0, free_y]))
        return random.randint(0, free_x), random.randint(0, free_y)

    def _chroma_mask(self, rgb: np.ndarray) -> np.ndarray:
        """Маска 0..255: 255 = оставить пиксель. Ключ переиспользуем из overlay."""
        ck = self.chroma_key
        if ck is None:
            if self.chroma_mode in ('dominant', 'secondary'):
                # Ключ считаем один раз по первому кадру: пересчёт на каждом
                # кадре заставлял бы ключевой цвет дрожать вместе с картинкой.
                if self._auto_ck is None:
                    self._auto_ck = ChromaKeyEffect.from_frame(
                        rgb, rank=0 if self.chroma_mode == 'dominant' else 1,
                        tolerance=self.chroma_tolerance,
                        edge_softness=self.chroma_softness)
                ck = self._auto_ck
            else:
                return np.full(rgb.shape[:2], 255, np.uint8)
        return ck.get_mask(rgb)

    def composite_over(self, base: np.ndarray) -> np.ndarray:
        """Склеивает слой поверх `base`. Используется и обычным путём, и фазами."""
        h, w = base.shape[:2]
        rgb, alpha = self._layer_rgb_alpha(h, w)
        if rgb is None:
            return base
        a = (alpha * self.opacity)[:, :, None].astype(np.float32)
        bf = base.astype(np.float32)
        top = _blend(bf, rgb.astype(np.float32), self.blend_mode)
        return _ensure_uint8(bf * (1.0 - a) + top * a)

    def _apply(self, frame, seg, draft):
        return self.composite_over(frame)

    def __del__(self):
        try:
            if self._reader is not None:
                self._reader.release()
        except Exception:
            pass


class _LayerPhase(BaseEffect):
    """Общий предок фаз layer_only. Гейтинг обходим - фазы обязаны идти всегда.

    Если бы одна фаза сработала, а вторая нет (chance/trigger отсекли), кадр
    ушёл бы в вывод со слоем вместо источника.
    """
    trigger_types = list(SegmentType)

    def __init__(self, owner: VideoLayerEffect):
        super().__init__(enabled=True, chance=1.0)
        self.owner = owner

    def apply(self, frame, seg, draft):     # без гейтинга BaseEffect
        try:
            return self._run(frame)
        except Exception:
            return frame

    def _apply(self, frame, seg, draft):
        # BaseEffect объявляет _apply абстрактным. Сюда управление не доходит:
        # гейтинг обойдён переопределённым apply выше.
        return self._run(frame)

    def _run(self, frame):
        raise NotImplementedError


class _LayerStashPhase(_LayerPhase):
    """'pre': прячет чистый источник и пускает по цепочке слой на чёрном фоне."""

    def _run(self, frame):
        o = self.owner
        o.frame_time = self.frame_time
        h, w = frame.shape[:2]
        rgb, alpha = o._layer_rgb_alpha(h, w)
        if rgb is None:
            o._stashed = None       # показывать нечего - цепочка идёт по источнику
            return frame
        o._stashed = frame
        o._stashed_alpha = alpha
        # Слой кладём на чёрное: дальше цепочка работает только с его пикселями.
        return _ensure_uint8(rgb.astype(np.float32) * alpha[:, :, None])


class _LayerCompositePhase(_LayerPhase):
    """'post': возвращает источник и склеивает его с покорёженным слоем."""

    def _run(self, frame):
        o = self.owner
        base = getattr(o, '_stashed', None)
        if base is None or base.shape != frame.shape:
            return frame
        alpha = getattr(o, '_stashed_alpha', None)
        if alpha is None:
            alpha = np.ones(frame.shape[:2], np.float32)
        o._stashed = None
        # Маска снята ДО цепочки: геометрические эффекты, утащившие пиксели за
        # исходный силуэт, обрежутся. При fit='fill' силуэт - весь кадр, так
        # что это заметно только на хромакее/альфе вместе с warp-эффектами.
        a = (alpha * o.opacity)[:, :, None].astype(np.float32)
        bf = base.astype(np.float32)
        top = _blend(bf, frame.astype(np.float32), o.blend_mode)
        return _ensure_uint8(bf * (1.0 - a) + top * a)
