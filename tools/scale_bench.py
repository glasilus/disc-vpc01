"""Ищет эффекты с плохой алгоритмической сложностью.

Гоняет КАЖДЫЙ эффект на двух разрешениях и смотрит, во сколько раз выросло
время по сравнению с ростом числа пикселей. Нормальный попиксельный эффект
растёт примерно линейно (коэффициент ~1.0). Заметно больше единицы означает,
что внутри есть работа, зависящая от размера кадра там, где не должна -
сортировка всех пикселей, цикл по строкам на Python, лишние проходы.

Usage:
    .venv\\Scripts\\python.exe tools\\scale_bench.py [--frames N] [--top N]

Это диагностика, а не бенчмарк качества: абсолютные числа зависят от машины,
смысл имеет КОЭФФИЦИЕНТ и относительная стоимость эффектов между собой.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import types

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SMALL = (270, 480)      # как draft
LARGE = (720, 1280)     # как full 720p
PIXEL_RATIO = (LARGE[0] * LARGE[1]) / (SMALL[0] * SMALL[1])


def _fake_live():
    """Заглушка аудио-сэмпла: визуализаторы без неё уходят в запасной путь."""
    return types.SimpleNamespace(
        bass=0.6, mid=0.5, high=0.4, level=0.55, beat=True,
        bins=np.linspace(0.2, 0.9, 16).astype(np.float32),
    )


def _make_seg(SegmentType, Segment):
    seg = Segment(t_start=0.0, t_end=0.5, duration=0.5,
                  type=SegmentType.IMPACT, intensity=0.7,
                  rms=0.4, flatness=0.3, rms_change=0.2)
    seg.live = _fake_live()
    return seg


def _frames(shape, n, rng):
    """Разные кадры: эффекты с историей на одинаковых кадрах ведут себя не так."""
    h, w = shape
    return [rng.randint(0, 256, (h, w, 3), dtype=np.uint8) for _ in range(n)]


def _time_effect(spec, shape, n_frames, seg, cfg_base) -> float | None:
    from vpc.registry import build_chain
    cfg = dict(cfg_base)
    cfg[spec.enable_key] = True
    if spec.chance_key:
        cfg[spec.chance_key] = 1.0
    # always-on, чтобы эффект точно сработал на каждом кадре, а не по триггеру
    cfg[spec.always_key] = True
    cfg[spec.always_int_key] = 0.7
    try:
        chain = build_chain(cfg)
    except Exception:
        return None
    fx = next((o for o in chain if getattr(o, '_fx_id', None) == spec.id), None)
    if fx is None:
        return None

    rng = np.random.RandomState(7)
    frames = _frames(shape, n_frames, rng)
    # Прогрев: у эффектов с историей первый кадр непоказателен.
    try:
        fx.frame_time = 0.0
        fx.apply(frames[0].copy(), seg, False)
    except Exception:
        return None

    t0 = time.perf_counter()
    for i, f in enumerate(frames):
        fx.frame_time = i / 24.0
        try:
            fx.apply(f, seg, False)
        except Exception:
            return None
    return (time.perf_counter() - t0) / n_frames * 1000.0     # мс/кадр


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--frames', type=int, default=6)
    ap.add_argument('--top', type=int, default=100)
    a = ap.parse_args()

    from vpc.registry import EFFECTS
    from vpc.analyzer import Segment, SegmentType

    cfg_base = {'chaos_level': 0.5}
    for s in EFFECTS:
        if s.enable_key:
            cfg_base[s.enable_key] = False
        if s.chance_key:
            cfg_base[s.chance_key] = s.default_chance
        for p in s.params:
            cfg_base[p.key] = p.default
    cfg_base.update(mystery={}, mystery_always={})

    seg = _make_seg(SegmentType, Segment)
    rows = []
    todo = [s for s in EFFECTS if s.cls and s.chain_kind == 'normal' and s.enable_key]
    for i, spec in enumerate(todo, 1):
        print('  [%2d/%d] %-22s' % (i, len(todo), spec.id), end='\r', flush=True)
        small = _time_effect(spec, SMALL, a.frames, seg, cfg_base)
        large = _time_effect(spec, LARGE, a.frames, seg, cfg_base)
        if small is None or large is None or small <= 0:
            continue
        # Коэффициент: во сколько раз время выросло относительно роста пикселей.
        # 1.0 = идеально линейно. 2.0 = вдвое хуже линейного.
        coeff = (large / small) / PIXEL_RATIO
        rows.append((spec.id, spec.group, small, large, coeff))
    print(' ' * 60, end='\r')

    rows.sort(key=lambda r: r[3], reverse=True)
    print()
    print('=' * 86)
    print('Стоимость эффектов. Пиксели выросли в %.1f раза (%dx%d -> %dx%d)'
          % (PIXEL_RATIO, SMALL[1], SMALL[0], LARGE[1], LARGE[0]))
    print('=' * 86)
    print('%-22s %-14s %10s %10s %9s  %s'
          % ('эффект', 'группа', 'draft мс', 'full мс', 'коэфф', 'вердикт'))
    print('-' * 86)
    for eid, grp, sm, lg, co in rows[:a.top]:
        if co >= 1.6:
            verdict = 'ХУЖЕ ЛИНЕЙНОГО'
        elif co >= 1.25:
            verdict = 'подозрительно'
        elif co <= 0.55:
            verdict = 'фикс. накладные'
        else:
            verdict = ''
        print('%-22s %-14s %10.2f %10.2f %9.2f  %s'
              % (eid, grp[:14], sm, lg, co, verdict))
    print('=' * 86)
    print('коэфф > 1.6  - внутри есть работа, растущая быстрее площади кадра')
    print('коэфф < 0.55 - стоимость почти не зависит от разрешения (тяжёлый старт)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
