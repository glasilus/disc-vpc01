"""Профиль рендера - показывает, КАКОЙ эффект съедает время.

Usage (Windows):
    .venv\\Scripts\\python.exe tools\\profile_render.py --audio A.mp3 --video V.mp4
        [--preset presets/rt_x.json] [--mode draft|preview|full] [--duration SEC]
        [--seed AB12-CD34] [--top N]

Usage (Linux / macOS):
    .venv/bin/python tools/profile_render.py [...те же флаги...]

Зачем отдельный скрипт, а не замер внутри движка
------------------------------------------------
Профилирование нужно на время работ по ускорению, а код в движке остался бы
навсегда. Здесь мы вместо этого ПОДМЕНЯЕМ `BaseEffect.apply` снаружи: в самом
`vpc/` не появляется ни одной строчки ради замера, и утилита удаляется одним
файлом, когда станет не нужна.

Почему не cProfile: рендер идёт в фоновом потоке GUI, а cProfile по умолчанию
видит только главный поток. Здесь мы вызываем движок напрямую, так что этой
проблемы нет, но подмена всё равно удобнее - она сразу группирует время по
эффектам, а не по функциям, и знает про `_fx_id` из реестра.

Что делать с результатом: строка `(everything else)` - это всё, что НЕ эффекты
(декодирование источника, склейка, кодирование). Если она большая, узкое место
не в эффектах, и оптимизировать надо конвейер, а не фильтры.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Собранные замеры: имя эффекта -> [сумма секунд, число вызовов].
TOTALS: dict = {}
# Замеры ввода-вывода отдельно от эффектов: без этого всё, что не эффект,
# сваливается в один мешок, и непонятно, чинить декодер или кодировщик.
IO: dict = {}


def _install_io_probe():
    """Замеряет декодирование источника и запись в кодировщик.

    Декод: cv2.VideoCapture подменяется прокси - методы read/grab/set у неё
    нативные, патчить их на месте нельзя, а обёртка ловит все вызовы.
    Кодирование: очередь к ffmpeg ограничена (см. sink.open), поэтому write()
    блокируется, когда кодек не успевает - время в нём и есть backpressure.
    """
    import cv2
    from vpc.render import sink as sink_mod

    orig_vc = cv2.VideoCapture

    def _tick(key, t0):
        rec = IO.setdefault(key, [0.0, 0])
        rec[0] += time.perf_counter() - t0
        rec[1] += 1

    class TimedCapture:
        __slots__ = ('_c',)

        def __init__(self, *a, **kw):
            self._c = orig_vc(*a, **kw)

        def read(self, *a, **kw):
            t = time.perf_counter()
            try:
                return self._c.read(*a, **kw)
            finally:
                _tick('декод: read()', t)

        def grab(self, *a, **kw):
            t = time.perf_counter()
            try:
                return self._c.grab(*a, **kw)
            finally:
                _tick('декод: grab()', t)

        def set(self, *a, **kw):
            t = time.perf_counter()
            try:
                return self._c.set(*a, **kw)
            finally:
                # Перемотка отдельной строкой: на многих кодеках она заново
                # декодирует от ближайшего ключевого кадра и стоит дороже
                # обычного чтения. Если тут много - виноваты склейки.
                _tick('декод: перемотка set()', t)

        def __getattr__(self, name):
            return getattr(self._c, name)

    cv2.VideoCapture = TimedCapture

    orig_write = sink_mod.FFmpegSink.write

    def timed_write(self, frame_bytes):
        t = time.perf_counter()
        try:
            return orig_write(self, frame_bytes)
        finally:
            _tick('кодирование: очередь', t)

    sink_mod.FFmpegSink.write = timed_write


def _install_probe():
    """Оборачивает apply у всех эффектов и у mystery, ничего не меняя в vpc/."""
    from vpc.effects.base import BaseEffect
    from vpc.mystery import MysterySection

    def wrap(cls, label_of):
        orig = cls.apply

        def timed(self, frame, seg, draft):
            t = time.perf_counter()
            try:
                return orig(self, frame, seg, draft)
            finally:
                # Считаем и отфильтрованные кадры тоже: эффект, который часто
                # не срабатывает, всё равно платит за проверку триггеров, и
                # это честная часть его стоимости.
                name = label_of(self)
                rec = TOTALS.setdefault(name, [0.0, 0])
                rec[0] += time.perf_counter() - t
                rec[1] += 1

        cls.apply = timed

    # _fx_id проставляет build_chain - он стабильнее имени класса и совпадает
    # с тем, что видно в реестре и в пресетах.
    wrap(BaseEffect, lambda o: getattr(o, '_fx_id', type(o).__name__))
    wrap(MysterySection, lambda o: '(mystery)')


def _load_preset(path: str) -> dict:
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _base_config() -> dict:
    """Дефолты всех эффектов из реестра - основа, поверх которой ляжет пресет."""
    from vpc.registry import EFFECTS
    cfg: dict = {}
    for s in EFFECTS:
        if s.enable_key:
            cfg[s.enable_key] = s.enabled_default
        if s.chance_key:
            cfg[s.chance_key] = s.default_chance
        for p in s.params:
            cfg[p.key] = p.default
    # Ключи, которых нет в реестре, но которые движок ожидает.
    cfg.update(chaos_level=0.5, threshold=1.2, fps=24, crf=22,
               resolution='720p', resolution_mode='preset',
               scene_buffer_size=10, smart_scene_detect=False,
               mystery={}, mystery_always={})
    return cfg


def _report(elapsed: float, top: int) -> None:
    if not TOTALS:
        print('Замеров нет - ни один эффект не был включён.')
        return
    rows = sorted(TOTALS.items(), key=lambda kv: kv[1][0], reverse=True)
    fx_total = sum(v[0] for _, v in rows)
    share = (100.0 * fx_total / elapsed) if elapsed > 0 else 0.0

    print()
    print('=' * 72)
    print('Рендер: %.1fs   |   эффекты: %.1fs (%.0f%%)' % (elapsed, fx_total, share))
    print('=' * 72)
    print('%-26s %9s %7s %12s %8s' % ('эффект', 'секунд', 'доля', 'мс/вызов', 'вызовов'))
    print('-' * 72)
    for name, (secs, n) in rows[:top]:
        print('%-26s %9.2f %6.1f%% %12.2f %8d'
              % (name, secs, 100.0 * secs / fx_total if fx_total else 0,
                 1000.0 * secs / n if n else 0, n))
    io_rows = sorted(IO.items(), key=lambda kv: kv[1][0], reverse=True)
    io_total = sum(v[0] for _, v in io_rows)
    if io_rows:
        print('-' * 72)
        for name, (secs, n) in io_rows:
            print('%-26s %9.2f %6.1f%% %12.2f %8d'
                  % (name, secs, 100.0 * secs / elapsed if elapsed else 0,
                     1000.0 * secs / n if n else 0, n))
    rest = elapsed - fx_total - io_total
    if rest > 0.05:
        print('-' * 72)
        print('%-26s %9.2f %6.1f%%   <- анализ, детекция сцен, прочее'
              % ('(остальное)', rest,
                 100.0 * rest / elapsed if elapsed > 0 else 0))
    print('=' * 72)


def main() -> int:
    ap = argparse.ArgumentParser(description='Профиль рендера по эффектам.')
    ap.add_argument('--audio', required=True, help='аудиодорожка')
    ap.add_argument('--video', action='append', required=True,
                    help='исходное видео (можно повторять)')
    ap.add_argument('--preset', help='JSON пресета; без него - дефолты реестра')
    ap.add_argument('--mode', default='draft',
                    choices=['draft', 'preview', 'full'],
                    help='режим рендера (по умолчанию draft - быстрее всего)')
    ap.add_argument('--duration', type=float, default=None,
                    help='ограничить длительность, сек')
    ap.add_argument('--seed', default=None, help='зафиксировать сид рендера')
    ap.add_argument('--top', type=int, default=25, help='сколько строк показать')
    ap.add_argument('--out', default=None, help='куда писать видео')
    a = ap.parse_args()

    for p in [a.audio] + list(a.video):
        if not os.path.isfile(p):
            print('Нет файла: %s' % p, file=sys.stderr)
            return 2

    _install_probe()
    from vpc.render.engine import BreakcoreEngine
    from vpc.seed import parse as parse_seed

    cfg = _base_config()
    if a.preset:
        cfg.update(_load_preset(a.preset))
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '.profile_out.mp4')
    cfg.update(audio_path=a.audio, video_paths=list(a.video),
               output_path=out, render_mode=a.mode,
               render_seed=parse_seed(a.seed) if a.seed else None)

    print('Профилирую: mode=%s  video=%d  preset=%s'
          % (a.mode, len(a.video), a.preset or '(дефолты)'))
    engine = BreakcoreEngine(cfg, progress_callback=lambda *x, **k: None)
    t0 = time.perf_counter()
    ok = engine.run(render_mode=a.mode, max_output_duration=a.duration)
    elapsed = time.perf_counter() - t0

    _report(elapsed, a.top)
    if not ok:
        print('Рендер не завершился успешно.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
