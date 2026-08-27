"""Тесты грейда по референсу (vpc/render/grade.py)."""
import numpy as np
import cv2
import pytest

from vpc.render import grade as G
from vpc.render.config import RenderConfig


@pytest.fixture
def photo():
    """Пара «кадр / референс»: гладкие картинки с разным балансом белого.

    Гладкие, а не шумные: у равномерного шума распределение яркости почти
    одинаковое в любом кадре, и перенос тона было бы нечем проверять.
    """
    def make(seed, tint):
        r = np.random.default_rng(seed)
        img = r.integers(40, 200, (180, 320, 3)).astype(np.float32)
        img = cv2.GaussianBlur(img, (21, 21), 0) * np.array(tint, np.float32)
        return np.clip(img, 0, 255).astype(np.uint8)
    return make(1, (1.0, 1.0, 1.0)), make(2, (1.3, 0.9, 0.7))


def _lab_mean(img):
    return cv2.cvtColor(img, cv2.COLOR_RGB2LAB).reshape(-1, 3).mean(axis=0)


# ── тождество и вырождение в текущее поведение ──────────────────────────────

def test_frame_matched_to_itself_is_unchanged(photo):
    """Кадр, приведённый к самому себе, обязан остаться собой.

    Единственное расхождение допустимо от округления при переходе RGB->Lab->RGB.
    """
    src, _ = photo
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(src)], 1.0, 1.0, 1.0)
    out = cm.apply(src, src, 0.0, 0.0)
    assert np.abs(out.astype(int) - src.astype(int)).max() <= 3


def test_zero_strength_is_identity(photo):
    src, ref = photo
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(ref)], 0.0, 0.0, 0.0)
    assert np.array_equal(cm.apply(src, src, 0.0, 0.0), src)


def test_disabled_builds_nothing():
    """Выключенная ступень не строится - кадр идёт по прежнему пути."""
    assert G.make_grade(RenderConfig({})) is None
    assert G.make_grade(RenderConfig({'grade_mode': 'off'})) is None


def test_all_sliders_zero_builds_nothing():
    """Режим включён, но все регуляторы в нуле: строить нечего."""
    rc = RenderConfig({'grade_mode': 'whole', 'grade_refs': ['x.png'],
                       'grade_palette': 0, 'grade_tone': 0, 'grade_light': 0})
    assert G.make_grade(rc) is None


def test_no_references_builds_nothing():
    rc = RenderConfig({'grade_mode': 'whole', 'grade_palette': 100})
    assert G.make_grade(rc) is None


# ── перенос действительно происходит ────────────────────────────────────────

def test_match_moves_towards_reference(photo):
    src, ref = photo
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(ref)], 1.0, 1.0, 0.0)
    out = cm.apply(src, src, 0.0, 0.0)
    before = np.abs(_lab_mean(src) - _lab_mean(ref)).sum()
    after = np.abs(_lab_mean(out) - _lab_mean(ref)).sum()
    assert after < before * 0.35


def test_partial_strength_lands_between(photo):
    """Половина силы должна давать промежуточный результат, а не полный."""
    src, ref = photo
    look = G.look_from_frame(ref)
    full = G.ColorMatch(G.MODE_WHOLE, [look], 1.0, 0.0, 0.0).apply(src, src, 0, 0)
    half = G.ColorMatch(G.MODE_WHOLE, [look], 0.5, 0.0, 0.0).apply(src, src, 0, 0)
    d_full = np.abs(_lab_mean(full) - _lab_mean(src)).sum()
    d_half = np.abs(_lab_mean(half) - _lab_mean(src)).sum()
    assert 0.0 < d_half < d_full


def test_palette_leaves_luma_alone(photo):
    """Palette работает по a и b: яркость - забота Tone, не его."""
    src, ref = photo
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(ref)], 1.0, 0.0, 0.0)
    out = cm.apply(src, src, 0.0, 0.0)
    l_src = cv2.cvtColor(src, cv2.COLOR_RGB2LAB)[:, :, 0].mean()
    l_out = cv2.cvtColor(out, cv2.COLOR_RGB2LAB)[:, :, 0].mean()
    assert abs(float(l_out) - float(l_src)) < 2.0


# ── усреднение по статистикам ───────────────────────────────────────────────

def test_average_of_one_is_itself(photo):
    look = G.look_from_frame(photo[0])
    assert G.average_looks([look]) is look


def test_average_of_identical_is_identical(photo):
    look = G.look_from_frame(photo[0])
    avg = G.average_looks([look, look])
    assert np.allclose(avg.l_curve, look.l_curve)
    assert np.allclose(avg.ab_mean, look.ab_mean)


