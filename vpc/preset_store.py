"""Пресеты как отдельные файлы в папке, а не одна общая свалка.

Раньше все пресеты лежали в единственном `presets.json`. Работало, но
поделиться одним пресетом было нельзя: пришлось бы отдавать файл целиком со
всеми остальными, а получателю - вручную вклеивать кусок в свой.

Теперь один пресет - один файл. Его можно отправить, положить рядом, скинуть
в папку. Формат самоописательный:

    {"format": "disc-vpc-preset", "version": 1,
     "name": "...", "builtin": false, "config": {...}}

Поле `format` нужно ровно для того, чтобы отличить присланный пресет от любого
другого json, случайно оказавшегося в папке.

Совместимость со старым форматом
--------------------------------
Ничего не теряется и ничего не требуется от пользователя. При старте:

* старый `presets.json` рядом с папкой разбирается на отдельные файлы,
  а сам переименовывается в `presets.json.bak` - НЕ удаляется, чтобы даже
  ошибка разбора не стоила пользователю его работы;
* любой файл В папке, внутри которого лежит СПИСОК пресетов (то есть старый
  общий файл или чей-то экспорт пачкой), тоже разбирается на отдельные.

Поэтому «залил старый файл в папку» и «обновился на новую версию» - это один
и тот же путь кода, а не два.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

FORMAT_TAG = 'disc-vpc-preset'
FORMAT_VERSION = 1

# Символы, запрещённые в именах файлов на Windows, плюс управляющие.
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL',
             *(f'COM{i}' for i in range(1, 10)),
             *(f'LPT{i}' for i in range(1, 10))}


def safe_filename(name: str) -> str:
    """Имя пресета -> имя файла. Кириллица сохраняется, ломающее - вычищается.

    Имя внутри файла остаётся источником истины, файл - лишь удобная ручка,
    поэтому потери при вычистке некритичны.
    """
    n = unicodedata.normalize('NFC', str(name)).strip()
    n = _BAD_CHARS.sub('_', n).rstrip(' .')
    if not n:
        n = 'preset'
    if n.upper() in _RESERVED:
        n = '_' + n
    return n[:80]


class PresetStore:
    """Папка с пресетами. Одна запись - один файл."""

    def __init__(self, folder: Path, legacy_file: Path | None = None, log=None):
        self.folder = Path(folder)
        self.legacy_file = Path(legacy_file) if legacy_file else None
        self._log = log or (lambda *_: None)
        self.folder.mkdir(parents=True, exist_ok=True)

    # ── чтение ──────────────────────────────────────────────────────────────
    @staticmethod
    def _as_entries(data):
        """Разбирает содержимое json в список записей пресетов.

        Принимает и одиночный пресет, и список - список означает старый общий
        файл либо чей-то экспорт пачкой.
        """
        def one(d):
            if not isinstance(d, dict):
                return None
            cfg = d.get('config')
            if not isinstance(cfg, dict):
                return None
            return {'name': str(d.get('name') or 'unnamed'),
                    'builtin': bool(d.get('builtin', False)),
                    'config': cfg}

        if isinstance(data, list):
            return [e for e in (one(d) for d in data) if e]
        e = one(data)
        return [e] if e else []

    def _read(self, path: Path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return self._as_entries(json.load(f))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            self._log(f'Preset file unreadable, skipped: {path.name}')
            return []

    def _split_bundles(self) -> int:
        """Разбирает лежащие в папке пачки на отдельные файлы.

        Отдельным проходом ДО чтения: если разбирать по ходу, только что
        созданные файлы не попали бы в тот же список, и пользователь увидел бы
        их лишь после перезапуска.
        """
        # Сначала СНИМАЕМ все пачки с дороги, и только потом пишем отдельные
        # файлы. Иначе save() ищет пресет по имени, натыкается на саму пачку
        # (её первая запись носит то же имя) и перезаписывает её - остальные
        # пресеты из этой пачки после этого теряются.
        pending = []
        for path in sorted(self.folder.glob('*.json')):
            found = self._read(path)
            if len(found) < 2:
                continue
            self._log(f'Splitting bundle {path.name} into {len(found)} preset(s)')
            pending.extend(found)
            try:
                path.rename(path.with_suffix('.json.bak'))
            except OSError:
                pass
        for e in pending:
            self.save(e['name'], e['config'], builtin=e['builtin'])
        return len(pending)

    def load_all(self) -> list:
        """Все пресеты из папки. По пути разбирает то, что лежит пачкой."""
        self._migrate_legacy_file()
        self._split_bundles()
        entries = []
        for path in sorted(self.folder.glob('*.json')):
            found = self._read(path)
            if not found:
                continue
            e = found[0]
            e['path'] = path
            entries.append(e)
        entries.sort(key=lambda e: (not e['builtin'], e['name'].lower()))
        return entries

    # ── запись ──────────────────────────────────────────────────────────────
    def _free_path(self, name: str, allow: Path | None = None) -> Path:
        base = safe_filename(name)
        p = self.folder / f'{base}.json'
        i = 2
        while p.exists() and p != allow:
            p = self.folder / f'{base} ({i}).json'
            i += 1
        return p

    def find(self, name: str):
        """Путь к файлу пресета с таким именем, либо None.

        Файлы-пачки игнорируются намеренно: перезаписывать пачку одиночным
        пресетом означало бы потерять всё остальное, что в ней лежало.
        """
        low = str(name).strip().lower()
        for path in self.folder.glob('*.json'):
            found = self._read(path)
            if len(found) != 1:
                continue
            if found[0]['name'].strip().lower() == low:
                return path
        return None

    def save(self, name: str, config: dict, builtin: bool = False) -> Path:
        """Пишет пресет. Существующий с тем же ИМЕНЕМ перезаписывается."""
        existing = self.find(name)
        path = existing or self._free_path(name)
        payload = {'format': FORMAT_TAG, 'version': FORMAT_VERSION,
                   'name': name, 'builtin': builtin, 'config': config}
        tmp = path.with_suffix('.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        tmp.replace(path)          # атомарная замена: не бьём файл при сбое
        return path

    def delete(self, path) -> bool:
        try:
            Path(path).unlink()
            return True
        except OSError:
            return False

    def import_file(self, src) -> int:
        """Копирует присланный пресет (или пачку) в папку. Возвращает сколько взял."""
        found = self._read(Path(src))
        for e in found:
            self.save(e['name'], e['config'], builtin=False)
        return len(found)

    # ── стартовые пресеты ───────────────────────────────────────────────────
    SEED_MARKER = '.starters_seeded.json'

    def seed_starters(self, src_dir) -> int:
        """докладывает стартовые пресеты в папку пользователя; возвращает, сколько записано.

        одноимённый пользовательский не трогаем; однажды предложенный (и удалённый)
        не воскрешаем - предложенные имена лежат в маркере рядом с пресетами.
        """
        src = Path(src_dir)
        if not src.is_dir():
            return 0
        # старый общий файл разобрать до досева, иначе одноимённый
        # пользовательский лёг бы поверх стартового с флагом builtin
        self._migrate_legacy_file()
        self._split_bundles()
        marker = self.folder / self.SEED_MARKER
        offered: set = set()
        try:
            offered = set(json.loads(marker.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            pass
        seeded = 0
        for path in sorted(src.glob('*.json')):
            found = self._read(path)
            if len(found) != 1:
                continue
            e = found[0]
            key = e['name'].strip().lower()
            if key in offered:
                continue
            offered.add(key)
            if self.find(e['name']) is not None:
                continue
            self.save(e['name'], e['config'], builtin=True)
            seeded += 1
        try:
            marker.write_text(json.dumps(sorted(offered), ensure_ascii=False),
                              encoding='utf-8')
        except OSError:
            pass
        if seeded:
            self._log(f'Added {seeded} starter preset(s)')
        return seeded

    # ── миграция ────────────────────────────────────────────────────────────
    def _migrate_legacy_file(self) -> int:
        """Разбирает старый общий presets.json, если он ещё лежит рядом."""
        lf = self.legacy_file
        if lf is None or not lf.is_file():
            return 0
        found = self._read(lf)
        for e in found:
            self.save(e['name'], e['config'], builtin=e['builtin'])
        # Оригинал не удаляем - переименовываем. Даже если разбор оказался
        # неполным, работа пользователя остаётся на диске.
        try:
            lf.rename(lf.with_suffix('.json.bak'))
        except OSError:
            pass
        if found:
            self._log(f'Migrated {len(found)} preset(s) from presets.json into '
                      f'separate files (original kept as presets.json.bak)')
        return len(found)
