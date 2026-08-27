"""FX REGION: область кадра, в которой видны эффекты."""

from __future__ import annotations

import os
import tkinter as tk

from tkinter import filedialog, ttk

from ..registry import bi
from .theme import C_DARK_GRAY


class FxRegionMixin:
    def _build_fx_region(self, body):
        """Ограничивает, ГДЕ в кадре видны эффекты.

        Не группа эффектов, а рамка поверх всей обработки: цвет заголовка
        отделяет её от групп фильтров.

        Порядок ровно такой, в каком принимаются решения: сначала ЧТО делаем
        (режим), потом ОТКУДА берётся область, и только затем настройки
        выбранного источника. Настройки невыбранных источников не гасятся, а
        ПРЯЧУТСЯ - серый неактивный контрол всё равно занимает место и
        заставляет разбираться, куда вообще жать.
        """
        bg = self._parent_bg(body)
        tk.Label(body,
                 text='Ограничивает область кадра, в которой видны эффекты.\n'
                      'Оверлеи, рисунок и субтитры ложатся поверх целиком.',
                 bg=bg, fg=C_DARK_GRAY, font=('MS Sans Serif', 8),
                 justify='left', anchor='w').pack(fill='x', padx=6, pady=(4, 6))

        # ── что делаем ──
        self._row_with_help(body, 'Apply Effects', bi(
            'everywhere = the whole frame, exactly as before. foreground = only where the '
            'key colour is absent (the subject); background = only where it is present.',
            'everywhere - весь кадр, ровно как раньше. foreground - только там, где '
            'ключевого цвета НЕТ, то есть по объекту; background - только по выбитому фону.'))
        self._combo(body, 'fx_gate_mode',
                    ['everywhere', 'foreground', 'background'], indent=True)

        # ── откуда берётся область ──
        src_row = self._row_with_help(body, 'Region From', bi(
            'chroma = found by colour in the frame; canvas = mapped by hand on a grid and '
            'stays put; clip = the silhouettes of a video or GIF, so the region moves.',
            'chroma - область находится по цвету в кадре; canvas - размечается руками по '
            'клеткам и стоит на месте; clip - силуэты видео или GIF, тогда область движется.'))
        src_w = self._combo(body, 'fx_gate_source', ['chroma', 'canvas', 'clip'], indent=True)

        # ── настройки источника: chroma ──
        key_row = self._row_with_help(body, 'Key Colour', bi(
            'dominant/secondary pick the most common hue automatically; manual uses the RGB below.',
            'dominant/secondary берут самый частый оттенок автоматически; manual - по RGB ниже.'))
        key_w = self._combo(body, 'fx_gate_key_mode',
                            ['dominant', 'secondary', 'manual'], indent=True)
        tol_row = self._row_with_help(body, 'Tolerance', bi(
            'How wide the hue range counts as the key. Higher = bigger region.',
            'Насколько широкий диапазон оттенка считается ключом. Больше - шире область.'))
        tol_w = self._slider(body, 'fx_gate_tolerance', 5, 60, indent=True)
        rgb_rows = []
        for lbl, key in (('Key R', 'fx_gate_r'), ('Key G', 'fx_gate_g'), ('Key B', 'fx_gate_b')):
            r = self._row_with_help(body, lbl, bi('Manual key colour component.',
                                                  'Компонента ручного ключевого цвета.'))
            w = self._slider(body, key, 0, 255, indent=True)
            rgb_rows.extend([r, w])

        # ── настройки источника: canvas ──
        map_wrap = tk.Frame(body, bg=bg)
        map_wrap.pack(fill='x', padx=24, pady=(2, 4))
        ttk.Button(map_wrap, text='Open Region Map...', style='W95.TButton',
                   command=self._open_gate_editor).pack(side='left')
        self._gate_map_lbl = tk.Label(map_wrap, text='', bg=bg,
                                      fg=C_DARK_GRAY, font=('MS Sans Serif', 8))
        self._gate_map_lbl.pack(side='left', padx=(8, 0))
        self._refresh_gate_map_label()

        # ── настройки источника: clip ──
        clip_pick = tk.Frame(body, bg=bg)
        clip_pick.pack(fill='x', padx=24, pady=(2, 2))
        ttk.Button(clip_pick, text='Select Clip...', style='W95.TButton',
                   command=self._pick_gate_clip).pack(side='left')
        self._gate_clip_lbl = tk.Label(clip_pick, text='', bg=bg,
                                       fg=C_DARK_GRAY, font=('MS Sans Serif', 8))
        self._gate_clip_lbl.pack(side='left', padx=(8, 0))
        self._refresh_gate_clip_label()
        csrc_row = self._row_with_help(body, 'Silhouette From', bi(
            'auto = alpha channel when the file has one, otherwise brightness. '
            'chroma keys the clip itself - for silhouettes shot on green.',
            'auto - альфа-канал, если он есть в файле, иначе яркость. '
            'chroma выбивает ключ из самого клипа - для силуэтов, снятых на зелёнке.'))
        csrc_w = self._combo(body, 'fx_gate_clip_source',
                             ['auto', 'alpha', 'luma', 'chroma'], indent=True)
        cthr_row = self._row_with_help(body, 'Silhouette Threshold', bi(
            'Brightness cut-off for the luma silhouette.',
            'Порог яркости для силуэта по свету.'))
        cthr_w = self._slider(body, 'fx_gate_clip_threshold', 0.0, 1.0, indent=True)
        cinv_wrap = tk.Frame(body, bg=bg)
        cinv_wrap.pack(fill='x', padx=24, pady=(0, 2))
        ttk.Checkbutton(cinv_wrap, text='Invert silhouette',
                        variable=self.vars['fx_gate_clip_invert'],
                        style='W95.TCheckbutton').pack(anchor='w')
        cpb_row = self._row_with_help(body, 'Clip Playback', bi(
            'How the region clip plays along the timeline.',
            'Как клип области проигрывается вдоль таймлайна.'))
        cpb_w = self._combo(body, 'fx_gate_clip_playback',
                            ['loop', 'once', 'pingpong'], indent=True)
        cspd_row = self._row_with_help(body, 'Clip Speed', bi(
            '1.0 = the clip native speed.', '1.0 - родная скорость клипа.'))
        cspd_w = self._slider(body, 'fx_gate_clip_speed', 0.25, 4.0, indent=True)

        # ── общее для всех источников ──
        soft_row = self._row_with_help(body, 'Edge Softness', bi(
            'Blur on the region border. Higher = softer transition.',
            'Размытие границы области. Больше - мягче переход.'))
        soft_w = self._slider(body, 'fx_gate_softness', 1, 21, indent=True)

        # ── видимость ──
        on = lambda: self.vars['fx_gate_mode'].get() != 'everywhere'
        src = lambda: self.vars['fx_gate_source'].get()
        watch = [self.vars['fx_gate_mode'], self.vars['fx_gate_source'],
                 self.vars['fx_gate_key_mode']]
        self._bind_visible([src_row, src_w, soft_row, soft_w], on,
                           [self.vars['fx_gate_mode']])
        self._bind_visible([key_row, key_w, tol_row, tol_w],
                           lambda: on() and src() == 'chroma', watch)
        self._bind_visible(rgb_rows,
                           lambda: (on() and src() == 'chroma'
                                    and self.vars['fx_gate_key_mode'].get() == 'manual'),
                           watch)
        self._bind_visible([map_wrap], lambda: on() and src() == 'canvas', watch)
        self._bind_visible([clip_pick, csrc_row, csrc_w, cthr_row, cthr_w,
                            cinv_wrap, cpb_row, cpb_w, cspd_row, cspd_w],
                           lambda: on() and src() == 'clip', watch)

    def _refresh_gate_clip_label(self):
        lbl = getattr(self, '_gate_clip_lbl', None)
        if lbl is None:
            return
        path = self.vars['fx_gate_clip_path'].get()
        lbl.configure(text=self._shorten_name(os.path.basename(path)) if path
                      else 'no clip / клип не выбран')

    def _pick_gate_clip(self):
        p = filedialog.askopenfilename(
            title='Select mask clip / Клип для маски',
            filetypes=[('Video / GIF', '*.mp4 *.mov *.mkv *.avi *.webm *.gif *.webp'),
                       ('All files', '*.*')])
        if p:
            self.vars['fx_gate_clip_path'].set(p)
            self._refresh_gate_clip_label()

    def _refresh_gate_map_label(self):
        """Показывает, размечена область или ещё пуста."""
        lbl = getattr(self, '_gate_map_lbl', None)
        if lbl is None:
            return
        from vpc.gate_editor import decode_mask
        m = decode_mask(self.vars['fx_gate_canvas_data'].get())
        if m is None or not m.size or not m.any():
            lbl.configure(text='not mapped / не размечена')
        else:
            filled = 100.0 * float((m > 127).sum()) / m.size
            lbl.configure(text='%dx%d, %.0f%% covered' % (m.shape[1], m.shape[0], filled))

    def _open_gate_editor(self):
        """Открывает разметку области. Одно окно за раз, как у остальных редакторов."""
        old = getattr(self, '_gate_win', None)
        if old is not None and old.winfo_exists():
            old.lift(); old.focus_set(); return
        from vpc.gate_editor import GateRegionEditor

        def _applied(data):
            self.vars['fx_gate_canvas_data'].set(data)
            self._refresh_gate_map_label()
            self.log('FX region map updated')

        self._gate_win = GateRegionEditor(
            self, initial_data=self.vars['fx_gate_canvas_data'].get(),
            on_apply=_applied, aspect=self._get_source_aspect_ratio())
