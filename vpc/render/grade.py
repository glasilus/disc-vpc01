"""Грейд по референсу: перенос палитры, тона и света на готовый кадр.

Ступень рендера, а не эффект в цепочке. Стоит последней, после всей обработки
и mystery, поэтому палитра на выходе гарантирована независимо от того, что
натворили эффекты.

Ключевое решение - ОТКУДА берётся статистика источника. Не с обработанного
кадра, а с чистого, снятого до цепочки. Датамош, paint и визуализаторы дают
нефотографический цвет: если мерить по ним, статистика уезжает и грейд начинает
бороться с артефактами вместо того, чтобы окрасить их. Преобразование выводится
по паре «чистый кадр -> референс», а НАКЛАДЫВАЕТСЯ на финальный.

Три независимых переноса, каждый со своим регулятором и своим каналом, так что
они не спорят между собой:

    Tone     -> канал L      распределение яркости (контраст, точка чёрного)
    Palette  -> каналы a, b  оттенок и насыщенность, яркость не трогает
    Light    -> пространство куда в кадре падает свет (низкие частоты)

Tone и Palette схлопываются в ОДНУ таблицу 256x1x3, которая считается раз на
сегмент. На кадре остаётся cvtColor -> LUT -> cvtColor, порядка 15 мс на 720p.
Ручной параллелизм здесь не нужен и вреден: cvtColor и LUT внутри OpenCV уже
многопоточные, свои потоки только отнимают у них ядра.

Усреднение нескольких референсов идёт по СТАТИСТИКАМ, не по пикселям: среднее
двух картинок - всегда серая каша. Кривая яркости усредняется по квантилям, а
не по гистограммам. Разница принципиальная: сумма двух гистограмм размывает
контрастный и мягкий референс в вялую середину, а среднее квантилей («яркость
самого тёмного процента, второго процента, ...») сохраняет контраст. Это же
даёт бесплатную интерполяцию между референсами в режиме along.
"""
from __future__ import annotations

import os
from typing import List, Optional

import cv2
import numpy as np

MODE_OFF = 'off'
MODE_WHOLE = 'whole'      # все референсы в один look на весь ролик
MODE_ALONG = 'along'      # очередь референсов вдоль таймлайна

# В GUI режимы подписаны полнее, чем зовутся здесь. Конфиг приводит подпись к
# короткому имени, но принимаем и её: иначе «along track», просочившееся мимо
# конвертации, молча вело бы себя как whole - грейд бы работал, просто не тот.
_MODE_ALIASES = {'whole track': MODE_WHOLE, 'along track': MODE_ALONG}


def norm_mode(mode: str) -> str:
    return _MODE_ALIASES.get(mode, mode)

# Референс ужимается перед замером: статистике не нужно разрешение, а полный
# 4K-кадр считался бы заметно дольше без всякой пользы для результата.
_ANALYSIS_W = 256
_FIELD_W, _FIELD_H = 64, 36    # сетка поля света
_Q = 256                       # точек в квантильной кривой

_CLIP_EXTS = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v', '.wmv', '.flv',
              '.gif'}
_VIDEO_SAMPLES = 8             # сколько look'ов снимается с одного клипа

# Разброс канала, ниже которого масштабирование не имеет смысла: плоская
# заливка не несёт информации о насыщенности, и делить на её разброс - значит
# получить произвольно большой коэффициент из шума квантования.
_STD_FLOOR = 1.0
_SCALE_CLAMP = (0.25, 4.0)


class ReferenceLook:
    """Статистики одного референса. Пиксели не хранит - только замеры."""

    __slots__ = ('ab_mean', 'ab_std', 'l_curve', 'light')

    def __init__(self, ab_mean, ab_std, l_curve, light):
        self.ab_mean = ab_mean      # (2,) float32, средние a и b
        self.ab_std = ab_std        # (2,) float32, разбросы a и b
        self.l_curve = l_curve      # (_Q,) float32, яркость по квантилям
        self.light = light          # (_FIELD_H, _FIELD_W) float32, среднее 1.0


# ──────────────────────────────────────────────────────────────────────────
#   Замер
# ──────────────────────────────────────────────────────────────────────────

