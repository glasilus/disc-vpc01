"""Построитель панелей из описаний vpc/ui/spec.py.

Подмешивается к MainGUI и пользуется его хелперами: _slider, _combo,
_row_with_help, _bind_visible, _section_label, _parent_bg.

Group рисуется в отдельный Frame, поэтому скрывается один виджет, а не
каждая вложенная строка по отдельности.
"""

from __future__ import annotations

import tkinter as tk

from tkinter import ttk
from typing import Any, List

from .theme import C_DARK_GRAY, C_TEXT, FONT
from .tooltip import Tooltip
from . import spec as S


class PanelBuilderMixin:
    """Рисует список описаний."""

    def build_rows(self, parent, rows) -> List[Any]:
        made = []
        for row in rows:
            w = self._build_row(parent, row)
            if w is not None:
                made.extend(w if isinstance(w, list) else [w])
        return made

    def _build_row(self, parent, row):
        handler = self._ROW_HANDLERS.get(type(row))
        if handler is None:
            raise TypeError('неизвестная строка панели: %r' % (row,))
        return handler(self, parent, row)

    # ── отдельные виды строк ────────────────────────────────────────────────
    def _row_section(self, parent, row: S.Section):
        return self._section_label(parent, row.title)

    def _row_note(self, parent, row: S.Note):
        lbl = tk.Label(parent, text=row.text, bg=self._parent_bg(parent),
                       fg=C_DARK_GRAY, font=(FONT, 8),
                       justify='left', anchor='w')
        lbl.pack(fill='x', padx=6, pady=(0, 4))
        return lbl

    def _row_spacer(self, parent, row: S.Spacer):
        f = tk.Frame(parent, bg=self._parent_bg(parent), height=row.height)
        f.pack(fill='x')
        return f

    def _row_slider(self, parent, row: S.Slider):
        hdr = self._row_with_help(parent, row.label, row.tip)
        return [hdr, self._slider(parent, row.key, row.lo, row.hi, indent=True)]

    def _row_combo(self, parent, row: S.Combo):
        hdr = self._row_with_help(parent, row.label, row.tip)
        return [hdr, self._combo(parent, row.key, list(row.values), indent=True)]

    def _row_check(self, parent, row: S.Check):
        bg = self._parent_bg(parent)
        wrap = tk.Frame(parent, bg=bg)
        wrap.pack(fill='x', padx=8, pady=2)
        cb = ttk.Checkbutton(wrap, text=row.label, variable=self.vars[row.key],
                             style='W95.TCheckbutton')
        cb.pack(anchor='w')
        self._attach_tip(cb, row.tip)
        return wrap

    def _row_entry(self, parent, row: S.Entry):
        bg = self._parent_bg(parent)
        wrap = tk.Frame(parent, bg=bg)
        wrap.pack(fill='x', padx=8, pady=2)
        tk.Label(wrap, text=row.label, bg=bg, fg=C_TEXT, width=14,
                 anchor='w', font=(FONT, 9)).pack(side='left')
        ent = ttk.Entry(wrap, textvariable=self.vars[row.key], width=row.width)
        ent.pack(side='left')
        self._attach_tip(ent, row.tip)
        return wrap

    def _row_button(self, parent, row: S.Button):
        bg = self._parent_bg(parent)
        wrap = tk.Frame(parent, bg=bg)
        wrap.pack(fill='x', padx=8, pady=2)
        btn = ttk.Button(wrap, text=row.label, width=row.width,
                         style='W95.TButton', command=row.command)
        btn.pack(side='left')
        self._attach_tip(btn, row.tip)
        return wrap

    def _row_row(self, parent, row: S.Row):
        """несколько элементов в одну строку, слева направо"""
        bg = self._parent_bg(parent)
        wrap = tk.Frame(parent, bg=bg)
        wrap.pack(fill='x', padx=8, pady=2)
        for item in row.items:
            if isinstance(item, S.Button):
                btn = ttk.Button(wrap, text=item.label, width=item.width,
                                 style='W95.TButton', command=item.command)
                btn.pack(side='left', padx=(0, 4))
                self._attach_tip(btn, item.tip)
            elif isinstance(item, S.Check):
                cb = ttk.Checkbutton(wrap, text=item.label,
                                     variable=self.vars[item.key],
                                     style='W95.TCheckbutton')
                cb.pack(side='left', padx=(0, 8))
                self._attach_tip(cb, item.tip)
            elif isinstance(item, S.Note):
                tk.Label(wrap, text=item.text, bg=bg, fg=C_DARK_GRAY,
                         font=(FONT, 8)).pack(side='left', padx=(0, 6))
            elif isinstance(item, S.Custom):
                item.builder(wrap)
            else:
                raise TypeError('в Row нельзя положить %r' % (item,))
        return wrap

    def _row_custom(self, parent, row: S.Custom):
        return row.builder(parent)

    def _row_group(self, parent, row: S.Group):
        bg = self._parent_bg(parent)
        holder = tk.Frame(parent, bg=bg)
        holder.pack(fill='x', padx=(16 if row.indent else 0), pady=0)
        self.build_rows(holder, row.rows)
        if row.visible_when is not None:
            watch = [self.vars[n] for n in row.watch if n in self.vars]
            self._bind_visible([holder], row.visible_when, watch)
        return holder

    # ── мелочи ──────────────────────────────────────────────────────────────
    def _attach_tip(self, widget, tip):
        if not tip:
            return
        Tooltip(widget, tip)

    _ROW_HANDLERS = {
        S.Section: _row_section,
        S.Note: _row_note,
        S.Spacer: _row_spacer,
        S.Slider: _row_slider,
        S.Combo: _row_combo,
        S.Check: _row_check,
        S.Entry: _row_entry,
        S.Button: _row_button,
        S.Row: _row_row,
        S.Custom: _row_custom,
        S.Group: _row_group,
    }
