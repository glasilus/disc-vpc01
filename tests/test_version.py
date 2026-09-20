"""Единый источник версии: файл VERSION в корне, его читают и Python, и CMake."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_version_file_is_semver():
    text = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    assert re.fullmatch(r'\d+\.\d+\.\d+', text), text


def test_package_version_matches_file():
    from vpc.version import __version__
    assert __version__ == (ROOT / 'VERSION').read_text(encoding='utf-8').strip()


def test_readme_header_matches_version():
    from vpc.version import __version__
    for name in ('README.MD', 'README_RU.MD'):
        head = (ROOT / name).read_text(encoding='utf-8')[:2000]
        assert f'**Version:** {__version__}' in head or \
               f'**Версия:** {__version__}' in head, name
