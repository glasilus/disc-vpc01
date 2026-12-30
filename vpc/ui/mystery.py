"""Вкладка со скрытыми параметрами, оформление BSOD."""

from __future__ import annotations

from vpc.ui_fonts import MONO_FONT
import tkinter as tk

from ..mystery import MYSTERY_KNOBS, MYSTERY_ALWAYS_LABELS
from .theme import C_DARK_GRAY, C_SILVER


class MysteryPanelMixin:
    # ─── mystery panel ───
    def _build_mystery_panel(self, parent):
        for w in parent.winfo_children():
            w.destroy()
        wr = tk.Frame(parent, bg=C_SILVER)
        wr.pack(fill='both', expand=True, padx=4, pady=4)
        tk.Label(wr, text='[ UNKNOWN PARAMETERS - USE WITH CAUTION ]',
                 bg=C_SILVER, fg=C_DARK_GRAY,
                 font=(MONO_FONT, 8, 'italic')).pack(pady=(8, 6), padx=10, anchor='w')
        # Сопоставляем ручку → уникальную always-подпись: порядок в
        # MYSTERY_KNOBS остаётся источником истины для раскладки, а
        # always-имена живут рядом с флагами движка в vpc/mystery.py.
        always_label_by_key = dict(MYSTERY_ALWAYS_LABELS)
        for label, key in MYSTERY_KNOBS:
            self._row_with_help(wr, label, '?', mono=True)
            self._slider(wr, key, 0.0, 1.0)
            # `key` имеет вид `mystery_<KNOB>` - выводим имя ручки движка и
            # ищем её криптическую always-подпись. Если у ручки вдруг нет
            # подписи, молча пропускаем (не должно происходить - есть тесты).
            knob = key[len('mystery_'):]
            always_text = always_label_by_key.get(knob)
            if always_text is None:
                continue
            arow = tk.Frame(wr, bg=C_SILVER)
            arow.pack(fill='x', padx=(20, 8), pady=(0, 6))
            tk.Checkbutton(arow, text=always_text,
                           variable=self.vars[f'always_mystery_{knob}'],
                           bg=C_SILVER, fg='#3A3A60',
                           activebackground=C_SILVER,
                           selectcolor=C_SILVER,
                           font=(MONO_FONT, 8, 'bold'),
                           padx=0, pady=0, bd=0,
                           highlightthickness=0).pack(side='left')

