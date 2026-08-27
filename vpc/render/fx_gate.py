"""Область применения эффектов: маска, ограничивающая, ГДЕ они видны.

Эффекты обрабатывают весь кадр целиком, и это не изменить - цепочка
последовательная, каждый фильтр читает и пишет всю картинку. Но результат
можно вернуть частично: снять чистый кадр до цепочки и в нужном месте
подмешать его обратно по маске.

    внутри маски  -> обработанный кадр
    снаружи       -> чистый исходник

Тот же приём уже используется у видео-слоя в режиме layer_only (спрятать
исходник, прогнать цепочку, склеить по альфе). Здесь он же с другой маской,
так что это один механизм, применённый дважды, а не два разных.

Граница действия: областью ограничена вся ОБРАБОТКА, а композитинг - нет.
Не ограничены оверлеи, видео-слой, рисунок и субтитры: их незачем обрезать по
цвету в кадре, они рисуются поверх целиком.

Важно, что порядок в цепочке задаётся объявлением в EFFECTS, а не списком
групп, и обрабатывающие эффекты в нём идут ДВУМЯ участками: фильтры и глитчи
до оверлеев, визуализаторы после рисунка. Поэтому гейт закрывает каждый
НЕПРЕРЫВНЫЙ участок отдельно, а не срабатывает один раз на всю цепочку -
одной границей эти два участка не разделить.
"""
from __future__ import annotations

import cv2
import numpy as np

# Группы композитинга: рисуются поверх и областью не ограничиваются.
# Всё остальное считается обработкой и гейтится.
UNGATED_GROUPS = frozenset({'PAINT', 'OVERLAYS'})

MODE_OFF = 'everywhere'          # эффекты по всему кадру, как раньше
MODE_FOREGROUND = 'foreground'   # эффекты по объекту: там, где ключевого цвета НЕТ
MODE_BACKGROUND = 'background'   # эффекты по выбитому фону

# Имена из ранних сборок. Понимаются молча, чтобы сохранённые пресеты работали.
_LEGACY_MODES = {'off': MODE_OFF, 'inside': MODE_FOREGROUND, 'outside': MODE_BACKGROUND}


