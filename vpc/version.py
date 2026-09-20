"""версия из файла VERSION в корне; тот же файл читает CMake для RT."""
from __future__ import annotations

import sys
from pathlib import Path


def _read() -> str:
    candidates = []
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        candidates.append(Path(meipass) / 'VERSION')
    candidates.append(Path(__file__).resolve().parents[1] / 'VERSION')
    for p in candidates:
        try:
            text = p.read_text(encoding='utf-8').strip()
        except OSError:
            continue
        if text:
            return text
    return '0.0.0-dev'


__version__ = _read()