def _fit(rgb: np.ndarray) -> np.ndarray:
    """Ужимает кадр до ширины анализа. RGBA приводится к RGB."""
    if rgb.ndim == 3 and rgb.shape[2] == 4:
        rgb = cv2.cvtColor(rgb, cv2.COLOR_RGBA2RGB)
    h, w = rgb.shape[:2]
    if w > _ANALYSIS_W:
        nh = max(1, int(h * _ANALYSIS_W / w))
        rgb = cv2.resize(rgb, (_ANALYSIS_W, nh), interpolation=cv2.INTER_AREA)
    return np.ascontiguousarray(rgb)


def _quantile_curve(l: np.ndarray) -> np.ndarray:
    """Обратная функция распределения яркости: значение на каждом квантиле.

    Считается по `bincount`, а не сортировкой: данные uint8, различных значений
    максимум 256, и линейный проход дешевле сортировки миллиона пикселей. Так
    же устроен `_match_histograms` в effects/signal.py.

    Нулевые корзины выбрасываются, чтобы CDF строго возрастала - иначе
    `np.interp` получает плато и её результат на них не определён.
    """
    hist = np.bincount(l.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    vals = np.nonzero(hist)[0]
    if total <= 0 or vals.size == 0:
        return np.linspace(0.0, 255.0, _Q).astype(np.float32)
    if vals.size == 1:
        # Полностью однотонный кадр: распределение вырождено в точку.
        return np.full(_Q, float(vals[0]), dtype=np.float32)
    cdf = np.cumsum(hist[vals]) / total
    q = np.linspace(0.0, 1.0, _Q)
    return np.interp(q, cdf, vals.astype(np.float64)).astype(np.float32)


def _light_field(l: np.ndarray) -> np.ndarray:
    """Низкие частоты яркости, нормированные на среднее 1.0.

    Это «куда падает свет», а не «какой он»: сильное размытие убирает всё
    содержание кадра и оставляет только градиент освещения.
    """
    f = cv2.resize(l, (_FIELD_W, _FIELD_H), interpolation=cv2.INTER_AREA)
    f = cv2.GaussianBlur(f.astype(np.float32), (9, 9), 0)
    m = float(f.mean())
    if m < 1e-3:
        return np.ones((_FIELD_H, _FIELD_W), np.float32)
    return f / m


def look_from_frame(rgb: np.ndarray) -> ReferenceLook:
    """Снимает статистики с кадра RGB."""
    lab = cv2.cvtColor(_fit(rgb), cv2.COLOR_RGB2LAB)
    l = lab[:, :, 0]
    ab = lab[:, :, 1:].reshape(-1, 2).astype(np.float32)
    return ReferenceLook(ab.mean(axis=0), ab.std(axis=0),
                         _quantile_curve(l), _light_field(l))


# ──────────────────────────────────────────────────────────────────────────
#   Комбинирование look'ов
# ──────────────────────────────────────────────────────────────────────────

def average_looks(looks: List[ReferenceLook]) -> Optional[ReferenceLook]:
    """Средний look. Усредняются ЗАМЕРЫ, не пиксели - иначе серая каша."""
    if not looks:
        return None
    if len(looks) == 1:
        return looks[0]
    return ReferenceLook(
        np.mean([k.ab_mean for k in looks], axis=0).astype(np.float32),
        np.mean([k.ab_std for k in looks], axis=0).astype(np.float32),
        # Среднее квантильных кривых, а не гистограмм: так среднее двух
        # контрастных референсов остаётся контрастным.
        np.mean([k.l_curve for k in looks], axis=0).astype(np.float32),
        np.mean([k.light for k in looks], axis=0).astype(np.float32))


def blend_looks(a: ReferenceLook, b: ReferenceLook, t: float) -> ReferenceLook:
    """Промежуточный look между двумя. t=0 -> a, t=1 -> b."""
    t = float(np.clip(t, 0.0, 1.0))
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    u = 1.0 - t
    return ReferenceLook(a.ab_mean * u + b.ab_mean * t,
                         a.ab_std * u + b.ab_std * t,
                         a.l_curve * u + b.l_curve * t,
                         a.light * u + b.light * t)


# ──────────────────────────────────────────────────────────────────────────
#   Загрузка референсов
# ──────────────────────────────────────────────────────────────────────────

_LOOK_CACHE: dict = {}


def load_looks(path: str) -> List[ReferenceLook]:
    """Look'и одного файла. Картинка даёт один, клип - несколько по длине.

    Результат кэшируется по (путь, время правки, размер): замер референса не
    зависит от настроек рендера, и перечитывать файл на каждый прогон незачем.
    """
    if not path or not os.path.isfile(path):
        return []
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return []
    hit = _LOOK_CACHE.get(key)
    if hit is not None:
        return hit

    ext = os.path.splitext(path)[1].lower()
    looks = _looks_from_clip(path) if ext in _CLIP_EXTS else _looks_from_image(path)
    _LOOK_CACHE[key] = looks
    return looks


def _looks_from_image(path: str) -> List[ReferenceLook]:
    try:
        from PIL import Image as PILImage
        with PILImage.open(path) as im:
            rgb = np.array(im.convert('RGB'))
    except Exception:
        return []
    if rgb.size == 0:
        return []
    return [look_from_frame(rgb)]


def _looks_from_clip(path: str) -> List[ReferenceLook]:
    """Равномерная выборка по длине клипа.

    Читается готовым ClipReader - тем же, что обслуживает видео-слой и
    анимированные маски, так что GIF и видео поддерживаются одинаково.
    """
    from ..effects.clip_reader import ClipReader
    rd = ClipReader(path, max_w=_ANALYSIS_W * 2)
    if not rd.ok:
        return []
    try:
        n = max(1, min(_VIDEO_SAMPLES, rd.n_frames))
        out = []
        for i in range(n):
            # Середины равных долей, а не границы: первый и последний кадр
            # часто чёрные (фейд или паддинг контейнера) и портили бы замер.
            t = rd.duration * (i + 0.5) / n
            fr = rd.frame_at(t)
            if fr is not None and fr.size:
                out.append(look_from_frame(fr))
        return out
    finally:
        rd.release()


def load_reference_looks(paths) -> List[ReferenceLook]:
    """Плоская очередь look'ов по списку файлов, в порядке файлов."""
    out: List[ReferenceLook] = []
    for p in (paths or []):
        out.extend(load_looks(p))
    return out


# ──────────────────────────────────────────────────────────────────────────
#   Сам грейд
# ──────────────────────────────────────────────────────────────────────────

class ColorMatch:
    """Считает преобразование на сегмент и накладывает его на кадры.

    Таблица и карта света пересчитываются РАЗ НА СЕГМЕНТ, а не на кадр. Две
    причины: считать их на каждый кадр незачем (статистика источника внутри
    склейки почти не меняется), и главное - тогда грейд «дышал» бы, непрерывно
    подстраиваясь под содержимое. Той же болезнью болел бы хромакей в
    FX Region, там ключ точно так же зафиксирован на сегмент.
    """

    __slots__ = ('mode', 'looks', 'palette', 'tone', 'light',
                 '_seg_key', '_lut', '_gain', '_gain_shape')

    def __init__(self, mode: str, looks: List[ReferenceLook],
                 palette: float, tone: float, light: float):
        self.mode = norm_mode(mode)
        self.looks = looks
        self.palette = float(np.clip(palette, 0.0, 1.0))
        self.tone = float(np.clip(tone, 0.0, 1.0))
        self.light = float(np.clip(light, 0.0, 1.0))
        self._seg_key = None
        self._lut = None
        self._gain = None
        self._gain_shape = None

    # ── выбор референса ─────────────────────────────────────────────────────
    def look_at(self, pos: float) -> Optional[ReferenceLook]:
        """Look для позиции `pos` (0..1) на таймлайне.

        В режиме whole позиция игнорируется и отдаётся среднее по всем
        референсам. В режиме along очередь проходится от начала к концу с
        плавным переходом между соседями: линейная интерполяция квантильных
        кривых - это движение по кратчайшему пути между распределениями, то
        есть промежуточный look остаётся осмысленным, а не смесью двух.
        """
        if not self.looks:
            return None
        if self.mode != MODE_ALONG or len(self.looks) == 1:
            return average_looks(self.looks)
        f = float(np.clip(pos, 0.0, 1.0)) * (len(self.looks) - 1)
        i = int(f)
        if i >= len(self.looks) - 1:
            return self.looks[-1]
        return blend_looks(self.looks[i], self.looks[i + 1], f - i)

    # ── таблица ─────────────────────────────────────────────────────────────
    def _build_lut(self, src: ReferenceLook, ref: ReferenceLook) -> np.ndarray:
        """Таблица 256x1x3 в пространстве Lab: тон в L, палитра в a и b."""
        x = np.arange(256, dtype=np.float32)
        tbl = np.empty((256, 1, 3), np.uint8)

        # L: подгонка распределения. Позиция значения в исходном распределении
        # ищется по его же квантильной кривой, затем берётся значение
        # референса на той же позиции.
        if self.tone > 0.0:
            q = np.linspace(0.0, 1.0, _Q)
            pos = np.interp(x, src.l_curve, q)          # значение -> квантиль
            mapped = np.interp(pos, q, ref.l_curve)     # квантиль -> референс
            tbl[:, 0, 0] = np.clip(x + (mapped - x) * self.tone, 0, 255)
        else:
            tbl[:, 0, 0] = x

        # a, b: аффинное приведение среднего и разброса. Плоский канал не
        # растягиваем - у него нет насыщенности, которую можно масштабировать.
        for c in (0, 1):
            if self.palette > 0.0 and src.ab_std[c] > _STD_FLOOR:
                k = float(np.clip(ref.ab_std[c] / src.ab_std[c], *_SCALE_CLAMP))
            else:
                k = 1.0
            full = (x - src.ab_mean[c]) * k + ref.ab_mean[c]
            tbl[:, 0, c + 1] = np.clip(x + (full - x) * self.palette, 0, 255)
        return tbl

    def _build_gain(self, src: ReferenceLook, ref: ReferenceLook,
                    h: int, w: int) -> np.ndarray:
        """Карта множителя яркости, растянутая на кадр.

        Поле света фиксируется на сегмент и НЕ следует за движением в кадре:
        это виртуальная расстановка света, а не привязка к объектам. Так оно и
        выглядит осмысленно, и стоит один resize на склейку вместо размытия
        каждого кадра.
        """
        g = ref.light / np.maximum(src.light, 1e-3)
        g = 1.0 + (g - 1.0) * self.light
        g = cv2.resize(g.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
        return g[:, :, None]

    # ── применение ──────────────────────────────────────────────────────────
    def apply(self, processed: np.ndarray, clean: np.ndarray,
              seg_key, pos: float) -> np.ndarray:
        """Накладывает грейд на обработанный кадр.

        `clean` - кадр ДО цепочки эффектов, по нему меряется источник.
        `seg_key` - что-то постоянное внутри склейки (время её начала).
        """
        ref = self.look_at(pos)
        if ref is None:
            return processed
        h, w = processed.shape[:2]
        key = (seg_key, h, w)
        if key != self._seg_key:
            src = look_from_frame(clean)
            self._lut = self._build_lut(src, ref)
            self._gain = (self._build_gain(src, ref, h, w)
                          if self.light > 0.0 else None)
            self._seg_key = key

        out = processed
        if self.tone > 0.0 or self.palette > 0.0:
            lab = cv2.cvtColor(out, cv2.COLOR_RGB2LAB)
            out = cv2.cvtColor(cv2.LUT(lab, self._lut), cv2.COLOR_LAB2RGB)
        if self._gain is not None:
            f = out.astype(np.float32)
            f *= self._gain
            out = np.clip(f, 0, 255, out=f).astype(np.uint8)
        return out


def make_grade(rc) -> Optional[ColorMatch]:
    """Собирает ступень из конфига. None - выключена, кадр идёт как есть.

    None возвращается и когда все три регулятора в нуле: строить таблицу,
    которая ничего не меняет, и гонять два cvtColor на кадр незачем.
    """
    if norm_mode(rc.grade_mode) == MODE_OFF:
        return None
    palette, tone, light = rc.grade_palette, rc.grade_tone, rc.grade_light
    if max(palette, tone, light) <= 0.0:
        return None
    looks = load_reference_looks(rc.grade_refs)
    if not looks:
        return None
    return ColorMatch(norm_mode(rc.grade_mode), looks, palette, tone, light)
