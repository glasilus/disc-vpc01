"""Поле спрайтов: движение, респавн, альфа, режимы Motion, проводка в реестре."""
from __future__ import annotations

import json

import numpy as np
import pytest

from vpc.analyzer import Segment, SegmentType
from vpc.effects.sprite_field import (
    DIRECTIONS, MOTIONS, SpriteFieldEffect, _StillSprite,
    decode_paths, encode_paths,
)


def _seg(intensity: float = 0.7, live=None) -> Segment:
    return Segment(0.0, 1.0, 1.0, SegmentType.SUSTAIN, intensity, 0.3, 0.1, 0.05, live)


def _frame(h: int = 180, w: int = 320, fill: int = 0) -> np.ndarray:
    return np.full((h, w, 3), fill, dtype=np.uint8)


def _sprite(color=(255, 0, 0), size=16, alpha=1.0) -> _StillSprite:
    rgb = np.zeros((size, size, 3), np.uint8)
    rgb[:, :] = color
    return _StillSprite(rgb, np.full((size, size), float(alpha), np.float32))


def _fx(**kw) -> SpriteFieldEffect:
    kw.setdefault('sprites', [_sprite()])
    kw.setdefault('reactivity', 0.0)
    kw.setdefault('intensity_min', 0.6)
    kw.setdefault('intensity_max', 0.6)
    return SpriteFieldEffect(enabled=True, chance=1.0, **kw)


def _run(fx, frames=1, dt=1 / 25.0, seg=None, src=None, draft=False):
    """Прогоняет N кадров, двигая frame_time как это делает движок."""
    out = src if src is not None else _frame()
    seg = seg or _seg()
    for i in range(frames):
        fx.frame_time = i * dt
        out = fx.apply(out if src is None else src, seg, draft)
    return out


# ── кодек списка путей ─────────────────────────────────────────────────────


@pytest.mark.parametrize('raw,expected', [
    ('', []),
    (None, []),
    ('[]', []),
    ('C:/a.png', ['C:/a.png']),
    (['a.png', 'b.gif'], ['a.png', 'b.gif']),
    ('["a.png", "b.gif"]', ['a.png', 'b.gif']),
    ('[not json', []),
])
def test_decode_paths(raw, expected):
    assert decode_paths(raw) == expected


def test_encode_paths_roundtrip():
    paths = ['D:/фото/снег.png', 'D:/clips/rain.gif']
    assert decode_paths(encode_paths(paths)) == paths
    assert json.loads(encode_paths(paths)) == paths


# ── общий контракт ─────────────────────────────────────────────────────────


@pytest.mark.parametrize('motion', MOTIONS)
def test_preserves_shape_and_dtype(motion):
    fx = _fx(motion=motion)
    src = _frame()
    out = _run(fx, frames=3, src=src)
    assert out.shape == src.shape
    assert out.dtype == np.uint8


@pytest.mark.parametrize('motion', MOTIONS)
def test_draws_something(motion):
    fx = _fx(motion=motion, density=40)
    out = _run(fx, frames=3, src=_frame())
    assert out.any(), f'{motion} ничего не нарисовал'


@pytest.mark.parametrize('motion', MOTIONS)
def test_no_sprites_is_passthrough(motion):
    fx = _fx(motion=motion, sprites=[])
    src = _frame(fill=40)
    out = _run(fx, frames=3, src=src)
    assert np.array_equal(out, src)


def test_zero_opacity_leaves_frame_untouched():
    src = _frame(fill=40)
    out = _run(_fx(opacity=0.0, density=50), frames=2, src=src)
    assert np.array_equal(out, src)


# ── падение ────────────────────────────────────────────────────────────────


def test_fall_moves_particles_down():
    fx = _fx(motion='fall', speed=0.5, sway=0.0, density=30)
    fx.frame_time = 0.0
    fx.apply(_frame(), _seg(), False)
    before = fx._p['y'].copy()
    fx.frame_time = 1 / 25.0
    fx.apply(_frame(), _seg(), False)
    assert (fx._p['y'] > before).all()


