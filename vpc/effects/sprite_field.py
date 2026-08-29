"""Поле спрайтов из пользовательских картинок, гифок и видео.

Motion задаёт закон движения, всё остальное общее:

    fall    падение с ветром, покачиванием и параллаксом (снег, дождь, листья)
    drift   свободный полёт с отскоком от краёв, ветер закручивает траектории
    burst   вспышки пачками по битам, каждая живёт Life секунд и гаснет
    tile    сплошная плитка из спрайтов, ползущая по кадру

Клипы читаются через ClipReader: один декод на источник на кадр, целиком в
RAM не поднимаются. Готовые спрайты кешируются между кадрами по бакетам
размера и угла, так что после прогрева пересчитывается около десятой части.
"""
from __future__ import annotations

import json
import math
import os

import cv2
import numpy as np

from vpc.analyzer import SegmentType
from .base import SegmentGatedEffect, _ensure_uint8, blit_rgba
from .clip_reader import ClipReader
from .overlay import ChromaKeyEffect


MOTIONS = ('fall', 'drift', 'burst', 'tile')
DIRECTIONS = {'down': (0.0, 1.0), 'up': (0.0, -1.0),
              'left': (-1.0, 0.0), 'right': (1.0, 0.0)}

_IMG_EXTS = {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'}
_CLIP_EXTS = {'.gif', '.webp', '.mp4', '.avi', '.mov', '.mkv', '.flv',
              '.wmv', '.mpg', '.mpeg', '.m4v', '.webm'}

_MAX_SRC_W = 640        # частицы мелкие, исходник крупнее не нужен
_FREEZE_SAMPLES = 12    # стоп-кадров из клипа в режиме freeze
_SIZE_QUANT = 0.005     # шаг кеша по высоте спрайта, доля высоты кадра
_ROT_STEP = 15.0        # шаг кеша по углу, градусы
_CACHE_BYTES = 64 << 20  # потолок кеша готовых спрайтов
_NOMINAL_DT = 1.0 / 25.0
_MAX_DENSITY = 300


def decode_paths(raw) -> list:
    """Пути спрайтов из cfg: JSON-массив, готовый список или одиночная строка."""
    if isinstance(raw, (list, tuple)):
        return [str(p) for p in raw if p]
    text = str(raw or '').strip()
    if not text:
        return []
    if text.startswith('['):
        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            return []
        return [str(p) for p in data if p] if isinstance(data, list) else []
    return [text]


def encode_paths(paths) -> str:
    """Обратное к decode_paths - то, что кладётся в cfg."""
    return json.dumps([str(p) for p in paths if p], ensure_ascii=False)


# ── источники ──────────────────────────────────────────────────────────────


class _Keyer:
    """Хромакей одного источника. Автоключ считается по первому кадру и держится."""

    def __init__(self, mode='none', tolerance=30, softness=5, manual=None):
        self.mode = mode
        self.tolerance = int(tolerance)
        self.softness = int(softness)
        self.manual = manual
        self._auto = None

    def mask(self, rgb):
        """Маска 0..1, 1 = оставить пиксель. None, если ключ не применяется."""
        if self.mode == 'none':
            return None
        if self.mode == 'manual':
            ck = self.manual
        elif self.mode in ('dominant', 'secondary'):
            if self._auto is None:
                self._auto = ChromaKeyEffect.from_frame(
                    rgb, rank=0 if self.mode == 'dominant' else 1,
                    tolerance=self.tolerance, edge_softness=self.softness)
            ck = self._auto
        else:
            ck = None
        if ck is None:
            return None
        return ck.get_mask(rgb).astype(np.float32) * (1.0 / 255.0)


def _fit_width(img, max_w):
    h, w = img.shape[:2]
    if w <= max_w:
        return img
    nh = max(1, int(h * max_w / w))
    return cv2.resize(img, (max_w, nh), interpolation=cv2.INTER_AREA)


def _split_rgba(raw, keyer):
    """(rgb uint8 HxWx3, alpha float32 HxW 0..1) из произвольного массива."""
    if raw.ndim == 2:
        rgb = cv2.cvtColor(raw, cv2.COLOR_GRAY2RGB)
        alpha = None
    elif raw.shape[2] == 4:
        rgb = np.ascontiguousarray(raw[:, :, :3])
        alpha = raw[:, :, 3].astype(np.float32) * (1.0 / 255.0)
    else:
        rgb = np.ascontiguousarray(raw[:, :, :3])
        alpha = None
    m = keyer.mask(rgb)
    if m is not None:
        alpha = m if alpha is None else alpha * m
    if alpha is None:
        alpha = np.ones(rgb.shape[:2], np.float32)
    return rgb, alpha


class _StillSprite:
    """Неподвижный спрайт."""
    __slots__ = ('rgb', 'alpha')

    def __init__(self, rgb, alpha):
        self.rgb = rgb
        self.alpha = alpha

    def current(self, t):
        return self.rgb, self.alpha, 0

    def release(self):
        pass


class _ClipSprite:
    """Спрайт-клип: кадр по времени, разложенный кадр держится до смены индекса."""
    __slots__ = ('reader', 'keyer', '_idx', '_rgb', '_alpha')

    def __init__(self, reader, keyer):
        self.reader = reader
        self.keyer = keyer
        self._idx = -1
        self._rgb = None
        self._alpha = None

    def current(self, t):
        r = self.reader
        d = r.duration if r.duration > 0 else 1.0
        tt = float(t) % d
        idx = int(tt * (r.fps or 10.0))
        if idx != self._idx or self._rgb is None:
            raw = r.frame_at(tt)
            if raw is not None and raw.size:
                self._rgb, self._alpha = _split_rgba(raw, self.keyer)
                self._idx = idx
        return self._rgb, self._alpha, self._idx

    def release(self):
        self.reader.release()


def load_sprites(paths, *, anim='play', chroma_mode='none', chroma_tolerance=30,
                 chroma_softness=5, chroma_key=None, max_w=_MAX_SRC_W) -> list:
    """Спрайты из списка путей.

    В режиме freeze клип разворачивается в _FREEZE_SAMPLES стоп-кадров, и
    каждый становится самостоятельным спрайтом - одна гифка даёт набор
    непохожих частиц. В режиме play клип остаётся живым и проигрывается.
    """
    from PIL import Image as PILImage

    sprites: list = []
    for path in paths:
        if not path or not os.path.isfile(path):
            continue
        keyer = _Keyer(chroma_mode, chroma_tolerance, chroma_softness, chroma_key)
        ext = os.path.splitext(path)[1].lower()
        if ext in _IMG_EXTS:
            try:
                im = PILImage.open(path)
                has_alpha = (im.mode in ('RGBA', 'LA', 'PA')
                             or 'transparency' in im.info)
                raw = np.array(im.convert('RGBA' if has_alpha else 'RGB'))
            except Exception:
                continue
            sprites.append(_StillSprite(*_split_rgba(_fit_width(raw, max_w), keyer)))
            continue
        if ext not in _CLIP_EXTS:
            continue
        reader = ClipReader(path, max_w=max_w)
        if not reader.ok:
            continue
        if anim == 'freeze':
            n = max(1, min(_FREEZE_SAMPLES, reader.n_frames))
            for i in range(n):
                raw = reader.frame_at(reader.duration * (i + 0.5) / n)
                if raw is not None and raw.size:
                    sprites.append(_StillSprite(*_split_rgba(raw, keyer)))
            reader.release()
        else:
            sprites.append(_ClipSprite(reader, keyer))
    return sprites


def _composite_full(base, rgb, alpha3, opacity, blend):
    """Слой во весь кадр поверх `base`. `alpha3` - uint8 в трёх каналах.

    Целочисленный путь: на 1920x1080 вдвое быстрее того же выражения на
    float32-массивах, расхождение не превышает двух уровней яркости.
    Мелкие спрайты этим путём не идут - там выигрыш съедается накладными
    расходами на вызов, см. blit_rgba.
    """
    top = rgb
    if blend == 'screen':
        top = cv2.bitwise_not(cv2.multiply(cv2.bitwise_not(base),
                                           cv2.bitwise_not(rgb),
                                           scale=1.0 / 255.0))
    elif blend == 'multiply':
        top = cv2.multiply(base, rgb, scale=1.0 / 255.0)
    diff = cv2.subtract(top, base, dtype=cv2.CV_16S)
    diff = cv2.multiply(diff, alpha3, scale=opacity / 255.0, dtype=cv2.CV_16S)
    return cv2.add(base, diff, dtype=cv2.CV_8U)


def _rotate(rgb, alpha, deg):
    """Поворот спрайта вокруг центра с расширением холста под новые габариты."""
    h, w = alpha.shape[:2]
    m = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), deg, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw = max(2, int(h * sin + w * cos))
    nh = max(2, int(h * cos + w * sin))
    m[0, 2] += nw * 0.5 - w * 0.5
    m[1, 2] += nh * 0.5 - h * 0.5
    r = cv2.warpAffine(rgb, m, (nw, nh), flags=cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    a = cv2.warpAffine(alpha, m, (nw, nh), flags=cv2.INTER_LINEAR,
                       borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return r, a


# ── эффект ─────────────────────────────────────────────────────────────────


class SpriteFieldEffect(SegmentGatedEffect):
    """Частицы или плитка из пользовательских спрайтов поверх кадра."""

    trigger_types = list(SegmentType)

    def __init__(self, enabled=True, chance=1.0,
                 intensity_min=0.0, intensity_max=1.0,
                 sprites=None, motion='fall', density=60, speed=0.35,
                 direction='down', wind=0.0, sway=0.3, spin=0.0,
                 size_min=0.04, size_max=0.12, depth=0.6, life=0.4,
                 opacity=1.0, blend_mode='normal', reactivity=0.5, **kw):
        super().__init__(enabled=enabled, chance=chance,
                         intensity_min=intensity_min,
                         intensity_max=intensity_max, **kw)
        self.sprites = list(sprites or [])
        self.motion = motion if motion in MOTIONS else 'fall'
        self.density = max(1, min(_MAX_DENSITY, int(density)))
        self.speed = max(0.0, float(speed))
        self.direction = direction if direction in DIRECTIONS else 'down'
        self.wind = float(np.clip(wind, -1.0, 1.0))
        self.sway = max(0.0, float(sway))
        self.spin = max(0.0, float(spin))
        lo, hi = float(size_min), float(size_max)
        self.size_min, self.size_max = min(lo, hi), max(lo, hi)
        self.depth = float(np.clip(depth, 0.0, 1.0))
        self.life = max(0.05, float(life))
        self.opacity = float(np.clip(opacity, 0.0, 1.0))
        self.blend_mode = blend_mode
        # имя reactivity, а не react: build_chain безусловно пишет в
        # fx.react булев флаг проводки к seg.live для всех эффектов
        self.reactivity = float(np.clip(reactivity, 0.0, 1.0))

        self._wh = (0, 0)
        self._t = 0.0
        self._prev_ft = None
        self._n = 0
        self._p: dict = {}
        self._scaled: dict = {}
        self._scaled_bytes = 0
        self._tile = None
        self._tile_key = None
        self._tile_off = [0.0, 0.0]
        self._burst_head = 0
        self._burst_next = 0.0
        self._beat_was = False

    # ── время ──────────────────────────────────────────────────────────────
    def _advance(self) -> float:
        """Шаг времени из frame_time движка. Прыжок назад не двигает поле."""
        ft = float(getattr(self, 'frame_time', 0.0))
        prev = self._prev_ft
        self._prev_ft = ft
        if prev is None or ft == prev:
            dt = _NOMINAL_DT          # источник времени не подключён
        elif 0.0 < ft - prev <= 0.25:
            dt = ft - prev
        else:
            dt = 0.0
        self._t += dt
        return dt

    # ── состояние частиц ───────────────────────────────────────────────────
    def _spawn_all(self, w, h):
        n = self.density
        rnd = np.random.rand
        d = rnd(n).astype(np.float32)
        size = (self.size_min
                + (self.size_max - self.size_min) * rnd(n).astype(np.float32))
        size *= (1.0 - self.depth) + self.depth * (0.35 + 0.65 * d)
        ang = rnd(n).astype(np.float32) * (2.0 * np.pi)
        v = self.speed * h * ((1.0 - self.depth) + self.depth * (0.4 + 0.6 * d))
        self._n = n
        self._p = {
            'x': (rnd(n) * w).astype(np.float32),
            'y': (rnd(n) * h).astype(np.float32),
            'vx': (np.cos(ang) * v).astype(np.float32),
            'vy': (np.sin(ang) * v).astype(np.float32),
            'depth': d,
            'size': size,
            'phase': (rnd(n) * (2.0 * np.pi)).astype(np.float32),
            'rot': (rnd(n) * 360.0).astype(np.float32),
            'rotv': ((rnd(n) * 2.0 - 1.0) * 180.0).astype(np.float32),
            'src': np.random.randint(0, max(1, len(self.sprites)), n),
            'born': np.full(n, -1e9, np.float32),
        }
        self._burst_head = 0
        # размеры спрайтов заданы долей кадра, при смене разрешения кеш мимо
        self._scaled.clear()
        self._scaled_bytes = 0

    def _pad(self, h) -> float:
        return self.size_max * h * 1.5

    def _update_fall(self, dt, w, h, boost):
        p = self._p
        dx, dy = DIRECTIONS[self.direction]
        cx, cy = -dy, dx
        v = (self.speed * h * boost
             * ((1.0 - self.depth) + self.depth * (0.3 + 0.7 * p['depth'])))
        drift = self.wind * self.speed * h * boost * 0.6
        p['x'] += (dx * v + cx * drift) * dt
        p['y'] += (dy * v + cy * drift) * dt
        if self.spin:
            p['rot'] += p['rotv'] * self.spin * dt

        # ушедшие за край по оси падения возвращаются с противоположной
        # стороны в новой точке, снос по поперечной оси заворачивается
        pad = self._pad(h)
        main, cross = (p['y'], p['x']) if dy else (p['x'], p['y'])
        extent = h if dy else w
        cross_extent = w if dy else h
        ahead = main > extent + pad if (dy or dx) > 0 else main < -pad
        k = int(ahead.sum())
        if k:
            # возвращаем не в одну линию, а с разбросом по глубине за краем:
            # иначе все вышедшие разом заходят обратно одним фронтом
            back = (0.05 + 0.95 * np.random.rand(k).astype(np.float32)) * pad
            main[ahead] = -back if (dy or dx) > 0 else extent + back
            cross[ahead] = np.random.rand(k).astype(np.float32) * cross_extent
        span = cross_extent + 2.0 * pad
        np.mod(cross + pad, span, out=cross)
        cross -= pad

    def _update_drift(self, dt, w, h, boost):
        p = self._p
        if self.wind:
            a = self.wind * dt * 2.0
            ca, sa = math.cos(a), math.sin(a)
            vx, vy = p['vx'].copy(), p['vy']
            p['vx'] = (vx * ca - vy * sa).astype(np.float32)
            p['vy'] = (vx * sa + vy * ca).astype(np.float32)
        p['x'] += p['vx'] * boost * dt
        p['y'] += p['vy'] * boost * dt
        if self.spin:
            p['rot'] += p['rotv'] * self.spin * dt

        np.copyto(p['vx'], np.abs(p['vx']), where=p['x'] < 0.0)
        np.copyto(p['vx'], -np.abs(p['vx']), where=p['x'] > w)
        np.copyto(p['vy'], np.abs(p['vy']), where=p['y'] < 0.0)
        np.copyto(p['vy'], -np.abs(p['vy']), where=p['y'] > h)
        np.clip(p['x'], 0.0, w, out=p['x'])
        np.clip(p['y'], 0.0, h, out=p['y'])

    def _update_burst(self, seg, w, h, count):
        live = getattr(seg, 'live', None)
        if live is None:
            fire = True                      # без аудио пачки идут по таймеру
        else:
            beat = bool(getattr(live, 'beat', False))
            fire = (beat and not self._beat_was) or float(
                getattr(live, 'onset', 0.0)) > 0.6
            self._beat_was = beat
        if fire and self._t >= self._burst_next:
            self._burst_next = self._t + max(0.05, self.life * 0.35)
            self._spawn_burst(w, h, count)

    def _spawn_burst(self, w, h, count):
        p = self._p
        n = self._n
        count = max(1, min(int(count), n))
        idx = (self._burst_head + np.arange(count)) % n
        self._burst_head = int((self._burst_head + count) % n)
        p['x'][idx] = np.random.rand(count).astype(np.float32) * w
        p['y'][idx] = np.random.rand(count).astype(np.float32) * h
        p['rot'][idx] = np.random.rand(count).astype(np.float32) * 360.0
        p['src'][idx] = np.random.randint(0, max(1, len(self.sprites)), count)
        p['born'][idx] = self._t

    # ── спрайты ────────────────────────────────────────────────────────────
    def _sprite_at(self, src_idx, sh, rot, interp, step):
        """Готовый спрайт (rgb, alpha, dx, dy), dx/dy - смещение от центра.

        Кеш живёт между кадрами: за кадр меняется только угол, и то бакетами,
        так что после прогрева почти каждая частица попадает в готовое.
        Ключ не содержит кадр клипа - для анимированного источника запись
        просто пересчитывается на месте, и словарь не растёт.
        """
        rgb, alpha, sig = self.sprites[src_idx].current(self._t)
        if rgb is None:
            return None
        hb = max(2, (int(sh) // step) * step)
        rb = (round(rot / _ROT_STEP) * _ROT_STEP) % 360.0 if self.spin > 0.0 else 0.0
        key = (src_idx, hb, rb)
        hit = self._scaled.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1]

        h0, w0 = rgb.shape[:2]
        tw = max(2, int(round(hb * w0 / max(1, h0))))
        r = cv2.resize(rgb, (tw, hb), interpolation=interp)
        a = cv2.resize(alpha, (tw, hb), interpolation=interp)
        if rb:
            r, a = _rotate(r, a, rb)
        # прозрачные поля вокруг спрайта режем один раз здесь, а не смешиваем
        # их с фоном на каждой частице каждого кадра
        box = cv2.boundingRect((a > (1.0 / 255.0)).astype(np.uint8))
        fh, fw = a.shape[:2]
        if box[2] > 0 and box[3] > 0 and (box[2] < fw or box[3] < fh):
            x, y, bw, bh = box
            r = np.ascontiguousarray(r[y:y + bh, x:x + bw])
            a = np.ascontiguousarray(a[y:y + bh, x:x + bw])
        else:
            x = y = 0
        made = (r, a, x - fw * 0.5, y - fh * 0.5)

        if hit is not None:
            self._scaled_bytes -= hit[1][0].nbytes + hit[1][1].nbytes
        elif self._scaled_bytes > _CACHE_BYTES:
            self._scaled.clear()
            self._scaled_bytes = 0
        self._scaled_bytes += r.nbytes + a.nbytes
        self._scaled[key] = (sig, made)
        return made

    # ── плитка ─────────────────────────────────────────────────────────────
    def _tile_canvas(self, w, h, th):
        """Полотно (rgb, alpha uint8 в 3 канала) размером на плитку больше кадра.

        Альфа держится трёхканальной и целочисленной: именно в таком виде её
        ест целочисленный композит ниже.
        """
        cells_src = []
        for s in self.sprites:
            rgb, alpha, sig = s.current(self._t)
            if rgb is not None:
                cells_src.append((rgb, alpha, sig))
        if not cells_src:
            return None
        r0 = cells_src[0][0]
        tw = max(8, int(round(th * r0.shape[1] / max(1, r0.shape[0]))))
        key = (w, h, tw, th, tuple(c[2] for c in cells_src))
        if key == self._tile_key and self._tile is not None:
            return self._tile[0], self._tile[1], tw, th

        cells = []
        for rgb, alpha, _ in cells_src:
            a8 = cv2.resize(_ensure_uint8(alpha * 255.0), (tw, th),
                            interpolation=cv2.INTER_AREA)
            cells.append((cv2.resize(rgb, (tw, th), interpolation=cv2.INTER_AREA),
                          cv2.merge([a8, a8, a8])))
        cols = w // tw + 2
        rows = h // th + 2
        canvas = np.zeros((rows * th, cols * tw, 3), np.uint8)
        acc = np.zeros((rows * th, cols * tw, 3), np.uint8)
        for cy in range(rows):
            for cx in range(cols):
                crgb, ca = cells[(cx * 7 + cy * 13) % len(cells)]
                canvas[cy * th:(cy + 1) * th, cx * tw:(cx + 1) * tw] = crgb
                acc[cy * th:(cy + 1) * th, cx * tw:(cx + 1) * tw] = ca
        self._tile = (canvas, acc)
        self._tile_key = key
        return canvas, acc, tw, th

    def _apply_tile(self, frame, dt, boost):
        h, w = frame.shape[:2]
        th = max(8, min(h, int(h * self.size_max)))
        built = self._tile_canvas(w, h, th)
        if built is None:
            return frame
        rgb, alpha, tw, th = built
        dx, dy = DIRECTIONS[self.direction]
        v = self.speed * h * boost
        self._tile_off[0] = (self._tile_off[0]
                             + (dx * v + self.wind * v * 0.6) * dt) % tw
        self._tile_off[1] = (self._tile_off[1] + dy * v * dt) % th
        ox, oy = int(self._tile_off[0]), int(self._tile_off[1])
        return _composite_full(frame, rgb[oy:oy + h, ox:ox + w],
                               alpha[oy:oy + h, ox:ox + w],
                               self.opacity, self.blend_mode)

    # ── отрисовка ──────────────────────────────────────────────────────────
    def _draw(self, frame, n_draw, draft):
        p = self._p
        h, w = frame.shape[:2]
        out = frame.copy()
        interp = cv2.INTER_NEAREST if draft else cv2.INTER_LINEAR
        step = max(2, int(h * _SIZE_QUANT))
        n_src = len(self.sprites)
        burst = self.motion == 'burst'
        dx, dy = DIRECTIONS[self.direction]
        cx, cy = -dy, dx
        max_h = max(4, int(h * 0.6))

        for i in range(min(int(n_draw), self._n)):
            fade = scale = 1.0
            if burst:
                u = (self._t - float(p['born'][i])) / self.life
                if u < 0.0 or u >= 1.0:
                    continue
                scale = 0.55 + 0.55 * (1.0 - (1.0 - u) ** 3)
                fade = 1.0 - u * u
            sh = min(max_h, int(round(float(p['size'][i]) * h * scale)))
            if sh < 2:
                continue
            spr = self._sprite_at(int(p['src'][i]) % n_src, sh,
                                  float(p['rot'][i]), interp, step)
            if spr is None:
                continue
            rgb, alpha, offx, offy = spr
            px, py = float(p['x'][i]), float(p['y'][i])
            if self.sway and not burst:
                a = self._t * 2.2 + float(p['phase'][i])
                s = self.sway * sh * 0.9
                if self.motion == 'drift':
                    px += math.sin(a) * s
                    py += math.cos(a) * s
                else:
                    px += cx * math.sin(a) * s
                    py += cy * math.sin(a) * s
            op = self.opacity * fade
            if self.depth:
                op *= (1.0 - self.depth * 0.5) + self.depth * 0.5 * float(p['depth'][i])
            if op <= 0.002:
                continue
            blit_rgba(out, rgb, alpha, int(px + offx), int(py + offy),
                      opacity=op, blend=self.blend_mode)
        return out

    # ── вход ───────────────────────────────────────────────────────────────
    def _apply(self, frame, seg, draft):
        if not self.sprites:
            return frame
        h, w = frame.shape[:2]
        dt = self._advance()

        inten = self.scaled_intensity(seg)
        boost = float(np.clip(1.0 + self.reactivity * (inten * 2.0 - 0.5), 0.15, 3.0))
        vis = (1.0 - self.reactivity
               + self.reactivity * min(1.0, 0.35 + 1.3 * inten))
        n_draw = max(1, int(round(self.density * vis * (0.5 if draft else 1.0))))

        if self.motion == 'tile':
            return self._apply_tile(frame, dt, boost)

        if self._wh != (w, h) or not self._p:
            self._wh = (w, h)
            self._spawn_all(w, h)

        if self.motion == 'fall':
            self._update_fall(dt, w, h, boost)
        elif self.motion == 'drift':
            self._update_drift(dt, w, h, boost)
        else:
            self._update_burst(seg, w, h, n_draw)
        return self._draw(frame, n_draw, draft)

    def __del__(self):
        try:
            for s in self.sprites:
                s.release()
        except Exception:
            pass
