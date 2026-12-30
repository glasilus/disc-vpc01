"""Редактор области применения эффектов, в духе дефрагментатора диска Win95.

Почему именно дефрагментатор: его интерфейс - это прямоугольная сетка ячеек с
легендой снизу и полосой кнопок. Редактор области ровно этим и является -
разметкой кадра по клеткам. Paint и Minesweeper уже взяты как референсы для
холста и субтитров, CD Player - для их транспорта, так что дефрагментатор ещё
и свободен.

Маска хранится картинкой в оттенках серого размером с сетку и лежит в пресете
как base64 PNG - тем же способом, что и холст Paint. Белое - эффекты видны,
чёрное - остаётся чистый кадр.
"""
from __future__ import annotations

from vpc.ui_fonts import UI_FONT
import base64
import tkinter as tk
from tkinter import filedialog, ttk

import cv2
import numpy as np

C_SILVER = '#C0C0C0'
C_DARK = '#808080'
C_WHITE = '#FFFFFF'
C_BLACK = '#000000'
C_TITLE = '#000080'

# Цвета ячеек взяты у дефрагментатора: синий - занятые блоки, белый - свободные.
CELL_ON = '#0000A8'      # эффекты здесь
CELL_OFF = '#FFFFFF'     # чистый кадр
CELL_GRID = '#808080'

GRID_SIZES = {'16 x 9': (16, 9), '32 x 18': (32, 18), '64 x 36': (64, 36)}


def encode_mask(mask: np.ndarray) -> str:
    """Маска (uint8, 0..255) -> base64 PNG для хранения в пресете."""
    ok, buf = cv2.imencode('.png', mask)
    return base64.b64encode(buf.tobytes()).decode() if ok else ''


def decode_mask(data: str):
    """base64 PNG -> маска uint8. None, если данных нет или они битые."""
    if not data:
        return None
    try:
        raw = np.frombuffer(base64.b64decode(data), np.uint8)
        img = cv2.imdecode(raw, cv2.IMREAD_GRAYSCALE)
        return img
    except Exception:
        return None