@pytest.mark.parametrize('direction,axis,sign', [
    ('down', 'y', 1), ('up', 'y', -1), ('right', 'x', 1), ('left', 'x', -1),
])
def test_fall_direction(direction, axis, sign):
    fx = _fx(motion='fall', direction=direction, speed=0.5, sway=0.0,
             wind=0.0, density=20)
    fx.frame_time = 0.0
    fx.apply(_frame(), _seg(), False)
    before = fx._p[axis].copy()
    fx.frame_time = 1 / 25.0
    fx.apply(_frame(), _seg(), False)
    delta = (fx._p[axis] - before) * sign
    assert (delta > 0).all()


def test_fall_respawns_on_opposite_edge():
    """Частица, ушедшая за нижний край, возвращается сверху, а не пропадает."""
    fx = _fx(motion='fall', speed=0.5, sway=0.0, density=20)
    h = 180
    fx.frame_time = 0.0
    fx.apply(_frame(h=h), _seg(), False)
    fx._p['y'][:] = h + fx._pad(h) + 5.0
    fx.frame_time = 1 / 25.0
    fx.apply(_frame(h=h), _seg(), False)
    assert (fx._p['y'] < 0.0).all()
    assert fx._n == fx.density


def test_fall_particles_stay_in_bounds_with_wind():
    fx = _fx(motion='fall', speed=0.4, wind=1.0, density=40)
    h, w = 180, 320
    _run(fx, frames=30, src=_frame(h=h, w=w))
    pad = fx._pad(h)
    assert (fx._p['x'] >= -pad - 1).all() and (fx._p['x'] <= w + pad + 1).all()


# ── свободный полёт ────────────────────────────────────────────────────────


def test_drift_bounces_off_edges():
    fx = _fx(motion='drift', speed=0.6, density=30)
    h, w = 180, 320
    _run(fx, frames=60, src=_frame(h=h, w=w))
    assert (fx._p['x'] >= 0).all() and (fx._p['x'] <= w).all()
    assert (fx._p['y'] >= 0).all() and (fx._p['y'] <= h).all()


# ── вспышки ────────────────────────────────────────────────────────────────


def test_burst_fades_out_after_life():
    fx = _fx(motion='burst', life=0.2, density=30)
    fx.frame_time = 0.0
    lit = fx.apply(_frame(), _seg(), False)
    assert lit.any()
    # прыгаем за пределы жизни пачки, новые вспышки не даём
    fx._t += 10.0
    fx._burst_next = fx._t + 100.0
    fx.frame_time = 1 / 25.0
    assert not fx._draw(_frame(), fx.density, False).any()


def test_burst_fires_on_beat():
    class _Live:
        bass = mid = high = 0.5
        onset = 0.0

        def __init__(self, beat):
            self.beat = beat

    fx = _fx(motion='burst', life=1.0, density=10)
    quiet = _seg(live=_Live(False))
    fx.frame_time = 0.0
    fx.apply(_frame(), quiet, False)
    fired = int((fx._p['born'] > -1e8).sum())
    assert fired == 0, 'без бита пачка не должна вылетать'

    fx.frame_time = 1 / 25.0
    fx.apply(_frame(), _seg(live=_Live(True)), False)
    assert int((fx._p['born'] > -1e8).sum()) > 0


# ── плитка ─────────────────────────────────────────────────────────────────


def test_tile_covers_whole_frame():
    fx = _fx(motion='tile', size_max=0.2, opacity=1.0)
    out = _run(fx, frames=1, src=_frame(fill=0))
    assert (out[:, :, 0] == 255).all()


def test_tile_scrolls():
    fx = _fx(motion='tile', speed=0.5, size_max=0.2)
    fx.frame_time = 0.0
    fx.apply(_frame(), _seg(), False)
    before = fx._tile_off[1]
    fx.frame_time = 1 / 25.0
    fx.apply(_frame(), _seg(), False)
    assert fx._tile_off[1] > before


def test_tile_canvas_cached_for_still_sprites():
    fx = _fx(motion='tile', size_max=0.2)
    _run(fx, frames=1)
    first = fx._tile
    _run(fx, frames=1)
    assert fx._tile is first, 'полотно неподвижных спрайтов не должно пересобираться'


# ── прозрачность и наложение ───────────────────────────────────────────────


def test_alpha_zero_sprite_leaves_frame_untouched():
    fx = _fx(sprites=[_sprite(alpha=0.0)], density=60, motion='fall')
    src = _frame(fill=40)
    out = _run(fx, frames=3, src=src)
    assert np.array_equal(out, src)


