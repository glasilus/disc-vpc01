"""Стартовые пресеты досеиваются в папку пользователя, ничего не затирая."""
import json
from pathlib import Path

import pytest

from vpc.preset_store import PresetStore, FORMAT_TAG, FORMAT_VERSION

ROOT = Path(__file__).resolve().parents[1]


def _write(folder: Path, name: str, cfg: dict, builtin=False):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{name}.json').write_text(json.dumps(
        {'format': FORMAT_TAG, 'version': FORMAT_VERSION,
         'name': name, 'builtin': builtin, 'config': cfg}), encoding='utf-8')


@pytest.fixture
def starters(tmp_path):
    src = tmp_path / 'starters'
    _write(src, 'Alpha', {'chaos_level': 0.1}, builtin=True)
    _write(src, 'Beta', {'chaos_level': 0.2}, builtin=True)
    return src


def test_fresh_folder_gets_all_starters(tmp_path, starters):
    st = PresetStore(tmp_path / 'presets')
    assert st.seed_starters(starters) == 2
    names = {e['name'] for e in st.load_all()}
    assert names == {'Alpha', 'Beta'}
    assert all(e['builtin'] for e in st.load_all())


def test_user_preset_with_same_name_is_not_overwritten(tmp_path, starters):
    folder = tmp_path / 'presets'
    _write(folder, 'Alpha', {'chaos_level': 0.99})
    st = PresetStore(folder)
    assert st.seed_starters(starters) == 1
    by_name = {e['name']: e for e in st.load_all()}
    assert by_name['Alpha']['config']['chaos_level'] == 0.99
    assert by_name['Alpha']['builtin'] is False


def test_deleted_starter_is_not_resurrected(tmp_path, starters):
    st = PresetStore(tmp_path / 'presets')
    st.seed_starters(starters)
    alpha = next(e for e in st.load_all() if e['name'] == 'Alpha')
    st.delete(alpha['path'])
    assert st.seed_starters(starters) == 0
    assert {e['name'] for e in st.load_all()} == {'Beta'}


def test_new_starter_in_later_version_is_added(tmp_path, starters):
    st = PresetStore(tmp_path / 'presets')
    st.seed_starters(starters)
    _write(starters, 'Gamma', {'chaos_level': 0.3}, builtin=True)
    assert st.seed_starters(starters) == 1
    assert 'Gamma' in {e['name'] for e in st.load_all()}


def test_missing_source_dir_is_harmless(tmp_path):
    st = PresetStore(tmp_path / 'presets')
    assert st.seed_starters(tmp_path / 'nope') == 0


@pytest.fixture
def app():
    tk = pytest.importorskip('tkinter')
    try:
        from vpc.gui import MainGUI
        gui = MainGUI()
    except tk.TclError:
        pytest.skip('no Tk display available')
    gui.withdraw()
    yield gui
    gui.destroy()


def _starter_files():
    files = sorted((ROOT / 'presets' / 'starters').glob('*.json'))
    assert files, 'no starter presets shipped'
    return files


def test_shipped_starters_have_no_personal_data():
    for f in _starter_files():
        d = json.loads(f.read_text(encoding='utf-8'))
        assert d.get('format') == FORMAT_TAG, f.name
        assert d.get('builtin') is True, f.name
        assert d['name'].strip() and d['name'] == f.stem, f.name
        cfg = d['config']
        for k in ('fx_subtitles_data', 'fx_paint_canvas_data', 'fx_sfield_files',
                  'fx_vlayer_path', 'video_paths', 'audio_path', 'output_path'):
            assert not cfg.get(k), (f.name, k)
        for k, v in cfg.items():
            if isinstance(v, str):
                assert not (len(v) > 2 and v[1] == ':'), (f.name, k, v)
        assert cfg.get('use_manual_bpm') is not True, f.name


def test_shipped_starters_apply_cleanly(app):
    """Каждый ключ стартового пресета известен GUI, и после применения он
    читается обратно тем же значением."""
    known = set(app.get_current_config().keys())
    for f in _starter_files():
        d = json.loads(f.read_text(encoding='utf-8'))
        cfg = d['config']
        unknown = set(cfg) - known
        assert not unknown, (f.name, sorted(unknown))
        app.apply_preset_config(cfg, d['name'])
        back = app.get_current_config()
        for k, v in cfg.items():
            if isinstance(v, float):
                assert abs(float(back[k]) - v) < 1e-6, (f.name, k, back[k], v)
            elif isinstance(v, dict):
                continue
            else:
                assert back[k] == v, (f.name, k, back[k], v)
