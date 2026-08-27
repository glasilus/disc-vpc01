"""Слепок интерфейса: какие контролы есть, в какой вкладке, с какими значениями.

Сверка до и после правки раскладки: diff покажет пропавший или переехавший
контрол.

    python tools/ui_snapshot.py save before.json
    python tools/ui_snapshot.py diff before.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _walk(w, depth=0, out=None, path='root'):
    out = [] if out is None else out
    for i, ch in enumerate(w.winfo_children()):
        cls = ch.winfo_class()
        # Toplevel числится ребёнком своего мастера: всплывшая подсказка
        # попадала в обход и выглядела как новый виджет
        if cls == 'Toplevel':
            continue
        here = '%s/%s[%d]' % (path, cls, i)
        rec = {'path': here, 'class': cls, 'managed': bool(ch.winfo_manager())}
        try:
            txt = ch.cget('text')
            if txt:
                rec['text'] = str(txt)
        except Exception:
            pass
        try:
            vals = ch.cget('values')
            if vals:
                rec['values'] = [str(v) for v in vals]
        except Exception:
            pass
        out.append(rec)
        _walk(ch, depth + 1, out, here)
    return out


def snapshot():
    from vpc.gui import MainGUI
    app = MainGUI()
    app.deiconify()
    app.update()
    app.update_idletasks()

    # вкладки не переключаем: их фреймы построены сразу, а переключение
    # дёргает <Configure> у аккордеона и пересчёт скролла по кругу
    tabs = {key: _walk(frame) for key, frame in app._center_frames.items()}

    data = {
        'vars': {k: _safe(v) for k, v in app.vars.items()},
        'tabs': tabs,
        'tab_order': list(app._center_tab_btns),
        'widgets': len(_walk(app)),
    }
    app.destroy()
    return data


def _safe(var):
    try:
        return var.get()
    except Exception:
        return None


def _flatten(data):
    """Плоское множество ключей для сравнения: контролы и значения."""
    keys = set()
    for name, val in data['vars'].items():
        keys.add('var:%s=%r' % (name, val))
    for tab, items in data['tabs'].items():
        for it in items:
            if it.get('text') or it.get('values'):
                keys.add('ui:%s:%s:%s:%s' % (tab, it['class'], it.get('text', ''),
                                             ','.join(it.get('values', []))))
    return keys


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    mode, path = sys.argv[1], Path(sys.argv[2])
    if mode == 'save':
        path.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=1),
                        encoding='utf-8')
        print('saved %s' % path)
        return 0
    if mode == 'diff':
        old = json.loads(path.read_text(encoding='utf-8'))
        new = snapshot()
        a, b = _flatten(old), _flatten(new)
        gone, added = sorted(a - b), sorted(b - a)
        print('widgets: %d -> %d' % (old['widgets'], new['widgets']))
        print('tabs:    %s -> %s' % (old['tab_order'], new['tab_order']))
        for title, rows in (('ПРОПАЛО', gone), ('ПОЯВИЛОСЬ', added)):
            print('\n%s: %d' % (title, len(rows)))
            for r in rows[:60]:
                print('   ' + r)
            if len(rows) > 60:
                print('   ... ещё %d' % (len(rows) - 60))
        return 1 if gone else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