def test_average_preserves_contrast(photo):
    """Среднее двух контрастных референсов не должно становиться вялым.

    Ради этого кривые усредняются по квантилям, а не по гистограммам: сумма
    гистограмм размыла бы оба распределения в общую середину.
    """
    dark = np.clip(np.linspace(0, 90, 64).astype(np.uint8)[None, :, None]
                   * np.ones((36, 1, 3), np.uint8), 0, 255).astype(np.uint8)
    bright = np.clip(np.linspace(160, 255, 64).astype(np.uint8)[None, :, None]
                     * np.ones((36, 1, 3), np.uint8), 0, 255).astype(np.uint8)
    a, b = G.look_from_frame(dark), G.look_from_frame(bright)
    mix = G.average_looks([a, b])
    assert mix.l_curve.std() >= min(a.l_curve.std(), b.l_curve.std()) - 0.5
    # и середина лежит между исходными, а не сваливается к одному краю
    assert a.l_curve.mean() < mix.l_curve.mean() < b.l_curve.mean()


def test_average_is_not_pixel_average(photo):
    """Проверка на главную ловушку: усреднение пикселей дало бы серое."""
    red = np.zeros((36, 64, 3), np.uint8); red[:, :, 0] = 220
    blue = np.zeros((36, 64, 3), np.uint8); blue[:, :, 2] = 220
    mix = G.average_looks([G.look_from_frame(red), G.look_from_frame(blue)])
    grey = G.look_from_frame(np.full((36, 64, 3), 110, np.uint8))
    assert not np.allclose(mix.ab_mean, grey.ab_mean, atol=4.0)


# ── очередь вдоль таймлайна ─────────────────────────────────────────────────

def test_along_walks_the_queue(photo):
    a, b = (G.look_from_frame(x) for x in photo)
    cm = G.ColorMatch(G.MODE_ALONG, [a, b], 1.0, 1.0, 0.0)
    assert np.allclose(cm.look_at(0.0).l_curve, a.l_curve)
    assert np.allclose(cm.look_at(1.0).l_curve, b.l_curve)
    assert np.allclose(cm.look_at(0.5).l_curve, (a.l_curve + b.l_curve) / 2,
                       atol=1e-4)


def test_whole_ignores_position(photo):
    a, b = (G.look_from_frame(x) for x in photo)
    cm = G.ColorMatch(G.MODE_WHOLE, [a, b], 1.0, 1.0, 0.0)
    assert np.allclose(cm.look_at(0.0).l_curve, cm.look_at(1.0).l_curve)


def test_along_with_single_reference_is_constant(photo):
    a = G.look_from_frame(photo[0])
    cm = G.ColorMatch(G.MODE_ALONG, [a], 1.0, 1.0, 0.0)
    assert np.allclose(cm.look_at(0.0).l_curve, cm.look_at(0.9).l_curve)


def test_position_outside_range_is_clamped(photo):
    a, b = (G.look_from_frame(x) for x in photo)
    cm = G.ColorMatch(G.MODE_ALONG, [a, b], 1.0, 1.0, 0.0)
    assert np.allclose(cm.look_at(-5.0).l_curve, a.l_curve)
    assert np.allclose(cm.look_at(9.0).l_curve, b.l_curve)


# ── вырожденные входы ───────────────────────────────────────────────────────

@pytest.mark.parametrize('fill', [0, 128, 255])
def test_flat_frame_does_not_explode(photo, fill):
    """Плоская заливка: разброс канала ноль, делить на него нельзя."""
    _, ref = photo
    flat = np.full((90, 160, 3), fill, np.uint8)
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(ref)], 1.0, 1.0, 1.0)
    out = cm.apply(flat, flat, 0.0, 0.0)
    assert out.dtype == np.uint8
    assert out.shape == flat.shape
    assert np.isfinite(out.astype(float)).all()


def test_flat_reference_does_not_explode(photo):
    src, _ = photo
    flat = np.full((90, 160, 3), 200, np.uint8)
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(flat)], 1.0, 1.0, 1.0)
    out = cm.apply(src, src, 0.0, 0.0)
    assert out.dtype == np.uint8 and np.isfinite(out.astype(float)).all()


def test_segment_cache_follows_frame_size(photo):
    """Смена разрешения внутри жизни объекта не должна ронять карту света."""
    src, ref = photo
    cm = G.ColorMatch(G.MODE_WHOLE, [G.look_from_frame(ref)], 1.0, 1.0, 1.0)
    cm.apply(src, src, 0.0, 0.0)
    small = cv2.resize(src, (160, 90))
    out = cm.apply(small, small, 0.0, 0.0)
    assert out.shape == small.shape


# ── конфиг ──────────────────────────────────────────────────────────────────

def test_amount_scales_to_unit():
    rc = RenderConfig({'grade_palette': 50, 'grade_tone': 100, 'grade_light': 0})
    assert rc.grade_palette == pytest.approx(0.5)
    assert rc.grade_tone == pytest.approx(1.0)
    assert rc.grade_light == pytest.approx(0.0)


def test_amount_is_clamped_and_survives_garbage():
    rc = RenderConfig({'grade_palette': 500, 'grade_tone': -20,
                       'grade_light': 'nonsense'})
    assert rc.grade_palette == pytest.approx(1.0)
    assert rc.grade_tone == pytest.approx(0.0)
    assert rc.grade_light == pytest.approx(0.0)


def test_refs_accepts_single_string():
    assert RenderConfig({'grade_refs': 'a.png'}).grade_refs == ['a.png']


def test_missing_reference_file_is_ignored(tmp_path):
    assert G.load_looks(str(tmp_path / 'nope.png')) == []
