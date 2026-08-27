"""Всплывающая подсказка при наведении."""
from __future__ import annotations

import tkinter as tk

from .theme import C_BLACK, FONT


class Tooltip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind('<Enter>', self._enter)
        widget.bind('<Leave>', self._leave)

    def _enter(self, e):
        if self.tip or not self.text:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f'+{e.x_root + 14}+{e.y_root + 8}')
        tk.Label(self.tip, text=self.text, bg='#FFFFCC', fg=C_BLACK,
                 font=(FONT, 9), bd=1, relief='solid',
                 padx=4, pady=2, wraplength=420, justify='left').pack()

    def _leave(self, e):
        if self.tip:
            self.tip.destroy()
            self.tip = None
