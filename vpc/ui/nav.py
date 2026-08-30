"""Поиск по эффектам, панель навигации и её контракт видимости."""

from __future__ import annotations

import tkinter as tk

from tkinter import ttk
from types import SimpleNamespace

from ..registry import (EFFECTS, GROUP_ORDER, GROUP_DISPLAY_NAMES,
                        ACCORDION_HIDDEN_GROUPS)
from .theme import C_SILVER, C_TEXT, C_TITLE_BAR, C_WHITE
from .tooltip import Tooltip


# ── Эффекты, считающиеся "меняющими цвет" ────────────────────────────────
# Когда включён чекбокс "Hide color effects", они принудительно
# отключаются И скрываются из аккордеона EFFECTS. Исходные состояния
# сохраняются при включении режима и восстанавливаются при выключении,
# чтобы пользователь мог повторно войти в режим без потери настроек.
#
# Список подобран вручную - это эффекты, которые напрямую портят RGB-каналы
# или исходную палитру так, что нарушается "цветовая достоверность"
# входного видео.
# Эффекты, которые существенно ломают соответствие входных и выходных
# кадров 1:1 в режиме passthrough, вставляя в поток лишние кадры (Stutter
# дублирует кадры, Flash вставляет строб на 1-2 кадра, Datamosh
# подменяет источник на предзаготовленный с выброшенными I-кадрами). Их
# блоки скрываются через pack_forget(), когда включён режим passthrough,
# точно так же, как COLOR_EFFECT_KEYS делает для hide-color-fx, а их
# флаги cfg принудительно выключаются, чтобы движок тоже не мог случайно
# их запустить.
# Сейчас пусто: stutter / flash / datamosh теперь все РАБОТАЮТ в режиме
# passthrough.
#   • Optical Flow (старые ключи "Datamosh") идёт через OpticalFlowEffect
#     по обычной цепочке эффектов - предзаготовка в passthrough не нужна.
#   • True Datamosh (fx_truemosh) - обычный эффект цепочки 1-в-1-выход
#     (пара кодеков в процессе), так что особый случай для passthrough
#     ему тоже не нужен.
#   • Stutter и Flash в цикле passthrough используют режим REPLACE вместо
#     режима INSERT с вырезанием: `cap.grab()` источника продвигает
#     указатель чтения как обычно, но записываемый кадр подменяется
#     удержанной копией (stutter) или цветом вспышки (flash). Количество
#     выходных кадров остаётся 1:1 с входными, поэтому звук источника не
#     теряет синхронизацию.
# Оставлено как кортеж-константа, чтобы существующий механизм
# снапшот/восстановление продолжал работать, если какой-то ключ снова
# добавят.
PASSTHROUGH_HIDDEN_KEYS = ()


COLOR_EFFECT_KEYS = (
    # Прямая перезапись цвета / инверсии / квантование.
    'fx_flash',           # Flash Frame - заменяет кадр белым/чёрным
    'fx_negative',        # Negative - 255 - пиксель по каждому каналу
    'fx_bitcrush',        # Bitcrush / Posterize - квантует к 1-7 уровням
    'fx_dither',          # Dithering - Bayer 4x4 квантует палитру до 2-16 уровней
    'fx_bsod_shred',      # BSOD Shred - заменяет полосы NT-синим + белым текстом
    # Трансформации оттенка / цветности (палитра перекрашивается, а не сохраняется).
    'fx_huecycle',        # Hue Cycle - оттенок всего кадра едет по колесу
    'fx_rgb',             # RGB Shift - хроматические каёмки
    'fx_colorbleed',      # Color Bleed / VHS Smear - размытие каналов
    'fx_temporal_rgb',    # Temporal RGB Shift - R/G/B из разных кадров
    'fx_echo',            # Echo Compound - явные эхо со сдвигом оттенка +30 град
    'fx_kali',            # Kali Mirror - композит включает инверсию 255-пиксель
    'fx_wrong_sub',       # Wrong Chroma Sub - блоки цветности выходят за края
    # Агрессивные числовые искажения, чей видимый эффект - сдвиги цвета.
    'fx_waveshaper',      # Waveshaper - tanh-насыщение / искажение оттенка
    'fx_fft_phase',       # FFT Phase Corrupt - цветные интерференционные узоры
    'fx_dtype_corrupt',   # Dtype Reinterpret - побайтовый вид float16 = цветовые обрывы
    'fx_bad_signal',      # Bad Signal - случайно окрашенные вертикальные шумовые полосы
    # Форензик / акустические отображения, чей результат заменяет палитру источника.
    'fx_ela',             # ELA - тепловая карта уровня ошибок заменяет цвета
    'fx_spatial_reverb',  # Spatial Reverb - свёртка по строкам, палитра смешивается по горизонтали
    # Составная цепочка эффектов: любой из случайных под-эффектов выше.
    'fx_cascade',         # Glitch Cascade - цепочка случайных эффектов, меняющих палитру
)