class FxGate:
    """Считает маску области и склеивает обработанный кадр с чистым.

    Ключ считается один раз на сегмент, а не на каждый кадр: в режимах
    dominant/secondary цвет ключа пересчитывался бы от кадра к кадру и
    граница области дрожала бы сама по себе.
    """

    __slots__ = ('mode', 'source', 'key_mode', 'tolerance', 'softness', 'rgb',
                 '_ck', '_seg_t', '_canvas', '_canvas_cache', '_clip')

    def __init__(self, mode: str, source: str, key_mode: str, tolerance: int,
                 softness: int, rgb, canvas=None, clip=None):
        self.mode = mode
        self.source = source
        self.key_mode = key_mode
        self.tolerance = int(tolerance)
        self.softness = int(softness)
        self.rgb = tuple(int(v) for v in rgb)
        self._ck = None
        self._seg_t = None
        self._canvas = canvas          # маленькая маска по клеткам, uint8
        self._canvas_cache = None      # она же, растянутая под размер кадра
        self._clip = clip              # ClipMask: силуэты видео/GIF во времени

    # ── маска ───────────────────────────────────────────────────────────────
    def _key_for(self, frame: np.ndarray, seg_t: float):
        from ..effects.overlay import ChromaKeyEffect
        if self._ck is not None and self._seg_t == seg_t:
            return self._ck
        if self.key_mode == 'manual':
            ck = ChromaKeyEffect(key_color=self.rgb, tolerance=self.tolerance,
                                 edge_softness=self.softness)
        elif self.key_mode in ('dominant', 'secondary'):
            ck = ChromaKeyEffect.from_frame(
                frame, rank=0 if self.key_mode == 'dominant' else 1,
                tolerance=self.tolerance, edge_softness=self.softness)
        else:
            return None
        self._ck = ck
        self._seg_t = seg_t
        return ck

    def _canvas_mask(self, h: int, w: int):
        """Разметка по клеткам, растянутая на кадр. Кэшируется по размеру.

        Растягиваем ближайшим соседом: клетки должны остаться клетками, а не
        размазаться в градиент. Мягкость краёв, если она задана, добавляется
        отдельно размытием - тогда ползунок Softness работает одинаково для
        обоих источников маски.
        """
        if self._canvas is None or self._canvas.size == 0:
            return None
        c = self._canvas_cache
        if c is None or c.shape[:2] != (h, w):
            c = cv2.resize(self._canvas, (w, h), interpolation=cv2.INTER_NEAREST)
            if self.softness > 1:
                k = int(self.softness) | 1
                c = cv2.GaussianBlur(c, (k, k), 0)
            self._canvas_cache = c
        return c

    def mask(self, frame: np.ndarray, seg_t: float, frame_t: float = 0.0):
        """Маска 0..1 той же формы, что кадр. None - гейт не работает.

        ChromaKeyEffect.get_mask отдаёт 255 там, где пиксель НЕ похож на
        ключевой цвет, то есть на переднем плане. Поэтому 'foreground' берёт
        маску как есть, а 'background' - инвертированной.
        """
        if self.source == 'clip':
            if self._clip is None:
                return None
            m = self._clip.mask(frame_t, frame.shape[0], frame.shape[1])
            if m is None:
                return None
            m = m[:, :, 0]
        elif self.source == 'canvas':
            raw = self._canvas_mask(frame.shape[0], frame.shape[1])
            if raw is None:
                return None
            m = raw.astype(np.float32) / 255.0
        else:
            ck = self._key_for(frame, seg_t)
            if ck is None:
                return None
            m = ck.get_mask(frame).astype(np.float32) / 255.0
        if _LEGACY_MODES.get(self.mode, self.mode) == MODE_BACKGROUND:
            m = 1.0 - m
        return m[:, :, None]

    def composite(self, clean: np.ndarray, processed: np.ndarray,
                  seg_t: float, frame_t: float = 0.0) -> np.ndarray:
        """Возвращает чистый кадр за пределами области."""
        m = self.mask(clean, seg_t, frame_t)
        if m is None:
            return processed
        out = clean.astype(np.float32) * (1.0 - m) + processed.astype(np.float32) * m
        return np.clip(out, 0, 255).astype(np.uint8)


def make_gate(rc):
    """Собирает гейт из конфига. None - выключен, цепочка идёт как обычно."""
    mode = rc.fx_gate_mode
    if _LEGACY_MODES.get(mode, mode) == MODE_OFF:
        return None
    src = rc.fx_gate_source
    canvas = clip = None
    if src == 'clip':
        if not rc.fx_gate_clip_path:
            return None
        from ..effects.clip_mask import ClipMask
        clip = ClipMask(rc.fx_gate_clip_path, source=rc.fx_gate_clip_source,
                        threshold=rc.fx_gate_clip_threshold,
                        invert=rc.fx_gate_clip_invert,
                        playback=rc.fx_gate_clip_playback,
                        speed=rc.fx_gate_clip_speed,
                        softness=rc.fx_gate_softness,
                        key_rgb=rc.fx_gate_rgb,
                        key_tolerance=rc.fx_gate_tolerance)
        if not clip.ok():
            return None
    elif src == 'canvas':
        from ..gate_editor import decode_mask
        canvas = decode_mask(rc.fx_gate_canvas_data)
        if canvas is None or canvas.size == 0:
            return None            # разметки нет - гейтить нечем
    return FxGate(mode, src, rc.fx_gate_key_mode, rc.fx_gate_tolerance,
                  rc.fx_gate_softness, rc.fx_gate_rgb, canvas, clip)