def test_screen_blend_only_brightens():
    fx = _fx(motion='tile', blend_mode='screen', size_max=0.2,
             sprites=[_sprite(color=(60, 60, 60))])
    src = _frame(fill=100)
    out = _run(fx, frames=1, src=src)
    assert (out >= src).all() and out.max() > src.max()


def test_multiply_blend_only_darkens():
    fx = _fx(motion='tile', blend_mode='multiply', size_max=0.2,
             sprites=[_sprite(color=(60, 60, 60))])
    src = _frame(fill=200)
    out = _run(fx, frames=1, src=src)
    assert (out <= src).all() and out.min() < src.min()


# ── реактивность и draft ───────────────────────────────────────────────────


def test_react_scales_visible_count():
    hot = _fx(motion='fall', reactivity=1.0, density=100,
              intensity_min=0.9, intensity_max=0.9)
    cold = _fx(motion='fall', reactivity=1.0, density=100,
               intensity_min=0.0, intensity_max=0.0)
    n_hot = _run(hot, frames=2, src=_frame()).astype(bool).sum()
    n_cold = _run(cold, frames=2, src=_frame()).astype(bool).sum()
    assert n_hot > n_cold


def test_draft_thins_the_field():
    src = _frame()
    full = _run(_fx(motion='fall', density=120), frames=2, src=src, draft=False)
    fast = _run(_fx(motion='fall', density=120), frames=2, src=src, draft=True)
    assert fast.astype(bool).sum() < full.astype(bool).sum()


# ── время ──────────────────────────────────────────────────────────────────


def test_backward_seek_does_not_move_field():
    fx = _fx(motion='fall', speed=0.5, sway=0.0)
    fx.frame_time = 5.0
    fx.apply(_frame(), _seg(), False)
    before = fx._p['y'].copy()
    fx.frame_time = 0.0            # перемотка назад
    fx.apply(_frame(), _seg(), False)
    assert np.array_equal(fx._p['y'], before)


def test_resize_respawns_field():
    fx = _fx(motion='fall')
    _run(fx, frames=1, src=_frame(h=180, w=320))
    assert fx._wh == (320, 180)
    _run(fx, frames=1, src=_frame(h=90, w=160))
    assert fx._wh == (160, 90)
    assert (fx._p['y'] <= 90 + fx._pad(90)).all()


# ── реестр ─────────────────────────────────────────────────────────────────


def test_registry_wiring():
    from vpc.registry import build_chain, default_cfg, find_spec

    spec = find_spec('sprite_field')
    assert spec is not None and spec.group == 'OVERLAYS'

    cfg = default_cfg()
    for key in spec.all_keys():
        assert key in cfg, f'{key} отсутствует в default_cfg'

    cfg['fx_sfield'] = True
    cfg['fx_sfield_motion'] = 'drift'
    chain = build_chain(cfg)
    built = [fx for fx in chain if isinstance(fx, SpriteFieldEffect)]
    assert len(built) == 1
    assert built[0].motion == 'drift'
    assert built[0].sprites == [], 'без выбранных файлов спрайтов быть не должно'


def test_build_chain_keeps_reactivity():
    """build_chain безусловно пишет в fx.react булев флаг проводки к seg.live,
    поэтому сила аудиореактивности обязана жить под другим именем - иначе
    ползунок молча обнуляется на пути через реестр."""
    from vpc.registry import build_chain, default_cfg

    cfg = default_cfg()
    cfg['fx_sfield'] = True
    cfg['fx_sfield_reactivity'] = 0.8
    fx = next(f for f in build_chain(cfg) if isinstance(f, SpriteFieldEffect))
    assert fx.reactivity == pytest.approx(0.8)


def test_registry_defaults_match_class():
    from vpc.registry import default_cfg, find_spec

    cfg = default_cfg()
    spec = find_spec('sprite_field')
    fx = spec.cls(**{**spec.build_kwargs(cfg), 'enabled': True, 'chance': 1.0})
    assert fx.motion in MOTIONS
    assert fx.direction in DIRECTIONS
    assert 0.0 <= fx.opacity <= 1.0
    assert fx.size_min <= fx.size_max