class EffectsNavMixin:
    # ─── навигация: индекс поиска, панель, контракт, видимость ───
    def _build_search_index(self):
        """Строит для каждого эффекта строку поиска в нижнем регистре.

        Индексирует отображаемое имя эффекта, его подсказку и подписи +
        подсказки всех параметров - чтобы запрос совпадал "как в Google"
        по имени И по описаниям, а не только по заголовку.
        """
        self._search_index: dict = {}
        for spec in EFFECTS:
            parts = [spec.label, spec.tooltip]
            for p in spec.params:
                parts.append(getattr(p, 'label', ''))
                parts.append(getattr(p, 'tooltip', ''))
            self._search_index[spec.enable_key] = ' '.join(
                str(x) for x in parts if x).lower()

    def _build_effects_navbar(self, parent):
        """Прилипающая панель навигации над аккордеоном эффектов.

        Чистый view-контроллер: владеет своими tk-переменными и управляет
        аккордеоном исключительно через контракт навигации
        (_recompute_block_visibility / expand_all_groups / scroll_to_group).
        Никогда не трогает cfg-переменные эффектов, поэтому не может
        повлиять на то, что сериализуется в пресет.
        """
        bar = tk.Frame(parent, bg=C_SILVER, bd=1, relief='groove')
        bar.pack(fill='x', side='top', padx=4, pady=(4, 2))

        # Три ряда, а не два: в одну строку поиск и оба фильтра не влезают -
        # центральная колонка ужимается до 300 px на узких экранах, и
        # чекбоксы уезжали за правый край.
        row1 = tk.Frame(bar, bg=C_SILVER)
        row1.pack(fill='x', padx=4, pady=(4, 2))

        srch = tk.Label(row1, text='🔍', bg=C_SILVER, fg=C_TEXT,
                        font=('MS Sans Serif', 9))
        srch.pack(side='left', padx=(2, 2))
        self.var_fx_search = tk.StringVar(value='')
        ent = ttk.Entry(row1, textvariable=self.var_fx_search, width=22)
        ent.pack(side='left', padx=(0, 2))
        self.var_fx_search.trace_add(
            'write', lambda *_: self._recompute_block_visibility())
        # Esc очищает запрос (дублирует кнопку X) - привычный сброс.
        ent.bind('<Escape>', lambda e: self.var_fx_search.set(''))
        clr = tk.Button(row1, text='X', bg=C_SILVER, fg=C_TEXT,
                        relief='raised', bd=1, padx=2, pady=0,
                        font=('MS Sans Serif', 8),
                        command=lambda: self.var_fx_search.set(''))
        clr.pack(side='left', padx=(0, 2))
        Tooltip(ent,
                'Search effects by name OR description. Multiple words must '
                'all match (AND), like a search engine. Matching groups '
                'auto-expand; clear to restore.\n──\n'
                'Поиск эффектов по названию ИЛИ описанию. Несколько слов '
                'должны совпасть все (И), как в поисковике. Группы с '
                'совпадениями авто-раскрываются; очистите для возврата.')
        Tooltip(clr, 'Clear search\n──\nОчистить поиск')

        # Строка 2 - фильтры видимости.
        row_f = tk.Frame(bar, bg=C_SILVER)
        row_f.pack(fill='x', padx=4, pady=(0, 2))

        self.var_fx_active_only = tk.BooleanVar(value=False)
        ao = ttk.Checkbutton(row_f, text='Active only',
                             variable=self.var_fx_active_only,
                             style='W95.TCheckbutton')
        ao.pack(side='left', padx=(2, 6))
        # trace (а не command=), чтобы программные изменения тоже пересчитывались.
        self.var_fx_active_only.trace_add(
            'write', lambda *_: self._recompute_block_visibility())
        Tooltip(ao,
                'Show only effects that are currently enabled - a quick '
                'overview of what is on. Does not change any setting.\n──\n'
                'Показывать только включённые сейчас эффекты - быстрый обзор '
                'того, что активно. Никакие настройки не меняются.')

        cb = ttk.Checkbutton(
            row_f, text='Hide color-altering',
            variable=self.var_hide_color_fx,
            style='W95.TCheckbutton',
            command=self._on_toggle_hide_color_fx)
        cb.pack(side='left', padx=(0, 2))
        Tooltip(cb,
                'Hides and disables every effect that significantly alters the '
                'source palette or RGB channels, and forces silence-treatment '
                "'dim' to 'none'. Previous settings are restored when "
                'unchecked.\n──\n'
                'Скрывает и выключает все эффекты, заметно меняющие палитру и '
                'RGB-каналы исходника. Состояния сохраняются и '
                'восстанавливаются при снятии галочки.')

        # Строка 3 - компактный выпадающий список "перейти к группе" +
        # переключатель свернуть/развернуть. Плоский ряд чипов переполнил
        # бы панель при достаточном числе групп, поэтому один menubutton
        # перечисляет все группы и не съедает ширину. Переключатель
        # сворачивания живёт здесь же, на том же уровне.
        row2 = tk.Frame(bar, bg=C_SILVER)
        row2.pack(fill='x', padx=4, pady=(0, 4))

        self.var_fx_all_collapsed = tk.BooleanVar(value=False)
        collapse_btn = tk.Button(
            row2, text='⊟ Collapse all', bg=C_SILVER, fg=C_TEXT,
            relief='raised', bd=2, padx=6, pady=0,
            font=('MS Sans Serif', 8),
            cursor='hand2')

        def _toggle_all():
            if self.var_fx_all_collapsed.get():
                self.expand_all_groups()
                self.var_fx_all_collapsed.set(False)
                collapse_btn.configure(text='⊟ Collapse all')
            else:
                self.collapse_all_groups()
                self.var_fx_all_collapsed.set(True)
                collapse_btn.configure(text='⊞ Expand all')
        collapse_btn.configure(command=_toggle_all)
        collapse_btn.pack(side='right', padx=4, pady=2)
        Tooltip(collapse_btn,
                'Collapse every group at once, then expand them all again - '
                'tames the long scroll.\n──\n'
                'Свернуть все группы сразу, затем снова развернуть - '
                'укрощает длинную простыню.')

        by_group = {}
        for spec in EFFECTS:
            by_group.setdefault(spec.group, []).append(spec)
        chip_titles = ['CUT LOGIC', 'FX REGION']
        for group_name in GROUP_ORDER:
            if group_name in ACCORDION_HIDDEN_GROUPS:
                continue
            if not by_group.get(group_name):
                continue
            chip_titles.append(GROUP_DISPLAY_NAMES.get(group_name, group_name))

        jump_mb = tk.Menubutton(
            row2, text='⤓ Jump to group ▾', bg=C_SILVER, fg=C_TEXT,
            relief='raised', bd=2, padx=6, pady=0,
            font=('MS Sans Serif', 8), cursor='hand2')
        jump_menu = tk.Menu(jump_mb, tearoff=0,
                            font=('MS Sans Serif', 8),
                            bg=C_SILVER, fg=C_TEXT,
                            activebackground=C_TITLE_BAR,
                            activeforeground=C_WHITE)
        for title in chip_titles:
            jump_menu.add_command(
                label=title,
                command=lambda t=title: self.scroll_to_group(t))
        jump_mb.configure(menu=jump_menu)
        jump_mb.pack(side='left', padx=2, pady=2)
        Tooltip(jump_mb,
                'Jump to and expand any effect group.\n──\n'
                'Перейти к любой группе эффектов и раскрыть её.')

    # ─── контракт навигации (управляется панелью) ───
    def expand_group(self, title):
        h = self._acc_groups.get(title)
        if h is not None:
            h.set_open(True)

    def collapse_group(self, title):
        h = self._acc_groups.get(title)
        if h is not None:
            h.set_open(False)

    def expand_all_groups(self):
        for h in self._acc_groups.values():
            h.set_open(True)

    def collapse_all_groups(self):
        for h in self._acc_groups.values():
            h.set_open(False)

    def scroll_to_group(self, title):
        h = self._acc_groups.get(title)
        canvas = getattr(self, '_effects_canvas', None)
        if h is None or canvas is None:
            return
        self.expand_group(title)
        # Даём геометрии обновиться, чтобы bbox ниже был точным.
        self.update_idletasks()
        bbox = canvas.bbox('all')
        if not bbox:
            return
        total = max(1, bbox[3] - bbox[1])
        y = max(0, h.frame.winfo_y() - bbox[1])
        canvas.yview_moveto(min(1.0, y / total))

    def _recompute_block_visibility(self):
        """Единый источник истины для того, какие блоки эффектов показаны.

        Каждый механизм скрытия сводится к этому одному решению вместо
        того, чтобы каждый сам вызывал pack_forget/repack:

            visible = not hidden_by_color_fx and not hidden_by_passthrough
                      and matches_search and (not active_only or enabled)

        Семантика (принудительное выключение переменных, снимок/восстановление)
        по-прежнему живёт в обработчиках color-fx / passthrough; этот метод
        владеет только *отображением*. Так как он никогда не пишет cfg-переменные,
        пресеты остаются побайтово идентичными независимо от того, что отфильтровано.
        """
        if not hasattr(self, '_effect_block_frames'):
            return
        query = (self.var_fx_search.get().strip().lower()
                 if hasattr(self, 'var_fx_search') else '')
        words = query.split()
        active_only = bool(self.var_fx_active_only.get()) if hasattr(
            self, 'var_fx_active_only') else False
        color_active = bool(self.var_hide_color_fx.get()) if hasattr(
            self, 'var_hide_color_fx') else False
        pass_var = self.vars.get('passthrough_mode')
        pass_active = bool(pass_var.get()) if pass_var is not None else False
        filtering = bool(words) or active_only

        groups_with_visible: set = set()
        for key, blk in self._effect_block_frames.items():
            hidden_color = color_active and key in COLOR_EFFECT_KEYS
            hidden_pass = pass_active and key in PASSTHROUGH_HIDDEN_KEYS
            haystack = self._search_index.get(key, '')
            matches = all(w in haystack for w in words)
            enabled = bool(self.vars[key].get()) if key in self.vars else False
            visible = (not hidden_color and not hidden_pass and matches
                       and (not active_only or enabled))
            # Сравниваем с отслеживаемым желаемым состоянием, а НЕ с
            # winfo_ismapped - блок в свёрнутой группе не отображён, но
            # всё ещё видим для фильтра.
            prev = self._block_visible.get(key, True)
            if visible and not prev:
                order = getattr(blk.master, '_sb_initial_order', None)
                if order is not None:
                    self._repack_in_order(blk, order, fill='x')
                else:
                    blk.pack(fill='x')
            elif not visible and prev:
                blk.pack_forget()
            self._block_visible[key] = visible
            if visible:
                groups_with_visible.add(self._effect_block_group.get(key))

        # Пока идёт фильтрация, состояние открытости групп следует за
        # совпадениями, а ручное состояние пользователя сохраняется, чтобы
        # восстановиться при очистке. Это тот же приём снимок/восстановление,
        # что уже используют переключатели скрытия.
        if filtering:
            if self._fx_filter_group_snapshot is None:
                self._fx_filter_group_snapshot = {
                    t: h.is_open() for t, h in self._acc_groups.items()}
            for title, h in self._acc_groups.items():
                # В CUT LOGIC нет блоков эффектов - оставляем как задал пользователь.
                if title == 'CUT LOGIC':
                    continue
                h.set_open(title in groups_with_visible, refresh=False)
        elif self._fx_filter_group_snapshot is not None:
            for title, was_open in self._fx_filter_group_snapshot.items():
                h = self._acc_groups.get(title)
                if h is not None:
                    h.set_open(was_open, refresh=False)
            self._fx_filter_group_snapshot = None

        refresh = getattr(self, '_effects_refresh_scroll', None)
        if refresh is not None:
            self.after_idle(refresh)

    def _acc_group(self, parent, title, open=False, bg_color=None, fg_color=None):
        g = tk.Frame(parent, bg=C_SILVER, bd=1, relief='solid')
        g.pack(fill='x', padx=4, pady=2)
        default_bg = bg_color if bg_color else (C_TITLE_BAR if open else C_SILVER)
        default_fg = fg_color if fg_color else (C_WHITE if open else C_TEXT)

        hdr = tk.Frame(g, bg=default_bg, cursor='hand2')
        hdr.pack(fill='x')
        arrow = tk.StringVar(value='▼' if open else '▶')
        ar_l = tk.Label(hdr, textvariable=arrow,
                        bg=hdr['bg'], fg=default_fg,
                        font=('MS Sans Serif', 9))
        ar_l.pack(side='left', padx=4)
        t_l = tk.Label(hdr, text=title, bg=hdr['bg'],
                       fg=default_fg,
                       font=('MS Sans Serif', 10, 'bold'))
        t_l.pack(side='left', pady=4)
        body = tk.Frame(g, bg=C_WHITE, bd=1, relief='sunken')
        if open:
            body.pack(fill='x')

        # Состояние открытости отслеживается явно, а НЕ читается обратно из
        # winfo_ismapped - последний устаревает между pack()/pack_forget() и
        # обработкой цикла событий, из-за чего быстрые программные
        # переключения (восстановление фильтра → collapse_all) сбоят.
        state = {'open': bool(open)}

        # `set_open` - единственный примитив, которым управляют и ручное
        # переключение пользователем, и контракт навигации
        # (expand_group / collapse_all / scroll_to_group) - так программное
        # и ручное раскрытие остаются побайтово идентичными.
        def _set_open(open_, *, refresh=True):
            open_ = bool(open_)
            if open_ == state['open']:
                return
            state['open'] = open_
            if open_:
                body.pack(fill='x')
                active_bg = bg_color if bg_color else C_TITLE_BAR
                active_fg = fg_color if fg_color else C_WHITE
                hdr.configure(bg=active_bg)
                ar_l.configure(bg=active_bg, fg=active_fg)
                t_l.configure(bg=active_bg, fg=active_fg)
                arrow.set('▼')
            else:
                body.pack_forget()
                hdr.configure(bg=C_SILVER)
                ar_l.configure(bg=C_SILVER, fg=C_TEXT)
                t_l.configure(bg=C_SILVER, fg=C_TEXT)
                arrow.set('▶')
            if refresh:
                _refresh = getattr(self, '_effects_refresh_scroll', None)
                if _refresh is not None:
                    self.after_idle(_refresh)

        def _toggle(_e=None):
            _set_open(not state['open'])
        for w in (hdr, ar_l, t_l):
            w.bind('<Button-1>', _toggle)

        handle = SimpleNamespace(
            name=title, frame=g, hdr=hdr, body=body,
            arrow=arrow, arrow_label=ar_l, title_label=t_l,
            set_open=_set_open,
            is_open=lambda: state['open'])
        self._acc_groups[title] = handle
        return body