class GateRegionEditor(tk.Toplevel):
    """Окно разметки области. Возвращает результат через on_apply(base64)."""

    def __init__(self, parent, initial_data: str = '', on_apply=None,
                 aspect: float = 16 / 9):
        super().__init__(parent)
        self.title('FX Region Map / Разметка области')
        self.configure(bg=C_SILVER)
        self.transient(parent)
        self.resizable(False, False)
        self._on_apply = on_apply
        self._aspect = aspect if aspect and aspect > 0.1 else 16 / 9

        self._size_var = tk.StringVar(value='32 x 18')
        self._cols, self._rows = GRID_SIZES[self._size_var.get()]
        self._mask = np.zeros((self._rows, self._cols), np.uint8)

        loaded = decode_mask(initial_data)
        if loaded is not None and loaded.size:
            # Подгоняем существующую маску под текущую сетку - ближайшим
            # соседом, чтобы клетки не размывались в полутона.
            self._mask = cv2.resize(loaded, (self._cols, self._rows),
                                    interpolation=cv2.INTER_NEAREST)

        self._paint_val = 255      # чем красим: 255 рисует, 0 стирает
        self._build()
        self._redraw()

    # ── интерфейс ───────────────────────────────────────────────────────────
    def _build(self):
        top = tk.Frame(self, bg=C_SILVER); top.pack(fill='x', padx=8, pady=(8, 4))
        tk.Label(top, text='Grid', bg=C_SILVER, fg=C_BLACK,
                 font=(UI_FONT, 9)).pack(side='left')
        cb = ttk.Combobox(top, state='readonly', width=9, values=list(GRID_SIZES),
                          textvariable=self._size_var, font=(UI_FONT, 9))
        cb.pack(side='left', padx=(4, 12))
        cb.bind('<<ComboboxSelected>>', lambda e: self._change_grid())

        self._tool = tk.StringVar(value='draw')
        for label, val in (('Draw', 'draw'), ('Erase', 'erase')):
            ttk.Radiobutton(top, text=label, value=val, variable=self._tool,
                            style='W95.TRadiobutton').pack(side='left', padx=2)

        # Полотно сетки. Размер подбираем под пропорции источника, чтобы
        # разметка соответствовала тому, что реально в кадре.
        cw = 576
        chh = int(cw / self._aspect)
        self._cw, self._ch = cw, chh
        self._canvas = tk.Canvas(self, width=cw, height=chh, bg=C_WHITE,
                                 highlightthickness=2, relief='sunken', bd=2)
        self._canvas.pack(padx=8, pady=4)
        for seq in ('<Button-1>', '<B1-Motion>'):
            self._canvas.bind(seq, lambda e: self._paint(e, True))
        for seq in ('<Button-3>', '<B3-Motion>'):
            self._canvas.bind(seq, lambda e: self._paint(e, False))

        # Легенда - как в дефрагментаторе: квадратик и подпись.
        leg = tk.Frame(self, bg=C_SILVER); leg.pack(fill='x', padx=8, pady=(0, 4))
        for color, text in ((CELL_ON, 'effects here / эффекты здесь'),
                            (CELL_OFF, 'clean frame / чистый кадр')):
            box = tk.Frame(leg, bg=C_SILVER); box.pack(side='left', padx=(0, 14))
            tk.Frame(box, bg=color, width=12, height=12, bd=1,
                     relief='solid').pack(side='left', padx=(0, 4))
            tk.Label(box, text=text, bg=C_SILVER, fg=C_BLACK,
                     font=(UI_FONT, 8)).pack(side='left')

        bar = tk.Frame(self, bg=C_SILVER); bar.pack(fill='x', padx=8, pady=(0, 8))
        for text, cmd in (('Fill', self._fill), ('Invert', self._invert),
                          ('Clear', self._clear), ('Import Image...', self._import)):
            ttk.Button(bar, text=text, style='W95.TButton',
                       command=cmd).pack(side='left', padx=(0, 4))
        ttk.Button(bar, text='Cancel', style='W95.TButton',
                   command=self.destroy).pack(side='right')
        ttk.Button(bar, text='Apply', style='W95.TButton',
                   command=self._apply).pack(side='right', padx=(0, 4))

    # ── рисование ───────────────────────────────────────────────────────────
    def _cell_at(self, x, y):
        c = int(x / max(1, self._cw) * self._cols)
        r = int(y / max(1, self._ch) * self._rows)
        if 0 <= c < self._cols and 0 <= r < self._rows:
            return r, c
        return None

    def _paint(self, event, primary: bool):
        """ЛКМ красит выбранным инструментом, ПКМ всегда стирает."""
        pos = self._cell_at(event.x, event.y)
        if pos is None:
            return
        r, c = pos
        val = 255 if (primary and self._tool.get() == 'draw') else 0
        if self._mask[r, c] != val:
            self._mask[r, c] = val
            self._redraw_cell(r, c)

    def _redraw_cell(self, r, c):
        x0 = c * self._cw / self._cols
        y0 = r * self._ch / self._rows
        x1 = (c + 1) * self._cw / self._cols
        y1 = (r + 1) * self._ch / self._rows
        self._canvas.create_rectangle(
            x0, y0, x1, y1, outline=CELL_GRID,
            fill=CELL_ON if self._mask[r, c] else CELL_OFF)

    def _redraw(self):
        self._canvas.delete('all')
        for r in range(self._rows):
            for c in range(self._cols):
                self._redraw_cell(r, c)

    # ── действия ────────────────────────────────────────────────────────────
    def _change_grid(self):
        cols, rows = GRID_SIZES[self._size_var.get()]
        # Существующую разметку переносим на новую сетку, а не сбрасываем.
        self._mask = cv2.resize(self._mask, (cols, rows),
                                interpolation=cv2.INTER_NEAREST)
        self._cols, self._rows = cols, rows
        self._redraw()

    def _fill(self):
        self._mask[:] = 255
        self._redraw()

    def _clear(self):
        self._mask[:] = 0
        self._redraw()

    def _invert(self):
        self._mask = 255 - self._mask
        self._redraw()

    def _import(self):
        """Переводит картинку в клетки: усредняет по ячейкам и режет порогом.

        Именно усреднение, а не выборка одного пикселя - иначе мелкая деталь
        случайно попавшая в центр ячейки решала бы за всю ячейку.
        """
        path = filedialog.askopenfilename(
            parent=self,
            filetypes=[('Images', '*.png *.jpg *.jpeg *.bmp *.webp'), ('All', '*.*')])
        if not path:
            return
        try:
            raw = np.fromfile(path, np.uint8)      # ловит пути с кириллицей
            img = cv2.imdecode(raw, cv2.IMREAD_GRAYSCALE)
        except Exception:
            img = None
        if img is None or img.size == 0:
            return
        small = cv2.resize(img, (self._cols, self._rows),
                           interpolation=cv2.INTER_AREA)
        # Порог по Оцу: сам подбирает границу под конкретную картинку, так что
        # и светлые, и тёмные изображения переводятся осмысленно.
        _, binm = cv2.threshold(small, 0, 255,
                                cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        self._mask = binm.astype(np.uint8)
        self._redraw()

    def _apply(self):
        if self._on_apply is not None:
            self._on_apply(encode_mask(self._mask))
        self.destroy()
