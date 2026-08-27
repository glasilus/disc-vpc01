"""Вкладка FORMULA: редактор выражения в стиле терминала."""

from __future__ import annotations

import tkinter as tk

from tkinter import ttk

from ..effects.formula import compile_formula
from .theme import (C_BSOD_ACCENT, C_BSOD_BG, C_BSOD_DIM, C_BSOD_FG,
                    C_BSOD_HL, C_BSOD_RED)
from .tooltip import Tooltip


class FormulaPanelMixin:
    # ─── панель FORMULA (в стиле TUI, отдельная вкладка) ───
    FORMULA_SNIPPETS = [
        ('Identity', 'frame'),
        ('Invert', '255 - frame'),
        ('Pulse', 'np.clip(frame.astype(np.int16) * (1 + a*np.sin(t*5)), 0, 255).astype(np.uint8)'),
        ('Channel sweep',
         'np.dstack([np.roll(r, int(40*a*np.sin(t*3)), 1), g, '
         'np.roll(b, -int(40*a*np.sin(t*3)), 1)])'),
        ('Posterize', '(frame >> int(1 + a*4)) << int(1 + a*4)'),
        ('Scanlines',
         "np.where((y.astype(int) % 2 == 0)[:,:,None], "
         "frame, (frame * (1 - a)).astype(np.uint8))"),
        ('Wave',
         'np.clip(frame.astype(np.int16) + '
         '(np.sin(y*0.1 + t*3)*60*a).astype(np.int16)[:,:,None], '
         '0, 255).astype(np.uint8)'),
        ('Plasma',
         'np.clip(frame.astype(np.int16) + '
         '((np.sin(x*0.05 + t)*120 + np.cos(y*0.05 + t)*120)*a)'
         '.astype(np.int16)[:,:,None], 0, 255).astype(np.uint8)'),
        ('Threshold',
         'np.where(frame > int(128 + 100*a*np.sin(t*2)), 255, 0).astype(np.uint8)'),
        ('Mirror',
         'np.where((x < frame.shape[1]/2)[:,:,None], frame, frame[:,::-1])'),
    ]

    def _bsod_label(self, parent, text, *, fg=None, font=None, **kw):
        bg = parent.cget('bg') if hasattr(parent, 'cget') else C_BSOD_BG
        return tk.Label(parent, text=text,
                        bg=bg, fg=fg or C_BSOD_FG,
                        font=font or ('Consolas', 10),
                        **kw)

    # ── подсказка в стиле BSOD (желтое на синем, моноширинный шрифт) ──
    def _bsod_tip(self, widget, text):
        """Всплывающая подсказка в стиле остальной вкладки BSOD.

        Желтый текст на фоне BSOD с тонкой белой рамкой - соответствует
        эстетике "системной ошибки" вместо конфликта с желтыми подсказками
        Win95. Поддерживается двуязычный разделитель EN/RU.
        """
        # Используем существующий хелпер Tooltip, но переопределяем стиль
        # всплывающего окна. Класс Tooltip создает свой label по событию
        # enter, поэтому оборачиваем создание.
        class _BsodTip(Tooltip):
            def _enter(self_, e):
                if self_.tip or not self_.text:
                    return
                self_.tip = tk.Toplevel(self_.widget)
                self_.tip.wm_overrideredirect(True)
                self_.tip.wm_geometry(f'+{e.x_root + 14}+{e.y_root + 8}')
                tk.Label(self_.tip, text=self_.text,
                         bg=C_BSOD_BG, fg=C_BSOD_ACCENT,
                         font=('Consolas', 9), bd=1, relief='solid',
                         padx=6, pady=4, wraplength=420, justify='left'
                         ).pack()
        _BsodTip(widget, text)

    def _build_formula_panel(self, parent):
        """Вкладка FORMULA - палитра Win9x BSOD, моноширинный шрифт, полностью со скроллом.

        Раскладка подобрана так, чтобы ничего не вылезало по горизонтали:
        каждая длинная строка переносится по ширине панели (отслеживается
        динамически), сетка сниппетов сжимается до 2 колонок на узкой панели,
        и у каждого элемента управления есть двуязычная подсказка - авторы
        формул без знания NumPy всё равно получают подсказки по каждому полю.
        """
        for w in parent.winfo_children():
            w.destroy()
        parent.configure(bg=C_BSOD_BG)

        canvas = tk.Canvas(parent, bg=C_BSOD_BG, highlightthickness=0, bd=0)
        vsb = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)

        inner = tk.Frame(canvas, bg=C_BSOD_BG)
        inner_id = canvas.create_window((0, 0), window=inner, anchor='nw')

        # Длина переноса - плавающая величина: пользователь может изменить
        # размер окна в любой момент. Отслеживаем все подписи, которым нужен
        # перенос, и обновляем их все по событию canvas <Configure>.
        wrap_labels: list[tk.Label] = []

        def _refresh_scroll(_e=None):
            bbox = canvas.bbox('all')
            if bbox is not None:
                canvas.configure(scrollregion=bbox)
        inner.bind('<Configure>', _refresh_scroll)

        def _on_canvas_resize(e):
            canvas.itemconfig(inner_id, width=e.width)
            wrap = max(200, e.width - 32)
            for lbl in wrap_labels:
                try:
                    lbl.configure(wraplength=wrap)
                except tk.TclError:
                    pass
            _refresh_scroll()
        canvas.bind('<Configure>', _on_canvas_resize)

        def _wheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), 'units')
        canvas.bind('<Enter>', lambda e: canvas.bind_all('<MouseWheel>', _wheel))
        canvas.bind('<Leave>', lambda e: canvas.unbind_all('<MouseWheel>'))

        MONO = ('Consolas', 10)
        MONO_B = ('Consolas', 11, 'bold')
        MONO_S = ('Consolas', 9)

        def _wrap_lbl(parent, text, *, fg, font):
            lbl = tk.Label(parent, text=text, bg=parent.cget('bg'), fg=fg,
                           font=font, anchor='w', justify='left',
                           wraplength=400)
            wrap_labels.append(lbl)
            return lbl

        # ── Заголовок ────────────────────────────────────────────────
        # Строка "A problem has been detected..." - намеренная стилизация
        # под BSOD (узнаваемый текст краша Win9x), она сигнализирует, что
        # эта вкладка "опасная". Проблема была только в размерах текста.
        head = tk.Frame(inner, bg=C_BSOD_BG)
        head.pack(fill='x', padx=12, pady=(10, 2))
        _wrap_lbl(head,
                  'A problem has been detected and Windows has been shut '
                  'down to prevent damage to your video.',
                  fg=C_BSOD_FG, font=MONO_B).pack(fill='x')
        _wrap_lbl(head,
                  'FORMULA_EFFECT_EDITOR :: user-defined NumPy expression',
                  fg=C_BSOD_ACCENT, font=MONO_B).pack(fill='x', pady=(6, 0))
        _wrap_lbl(head,
                  'Type a NumPy expression returning an HxWx3 uint8 frame. '
                  'No NumPy experience needed - start from a snippet, '
                  'then poke values. Hover any [?] for a hint.\n'
                  'Введите NumPy-выражение, возвращающее кадр HxWx3 uint8. '
                  'NumPy знать не обязательно - начните со сниппета и '
                  'крутите цифры. Наведите на [?] для подсказки.',
                  fg=C_BSOD_DIM, font=MONO_S).pack(fill='x', pady=(2, 0))

        # ── Строка управления (enable / chance / blend) ────────────────
        ctl = tk.Frame(inner, bg=C_BSOD_BG)
        ctl.pack(fill='x', padx=12, pady=(8, 4))

        en_lbl = self._bsod_label(ctl, '[ENABLE]', fg=C_BSOD_ACCENT, font=MONO)
        en_lbl.pack(side='left')
        en_cb = tk.Checkbutton(
            ctl, variable=self.vars['fx_formula'],
            bg=C_BSOD_BG, fg=C_BSOD_FG, selectcolor=C_BSOD_BG,
            activebackground=C_BSOD_BG, activeforeground=C_BSOD_FG,
            highlightthickness=0, bd=0)
        en_cb.pack(side='left', padx=(2, 14))
        en_tip = ('Enable the formula effect. When off, the expression is '
                  'ignored even if it compiles cleanly.\n'
                  'Включить эффект-формулу. Если выключено - выражение '
                  'игнорируется, даже если компилируется без ошибок.')
        for w in (en_lbl, en_cb):
            self._bsod_tip(w, en_tip)

        for label, key, tip in [
            ('chance', 'fx_formula_chance',
             'Probability of firing on each frame (0..1). 0 = never, 1 = '
             'every frame. Internally also scaled by Global Chaos.\n'
             'Вероятность срабатывания на каждом кадре (0..1). 0 - никогда, '
             '1 - каждый кадр. Внутри ещё масштабируется Global Chaos.'),
            ('blend', 'fx_formula_blend',
             'Mix between formula output (0) and original frame (1). '
             '0 = pure formula, 1 = effect invisible.\n'
             'Смесь между выходом формулы (0) и оригинальным кадром (1). '
             '0 - чистая формула, 1 - эффект невидим.'),
        ]:
            lbl_w = self._bsod_label(ctl, label, fg=C_BSOD_ACCENT, font=MONO)
            lbl_w.pack(side='left', padx=(8, 2))
            sc = self._bsod_slider(ctl, key, 0.0, 1.0, length=140)
            self._bsod_tip(lbl_w, tip)
            self._bsod_tip(sc, tip)
            if key in self._display_vars:
                v = tk.Label(ctl, textvariable=self._display_vars[key],
                             bg=C_BSOD_BG, fg=C_BSOD_FG, font=MONO_S,
                             width=5, anchor='w')
                v.pack(side='left', padx=(2, 0))

        # ── Блок редактора ────────────────────────────────────────────
        ed_outer = tk.Frame(inner, bg=C_BSOD_FG, bd=0)
        ed_outer.pack(fill='x', padx=12, pady=(6, 0))
        ed_head = tk.Frame(ed_outer, bg=C_BSOD_FG)
        ed_head.pack(fill='x')
        ed_h_lbl = tk.Label(ed_head, text=' EDITOR ', bg=C_BSOD_FG,
                            fg=C_BSOD_BG,
                            font=('Consolas', 9, 'bold'))
        ed_h_lbl.pack(side='left', padx=4, pady=1)
        ed_help = tk.Label(ed_head, text='[?]', bg=C_BSOD_FG, fg=C_BSOD_BG,
                           font=('Consolas', 9, 'bold'),
                           cursor='question_arrow')
        ed_help.pack(side='left', padx=(2, 0))
        ed_tip = (
            'Type any Python expression that returns the next frame. '
            'Available names: frame, r, g, b, x, y, t, i, a, b, c, d, np, '
            'cv2. Errors silently fall back to the source frame, so a '
            'typo never crashes the render.\n'
            'Введите любое Python-выражение, которое возвращает следующий '
            'кадр. Доступно: frame, r, g, b, x, y, t, i, a, b, c, d, np, '
            'cv2. При ошибке возвращается оригинальный кадр - опечатка не '
            'падает рендер.')
        for w in (ed_h_lbl, ed_help):
            self._bsod_tip(w, ed_tip)

        ed_inner = tk.Frame(ed_outer, bg=C_BSOD_BG)
        ed_inner.pack(fill='x', padx=1, pady=1)
        self.formula_text = tk.Text(
            ed_inner, height=8, font=('Consolas', 11),
            bg=C_BSOD_BG, fg=C_BSOD_FG, insertbackground=C_BSOD_FG,
            selectbackground=C_BSOD_FG, selectforeground=C_BSOD_BG,
            bd=0, relief='flat', wrap='word', undo=True)
        self.formula_text.pack(side='left', fill='both', expand=True,
                               padx=4, pady=4)
        initial = self.vars['fx_formula_expr'].get() or 'frame'
        self.formula_text.insert('1.0', initial)
        self.formula_text.bind('<KeyRelease>', self._on_formula_text_changed)
        self.formula_text.bind('<<Modified>>', self._on_formula_text_changed)

        # ── Строка статуса ──────────────────────────────────────────
        self.formula_status_var = tk.StringVar(value='')
        status = tk.Frame(inner, bg=C_BSOD_BG)
        status.pack(fill='x', padx=12, pady=(4, 6))
        tk.Label(status, text='>>> ', bg=C_BSOD_BG, fg=C_BSOD_ACCENT,
                 font=MONO_B).pack(side='left')
        self.formula_status_label = tk.Label(
            status, textvariable=self.formula_status_var,
            bg=C_BSOD_BG, fg=C_BSOD_FG, font=MONO, anchor='w',
            justify='left', wraplength=400)
        wrap_labels.append(self.formula_status_label)
        self.formula_status_label.pack(side='left', fill='x', expand=True)
        self._update_formula_status()

        # ── Живые параметры a/b/c/d в сетке 2x2 ───────────────────────
        pbox = tk.Frame(inner, bg=C_BSOD_BG)
        pbox.pack(fill='x', padx=12, pady=(2, 4))
        ph = tk.Frame(pbox, bg=C_BSOD_BG)
        ph.pack(fill='x')
        self._bsod_label(ph, '[ LIVE PARAMS - referenced as a, b, c, d ]',
                         fg=C_BSOD_ACCENT, font=MONO).pack(side='left')
        ph_help = tk.Label(ph, text='[?]', bg=C_BSOD_BG, fg=C_BSOD_ACCENT,
                           font=MONO_S, cursor='question_arrow')
        ph_help.pack(side='left', padx=(4, 0))
        self._bsod_tip(ph_help,
            'Four free sliders (0..1) you can wire into the expression. '
            'Use them as "knobs" - `a` could control speed, `b` size, etc.\n'
            'Четыре свободных слайдера (0..1), которые можно использовать '
            'в выражении. Используйте как «ручки» - `a` для скорости, '
            '`b` для размера и т.д.')

        grid = tk.Frame(pbox, bg=C_BSOD_BG)
        grid.pack(fill='x')
        # Короткие двуязычные подсказки по каждой букве.
        param_tips = {
            'fx_formula_a': 'Free knob #1. Common idiom: amplitude.\n'
                            'Свободная ручка №1. Часто - амплитуда.',
            'fx_formula_b': 'Free knob #2. Common idiom: speed/frequency.\n'
                            'Свободная ручка №2. Часто - скорость/частота.',
            'fx_formula_c': 'Free knob #3. Common idiom: threshold.\n'
                            'Свободная ручка №3. Часто - порог.',
            'fx_formula_d': 'Free knob #4. Common idiom: blend/mix.\n'
                            'Свободная ручка №4. Часто - микс/блендинг.',
        }
        for idx, (letter, key) in enumerate([
                ('a', 'fx_formula_a'), ('b', 'fx_formula_b'),
                ('c', 'fx_formula_c'), ('d', 'fx_formula_d')]):
            r, c = divmod(idx, 2)
            cell = tk.Frame(grid, bg=C_BSOD_BG)
            cell.grid(row=r, column=c, sticky='ew', padx=8, pady=2)
            grid.grid_columnconfigure(c, weight=1)
            ll = self._bsod_label(cell, f' {letter} ', fg=C_BSOD_ACCENT,
                                  font=MONO_B)
            ll.pack(side='left')
            sc = self._bsod_slider(cell, key, 0.0, 1.0, length=160)
            self._bsod_tip(ll, param_tips[key])
            self._bsod_tip(sc, param_tips[key])
            if key in self._display_vars:
                tk.Label(cell, textvariable=self._display_vars[key],
                         bg=C_BSOD_BG, fg=C_BSOD_FG, font=MONO_S,
                         width=5, anchor='w').pack(side='left', padx=(4, 0))

        # ── Сниппеты - у каждого двуязычная подсказка ────────────
        sn = tk.Frame(inner, bg=C_BSOD_BG)
        sn.pack(fill='x', padx=12, pady=(8, 4))
        sn_head = tk.Frame(sn, bg=C_BSOD_BG)
        sn_head.pack(fill='x')
        self._bsod_label(sn_head, '[ SNIPPETS - click to load ]',
                         fg=C_BSOD_ACCENT, font=MONO).pack(side='left')
        snip_help = tk.Label(sn_head, text='[?]', bg=C_BSOD_BG,
                             fg=C_BSOD_ACCENT, font=MONO_S,
                             cursor='question_arrow')
        snip_help.pack(side='left', padx=(4, 0))
        self._bsod_tip(snip_help,
            "Each button replaces the editor with a working example. "
            "Click one, then tweak - that's the recommended way to learn "
            "the syntax without reading any NumPy docs.\n"
            "Каждая кнопка заменяет редактор готовым примером. Нажмите, "
            "потом поменяйте цифры - рекомендованный способ освоиться "
            "без чтения документации NumPy.")

        # Простые описания для каждого сниппета (EN + RU). Индекс совпадает
        # с FORMULA_SNIPPETS; порядок задан там.
        snippet_tips = [
            ('Pass-through. Use as a base when you want to blend a small '
             'change on top of the original frame.\n'
             'Пасс-через. База, когда хочется чуть-чуть изменить кадр.'),
            ('Photographic negative - every colour flipped (255 - value).\n'
             'Фотонегатив - каждый цвет инвертирован (255 - value).'),
            ('Brightness pulses with time. Speed grows with `a`.\n'
             'Яркость пульсирует со временем. Скорость зависит от `a`.'),
            ('Red channel slides right, blue slides left. Magnitude '
             'driven by `a`. Bigger `a` → wider chromatic split.\n'
             'Красный канал сдвигается вправо, синий - влево. Размер '
             'сдвига зависит от `a`. Больше - шире цветной разрыв.'),
            ('Reduces colour depth - chunky retro palette. `a` controls '
             'how aggressive the chunking is.\n'
             'Снижает цветовую глубину - крупная ретро-палитра. `a` '
             'управляет агрессивностью.'),
            ('Every other row darkened. CRT-monitor style.\n'
             'Каждая вторая строка затемнена. Стиль CRT-монитора.'),
            ('Sinusoidal vertical wave moves through the frame. `a` = '
             'amplitude.\n'
             'Синусоидальная вертикальная волна. `a` - амплитуда.'),
            ('Demoscene plasma overlay - colourful waves. `a` controls '
             'intensity.\n'
             'Demoscene-плазма поверх кадра - цветные волны. `a` - '
             'интенсивность.'),
            ('Binary threshold - pixels become pure black or pure white. '
             'Threshold level oscillates with time, modulated by `a`.\n'
             'Бинарный порог - пиксели становятся чисто чёрными или белыми. '
             'Уровень порога осциллирует во времени, модуляция - `a`.'),
            ('Left half of the frame is mirrored on the right. Cheap, '
             'classy psychedelic look.\n'
             'Левая половина кадра отражена на правую. Дешёвый и '
             'эффектный психоделический приём.'),
        ]
        sg = tk.Frame(sn, bg=C_BSOD_BG)
        sg.pack(fill='x', pady=2)
        # По умолчанию 5 колонок; внутренний фрейм отслеживает ширину,
        # поэтому на узких окнах ряд просто переносится через скролл канвы.
        for i, (lbl, expr) in enumerate(self.FORMULA_SNIPPETS):
            r, c = divmod(i, 5)
            btn = tk.Button(
                sg, text=lbl,
                command=lambda e=expr: self._formula_load_snippet(e),
                bg=C_BSOD_HL, fg=C_BSOD_FG,
                activebackground=C_BSOD_FG, activeforeground=C_BSOD_BG,
                font=MONO_S, bd=1, relief='solid',
                highlightthickness=0, cursor='hand2', pady=1)
            btn.grid(row=r, column=c, padx=3, pady=3, sticky='ew')
            sg.grid_columnconfigure(c, weight=1)
            if i < len(snippet_tips):
                self._bsod_tip(btn, snippet_tips[i])

        # ── Справка - двуязычная шпаргалка ─────────────────────
        ref = tk.Frame(inner, bg=C_BSOD_BG)
        ref.pack(fill='x', padx=12, pady=(8, 4))
        self._bsod_label(ref, '[ REFERENCE / СПРАВКА ]',
                         fg=C_BSOD_ACCENT, font=MONO).pack(anchor='w')
        # Строки должны быть короче ~40 моноширинных символов, чтобы
        # помещаться даже на панели шириной 600px, иначе текст вылезает
        # за правый край на узких окнах. Поэтому: короткий заголовок +
        # значение в строке, а комментарий - строкой ниже примера.
        ref_text = (
            'EN ── available variables ──\n'
            '  frame    : (H, W, 3) uint8\n'
            '  r, g, b  : (H, W) uint8 channels\n'
            '  x, y     : (H, W) float32 grids\n'
            '  t        : segment time, sec\n'
            '  i        : intensity 0..1\n'
            '  a,b,c,d  : live sliders 0..1\n'
            '  np, cv2  : NumPy + OpenCV\n'
            '\n'
            'RU ── доступные переменные ──\n'
            '  frame    : (H, W, 3) uint8\n'
            '  r, g, b  : (H, W) uint8 - каналы\n'
            '  x, y     : (H, W) float32 - сетки\n'
            '  t        : время сегмента, сек\n'
            '  i        : интенсивность 0..1\n'
            '  a,b,c,d  : live-слайдеры 0..1\n'
            '  np, cv2  : NumPy и OpenCV\n'
            '\n'
            'Examples / примеры:\n'
            '  255 - frame\n'
            '      # invert / инверт\n'
            '  np.roll(frame, int(20 * a), 1)\n'
            '      # h-slide / горизонт. сдвиг\n'
            '  cv2.GaussianBlur(frame, (15,15), 0)\n'
            '      # blur / размытие'
        )
        ref_lbl = tk.Label(ref, text=ref_text, bg=C_BSOD_BG, fg=C_BSOD_DIM,
                           font=MONO_S, justify='left', anchor='w')
        ref_lbl.pack(anchor='w', padx=4, pady=(2, 0))

        # ── Подвал ────────────────────────────────────────────────
        ft = tk.Frame(inner, bg=C_BSOD_BG)
        ft.pack(fill='x', padx=12, pady=(8, 14))
        _wrap_lbl(ft,
                  'Save the formula via Preset - expression + a/b/c/d are '
                  'stored in the preset config.\n'
                  'Чтобы сохранить формулу, сохраните Preset - выражение '
                  'и a/b/c/d попадут в конфиг пресета.',
                  fg=C_BSOD_DIM, font=MONO_S).pack(fill='x')

    def _bsod_slider(self, parent, key, lo, hi, length=160):
        """ttk.Scale с привязанным click-jump - для вкладки формул BSOD."""
        sc = ttk.Scale(parent, from_=lo, to=hi, variable=self.vars[key],
                       orient=tk.HORIZONTAL, length=length)
        sc.pack(side='left', padx=4)
        self._bind_scale_click_jump(sc)
        return sc

    # Обёртка для обратной совместимости - старый код ещё ссылается на _tui_slider.
    def _tui_slider(self, parent, key, lo, hi, length=160):
        return self._bsod_slider(parent, key, lo, hi, length=length)

    def _on_formula_text_changed(self, _e=None):
        text = self.formula_text.get('1.0', 'end-1c')
        # Сохраняем в StringVar, чтобы get_current_config это видел
        try:
            self.vars['fx_formula_expr'].set(text)
        except Exception:
            pass
        try:
            self.formula_text.edit_modified(False)
        except tk.TclError:
            pass
        self._update_formula_status()

    def _update_formula_status(self):
        text = self.vars['fx_formula_expr'].get() or 'frame'
        _code, err = compile_formula(text)
        if err is None:
            self.formula_status_var.set('OK  compiled clean - formula ready')
            self.formula_status_label.configure(fg=C_BSOD_FG)
        else:
            self.formula_status_var.set(err)
            self.formula_status_label.configure(fg=C_BSOD_RED)

    def _formula_load_snippet(self, expr: str):
        self.formula_text.delete('1.0', 'end')
        self.formula_text.insert('1.0', expr)
        self._on_formula_text_changed()

    def _sync_formula_editor_from_var(self):
        """Переносит StringVar в Text-виджет - используется после загрузки пресета."""
        if not hasattr(self, 'formula_text'):
            return
        text = self.vars['fx_formula_expr'].get() or 'frame'
        self.formula_text.delete('1.0', 'end')
        self.formula_text.insert('1.0', text)
        self._update_formula_status()
