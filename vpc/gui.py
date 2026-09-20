"""Disc VPC 01 - Tk GUI, генерируется из реестра эффектов.

Секции, слайдеры, чекбоксы, тултипы и словарь cfg - всё выводится из
`registry.EFFECTS`. Добавление нового эффекта в реестр делает его видимым
в GUI автоматически - никаких изменений здесь не требуется.

Поддерживаемые возможности:
  * Тултип / всплывашка [?] на каждой метке и слайдере - использует поле
    `tooltip` из EffectSpec / ParamSpec.
  * Переопределение "always-on" для каждого эффекта - у аккордеон-блока
    каждого эффекта есть чекбокс `always` + слайдер интенсивности, которые
    обходят его триггеры.
  * Режим разрешения: preset / source / custom.
  * Блок формульного эффекта - тот же механизм реестра, со свободным полем
    Entry для выражения.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
from PIL import Image, ImageTk

from vpc.registry import EFFECTS, default_cfg, bi
from vpc.render.quality import QUALITY_PRESETS
from vpc.paths import presets_path, temp_preview_path
from vpc.version import __version__
from vpc.render.preview_player import PreviewPlayer
from vpc.ui.theme import (C_SILVER, C_DARK_GRAY, C_BLACK, C_WHITE, C_TITLE_BAR, C_TEXT, C_BLUE_LIGHT, C_GREEN_DOT, C_BSOD_BG)
from vpc.ui.tooltip import Tooltip
from vpc.ui.builder import PanelBuilderMixin
from vpc.ui.widgets import WidgetPrimitivesMixin
from vpc.ui.color import ColorPanelMixin
from vpc.ui.cutlogic import CutLogicMixin
from vpc.ui.effects import EffectsAccordionMixin
from vpc.ui.export import ExportPanelMixin
from vpc.ui.formula import FormulaPanelMixin
from vpc.ui.fxregion import FxRegionMixin
from vpc.ui.mystery import MysteryPanelMixin
from vpc.ui.nav import EffectsNavMixin
from vpc.ui.render import RenderControlMixin
from vpc.ui.subtitles import SubtitleEditorMixin

try:
    import sounddevice as _sd
    import soundfile as _sf
    _AUDIO_OK = True
except Exception:
    _AUDIO_OK = False

try:
    cv2.setLogLevel(0)
except Exception:
    pass

# ── Встроенные пресеты ─────────────────────────────────────────────────
# Только одна запись: Empty. Все эффекты выключены, все слайдеры на 0,
# mystery обнулён, silence_mode = none. Всё остальное подставляется из
# default_cfg(). Пользовательские пресеты, созданные через UI, живут
# рядом с этой записью в presets.json (с builtin=False).
EMPTY_PRESET_NAME = 'Empty'
PRESETS = {
    EMPTY_PRESET_NAME: {},
}






# ── палитра BSOD (вкладка FORMULA) ───────────────────────────────────────
# Классический синий экран Win9x - высокая контрастность, моноширинный
# шрифт. Используется, когда стандартная серебристая тема Win95 слишком
# мягкая, чтобы читать код на её фоне.


# ────────────────────────────────────────────────────────────────────────
class MainGUI(FxRegionMixin, CutLogicMixin, EffectsNavMixin, RenderControlMixin, ColorPanelMixin, EffectsAccordionMixin, MysteryPanelMixin, FormulaPanelMixin, ExportPanelMixin, SubtitleEditorMixin, WidgetPrimitivesMixin, PanelBuilderMixin, tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f'Disc VPC 01  v{__version__}')
        # Ограничиваем начальный размер экраном, чтобы окно не открывалось больше
        # дисплея (частый случай на ноутбуках / небольших Mac, где фиксированные
        # 1500x900 вылезли бы за границы экрана и скрыли элементы управления).
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        except Exception:
            sw, sh = 1500, 900
        self._plan_layout(sw, sh)
        w, h = min(1500, sw - 80), min(900, sh - 120)
        self.geometry(f'{max(self.MIN_W, w)}x{max(self.MIN_H, h)}')
        self.minsize(self.MIN_W, self.MIN_H)
        self.configure(bg=C_SILVER)
        self.resizable(True, True)
        # Иконка окна (Tk использует iconphoto независимо от ОС - покрывает
        # оконные менеджеры Linux и заголовок Tk на Windows/macOS, где
        # иконка на уровне ОС берётся из бандла/exe). Путь к ресурсу
        # разрешается и для собранного PyInstaller-бандла (sys._MEIPASS),
        # и для рабочей копии из репозитория.
        try:
            base = getattr(sys, '_MEIPASS', None) or os.path.dirname(
                os.path.dirname(os.path.abspath(__file__)))
            ico_png = os.path.join(base, 'CDDRIVE.png')
            if os.path.exists(ico_png):
                self._icon_img = tk.PhotoImage(file=ico_png)
                self.iconphoto(True, self._icon_img)
        except Exception:
            pass

        self.audio_path = ''
        self.video_paths = []
        self.overlay_dir = ''
        self.temp_preview_path = str(temp_preview_path())

        self.progress_var = tk.DoubleVar(value=0)
        # Плеер предпросмотра, синхронизированный по звуку (vpc.render.preview_player).
        # Владеет собственным рабочим потоком и мастер-часами; GUI лишь
        # передаёт кадры в поток Tk и управляет транспортом. Схема синхронизации
        # описана в PreviewPlayer (видео - чистая функция звуковых часов, без дрейфа).
        self._player = None
        self._audio_wav = None
        # Кооперативная отмена: GUI выставляет engine.abort = True из главного
        # потока; рабочий поток это читает. GIL CPython делает обычную запись
        # атрибута атомарной, так что блокировка не нужна.
        self.engine = None
        # Состояние громкости/mute плеера предпросмотра (применяется вживую через плеер).
        self._volume = 0.8
        self._volume_pre_mute = 0.8
        self._muted = False

        self.style = ttk.Style(self)
        self._setup_styles()
        self._setup_vars()
        self._build_ui()
        self._setup_dnd()          # опциональный drag-and-drop (tkinterdnd2)
        self._load_presets_file()
        self._setup_paint_canvas_trace()

    # ─── styles ───
    def _setup_styles(self):
        self.style.theme_use('clam')
        self.option_add('*Font', 'MS_Sans_Serif 10')
        base = {'background': C_SILVER, 'foreground': C_TEXT, 'font': 'MS_Sans_Serif 10'}
        self.style.configure('.', **base)
        self.style.configure('W95.TButton', background=C_SILVER, foreground=C_TEXT,
                             relief='raised', borderwidth=2)
        self.style.map('W95.TButton',
                       background=[('active', '#D6D6D6'), ('disabled', C_SILVER)],
                       relief=[('pressed', 'sunken'), ('active', 'raised')])
        # Узкий вариант для тесных полос (например, строка Copy/Clear лога) -
        # тот же вид Win95, минимальные отступы + меньший шрифт, чтобы не
        # занимать лишнее место по вертикали/горизонтали.
        self.style.configure('W95Thin.TButton', background=C_SILVER,
                             foreground=C_TEXT, relief='raised', borderwidth=1,
                             padding=(2, 0), font=('MS Sans Serif', 8))
        self.style.map('W95Thin.TButton',
                       background=[('active', '#D6D6D6'), ('disabled', C_SILVER)],
                       relief=[('pressed', 'sunken'), ('active', 'raised')])
        self.style.configure('Draft.TButton', background=C_BLUE_LIGHT, foreground=C_TEXT,
                             relief='raised', borderwidth=2, font=('MS Sans Serif', 10, 'bold'))
        self.style.configure('Preview.TButton', background='#D0EED0', foreground=C_TEXT,
                             relief='raised', borderwidth=2, font=('MS Sans Serif', 10, 'bold'))
        self.style.configure('Stop.TButton', background='#EE8888', foreground=C_WHITE,
                             relief='raised', borderwidth=2, font=('MS Sans Serif', 10, 'bold'))
        self.style.configure('FullRender.TButton', background='#404040', foreground=C_WHITE,
                             relief='raised', borderwidth=3, font=('MS Sans Serif', 11, 'bold'))
        self.style.configure('W95.TFrame', background=C_SILVER, relief='sunken', borderwidth=2)
        self.style.configure('W95.TCheckbutton', background=C_SILVER, foreground=C_TEXT,
                             font=('MS Sans Serif', 10, 'bold'))
        self.style.configure('W95.Horizontal.TScale', background=C_SILVER,
                             troughcolor=C_SILVER, relief='sunken', borderwidth=2)
        self.style.configure('W95.TCombobox', fieldbackground=C_WHITE,
                             background=C_SILVER, foreground=C_TEXT)
        self.style.configure('W95.Horizontal.TProgressbar',
                             background=C_SILVER, troughcolor=C_SILVER,
                             relief='sunken', bordercolor=C_DARK_GRAY,
                             borderwidth=2, thickness=18)
        self.style.configure('green.W95.Horizontal.TProgressbar',
                             foreground=C_TITLE_BAR, background=C_TITLE_BAR)

    # ─── vars ───
    def _setup_vars(self):
        """Tk-переменные создаются из default_cfg() реестра.

        Поверх добавляются вспомогательные переменные состояния (логика
        нарезки, mystery, экспорт, произвольное разрешение, выражение
        формулы, режим одного сегмента).
        """
        self.vars = {}
        self._defaults_all = {}

        # Логика нарезки + анализ звука
        cut_defaults = {
            'chaos_level': 0.6, 'threshold': 1.2, 'transient_thresh': 0.5,
            'min_cut_duration': 0.05, 'scene_buffer_size': 10.0,
            # Развитие во времени. Обе по умолчанию ВЫКЛЮЧЕНЫ, и при нуле
            # рендер идёт ровно так же, как раньше - это гарантия для
            # существующих пресетов.
            'arc_enabled': False, 'arc_amount': 0.5, 'arc_shape': 'arch',
            'novelty_enabled': False, 'novelty_amount': 0.5,
            # Словарь монтажа. Нули и 'even' = прежнее поведение.
            'verb_reverse': 0.0, 'verb_hold': 0.0, 'verb_ramp': 0.0,
            # Область применения эффектов. 'off' = по всему кадру, как раньше.
            'fx_gate_mode': 'everywhere', 'fx_gate_key_mode': 'dominant',
            'fx_gate_tolerance': 30.0, 'fx_gate_softness': 5.0,
            'fx_gate_r': 0.0, 'fx_gate_g': 255.0, 'fx_gate_b': 0.0,
            'fx_gate_source': 'chroma', 'fx_gate_canvas_data': '',
            'fx_gate_clip_path': '', 'fx_gate_clip_source': 'auto',
            'fx_gate_clip_threshold': 0.5, 'fx_gate_clip_invert': False,
            'fx_gate_clip_playback': 'loop', 'fx_gate_clip_speed': 1.0,
            'use_scene_detect': False, 'snap_to_beat': False, 'snap_tolerance': 0.05,
            'use_manual_bpm': False, 'manual_bpm': 120.0,
            'passthrough_mode': False,
        }
        # Экспорт
        export_defaults = {'fps': 24.0, 'crf': 22.0, 'custom_w': 1280.0, 'custom_h': 720.0}
        # Mystery
        mystery_keys = ('VESSEL', 'ENTROPY_7', 'DELTA_OMEGA', 'STATIC_MIND',
                        'RESONANCE', 'COLLAPSE', 'ZERO', 'FLESH_K', 'DOT')
        mystery_defaults = {f'mystery_{k}': 0.0 for k in mystery_keys}
        # Переключатели "always-on" для каждого mystery-регулятора. По
        # умолчанию False - сохраняет старое поведение побитово идентичным
        # (golden-тесты mystery на это опираются).
        mystery_defaults.update({f'always_mystery_{k}': False
                                 for k in mystery_keys})

        # Значения по умолчанию из реестра
        reg = default_cfg()

        # Переключатели audio-link для каждого эффекта в режиме passthrough.
        # По одной BooleanVar на связанный эффект; по умолчанию False, чтобы
        # существующий аудио-путь оставался побитово идентичным, пока
        # пользователь сам не включит опцию. Ключи `audio_link_<key>` идут
        # через self.vars и, соответственно, через сохранение/загрузку пресетов.
        from vpc.audio.pipeline import EFFECT_AUDIO_COUPLING
        audio_link_defaults = {f'audio_link_{k}': False
                               for k in EFFECT_AUDIO_COUPLING.keys()}

        # Грейд по референсу. Выключен и все регуляторы в нуле: пока режим
        # 'off', ступень в движке даже не строится, и рендер идёт ровно как
        # раньше. Список файлов живёт отдельно от vars (это не одно значение),
        # ровно как video_paths.
        grade_defaults = {
            'grade_mode': 'off',
            'grade_palette': 0.0, 'grade_tone': 0.0, 'grade_light': 0.0,
        }
        self.grade_refs = []

        # Проектор. Пока режим 'off', ступень не строится; значения ручек -
        # рабочая точка для тёмного зала, а не нейтраль.
        emit_defaults = {
            'emit_mode': 'off',
            'emit_black': 14.0, 'emit_gamma': 0.9, 'emit_gain': 150.0,
        }

        defaults = {**cut_defaults, **reg, **export_defaults,
                    **mystery_defaults, **audio_link_defaults,
                    **grade_defaults, **emit_defaults}
        # Составные RGB-списки обрабатываются через *_r/_g/_b ints ниже - убираем ключи-списки
        for compkey in ('fx_ascii_fg', 'fx_ascii_bg', 'fx_overlay_ck_color'):
            defaults.pop(compkey, None)

        for name, val in defaults.items():
            if isinstance(val, bool):
                self.vars[name] = tk.BooleanVar(value=val)
            elif isinstance(val, str):
                self.vars[name] = tk.StringVar(value=val)
            else:
                self.vars[name] = tk.DoubleVar(value=float(val))
        self._defaults_all = dict(defaults)

        # Вспомогательные строковые переменные: silence + режим разрешения + текст формулы
        self.var_silence_mode = tk.StringVar(value='none')
        # Состояние чекбокса hide-color-effects + снапшот, снимаемый при включении
        self.var_hide_color_fx = tk.BooleanVar(value=False)
        self._color_fx_snapshot: dict = {}
        # Снапшот passthrough зеркалит `_color_fx_snapshot`: хранит исходный
        # выбор пользователя для ключей, которые мы принудительно выключаем,
        # пока passthrough включён.
        self._passthrough_snapshot: dict = {}
        # Реестр держателей чекбоксов audio-link, заполняется
        # `_build_effect_block` для каждого спека, чей enable_key есть в
        # `EFFECT_AUDIO_COUPLING`. Трейс passthrough_mode проходит по этому
        # списку, чтобы одним махом показать/скрыть все держатели, когда
        # пользователь включает или выключает passthrough. Каждая запись:
        # (enable_key, holder_frame).
        self._audio_link_holders: list = []
        self.var_resolution_mode = tk.StringVar(value='preset')
        self.var_formula_expr = tk.StringVar(value='frame')
        # Длина превью (в секундах) - только для UI, намеренно НЕ в self.vars,
        # чтобы не проходить через сохранение/загрузку пресетов (избегаем
        # риска несовместимости с уже существующими файлами пресетов).
        # Читается во время рендера через `_get_preview_seconds()`, которая
        # ограничивает диапазоном [1, 90].
        self.var_preview_seconds = tk.IntVar(value=5)
        # Окно отрывка для PREVIEW/EXPORT: начало и конец в секундах или mm:ss.
        # Пустой End = до конца. Только UI, вне пресетов (как preview_seconds).
        self.var_preview_start = tk.StringVar(value='0:00')
        self.var_preview_end = tk.StringVar(value='0:10')
        # Поля качества кодировщика. Выпадающий список Quality - это удобство:
        # выбор пресета записывает crf/export_preset/tune ниже; ручное
        # изменение любого из них переключает список на 'Custom'. Ручное
        # редактирование всегда имеет приоритет.
        self.var_quality_preset = tk.StringVar(value='High')
        self.var_tune = tk.StringVar(value='none')
        # Защита от повторного входа: True, пока пресет Quality пишет три
        # управляемых поля, чтобы их трейсы не отбрасывали список обратно
        # на 'Custom'.
        self._applying_quality = False

        # Переменные отображения для числовых меток слайдеров
        self._display_vars = {}
        for name, dvar in self.vars.items():
            if not isinstance(dvar, tk.DoubleVar):
                continue
            sv = tk.StringVar()
            self._display_vars[name] = sv
            int_keys = {'fps', 'crf', 'fx_ascii_size', 'scene_buffer_size',
                        'custom_w', 'custom_h', 'emit_black', 'emit_gain'}
            int_suffixes = ('_r', '_g', '_b', '_lag', '_iters', '_factor',
                            '_frames', '_softness', '_octaves', '_depth')
            # snap_tolerance - маленькое float-значение (0.01..0.15) - включение
            # `_tolerance` в int_suffixes было багом: оно принудительно
            # округляло отображение слайдера до int(0), и слайдер переставал реагировать.
            float_overrides = {'snap_tolerance'}
            is_int = ((name in int_keys
                       or any(name.endswith(s) for s in int_suffixes))
                      and name not in float_overrides)

            def _make_trace(dv, sv, int_mode):
                def _cb(*_):
                    v = dv.get()
                    sv.set(str(int(round(v))) if int_mode else f'{v:.2f}')
                dv.trace_add('write', _cb)
                _cb()
            _make_trace(dvar, sv, is_int)

    # ─── ui ───
    # Ширина боковой панели зафиксирована: длинные имена файлов НЕ должны
    # расширять колонку, иначе центральная и правая панели сожмутся.
    SIDEBAR_W = 260
    CENTER_MIN_W = 300
    PREVIEW_NOMINAL = (640, 360)
    PREVIEW_CHROME = 44          # рамки и отступы вокруг кадра
    GRID_PAD = 32                # padx колонок в сумме

    def _plan_layout(self, screen_w, screen_h):
        """Фиксированные ширины колонок и размер кадра превью.

        Монитор держит свой размер, а не тянется за содержимым центра. Если
        экран уже суммы колонок, ужимается кадр (с сохранением 16:9), иначе
        он вылез бы за край и обрезался.
        """
        pw, ph = self.PREVIEW_NOMINAL
        usable = max(640, screen_w - 80)
        need = (self.SIDEBAR_W + self.CENTER_MIN_W + pw
                + self.PREVIEW_CHROME + self.GRID_PAD)
        if need > usable:
            pw = max(320, pw - (need - usable))
            pw -= pw % 16
            ph = pw * 9 // 16
        self.PREVIEW = (pw, ph)
        self.RIGHT_W = pw + self.PREVIEW_CHROME
        self.MIN_W = (self.SIDEBAR_W + self.CENTER_MIN_W
                      + self.RIGHT_W + self.GRID_PAD)
        self.MIN_H = 700

    def _build_ui(self):
        # боковая и правая фиксированы, весь запас достаётся центру: иначе
        # широкая вкладка отбирает место у монитора превью
        self.grid_columnconfigure(0, weight=0, minsize=self.SIDEBAR_W)
        self.grid_columnconfigure(1, weight=1, minsize=self.CENTER_MIN_W)
        self.grid_columnconfigure(2, weight=0, minsize=self.RIGHT_W)
        self.grid_rowconfigure(0, weight=1)

        # propagate=False держит ширину, даже если ребёнок просит больше
        sidebar = ttk.Frame(self, style='W95.TFrame', width=self.SIDEBAR_W)
        sidebar.grid(row=0, column=0, padx=(8, 4), pady=8, sticky='nsew')
        sidebar.grid_propagate(False)
        sidebar.pack_propagate(False)
        tk.Frame(sidebar, bg=C_TITLE_BAR, height=28).pack(fill='x')
        tk.Label(sidebar.winfo_children()[-1], text='Disc VPC 01',
                 fg=C_WHITE, bg=C_TITLE_BAR,
                 font=('MS Sans Serif', 10, 'bold')).pack(side='left', padx=6, pady=3)
        self._build_source_files(sidebar)
        self._build_presets_panel(sidebar)
        tk.Frame(sidebar, bg=C_SILVER).pack(fill='both', expand=True)
        rf = tk.Frame(sidebar, bg=C_SILVER)
        rf.pack(fill='x', padx=6, pady=(4, 8))
        self.btn_draft = ttk.Button(rf, text='DRAFT  (5 sec / 480p)',
                                    command=lambda: self.run('draft'),
                                    style='Draft.TButton')
        self.btn_draft.pack(fill='x', pady=2, ipady=4)
        Tooltip(self.btn_draft, bi(
            'Fast rough check: first 5 seconds from the Excerpt start at 480p, '
            'ultrafast. Ignores the Excerpt end. Best for quickly eyeballing effects.',
            'Быстрый черновик: первые 5 секунд от начала отрывка в 480p, ultrafast. '
            'Конец отрывка игнорируется. Удобно быстро глянуть эффекты.'))
        # Окно отрывка: поля Start / End прямо над кнопками PREVIEW/EXPORT,
        # чтобы выбор куска таймлайна визуально был привязан к ним. Пустой
        # End = до конца. Формат: секунды (12.5) или mm:ss (1:05).
        prf = tk.Frame(rf, bg=C_SILVER)
        prf.pack(fill='x', pady=(4, 0))
        tk.Label(prf, text='Excerpt', bg=C_SILVER, fg=C_TEXT,
                 font=('MS Sans Serif', 9, 'bold')).pack(side='left')
        e_end = ttk.Entry(prf, textvariable=self.var_preview_end, width=6,
                          justify='center')
        e_end.pack(side='right')
        tk.Label(prf, text='→', bg=C_SILVER, fg=C_TEXT,
                 font=('MS Sans Serif', 9)).pack(side='right', padx=2)
        e_start = ttk.Entry(prf, textvariable=self.var_preview_start, width=6,
                            justify='center')
        e_start.pack(side='right')
        Tooltip(e_start, bi('Excerpt start (seconds or mm:ss).',
                            'Начало отрывка (секунды или mm:ss).'))
        Tooltip(e_end, bi('Excerpt end - empty = to the end (seconds or mm:ss).',
                          'Конец отрывка - пусто = до конца (секунды или mm:ss).'))
        self.btn_preview = ttk.Button(rf, text='PREVIEW',
                                      command=lambda: self.run('preview'),
                                      style='Preview.TButton')
        self.btn_preview.pack(fill='x', pady=(2, 2), ipady=4)
        Tooltip(self.btn_preview, bi(
            'Render the Excerpt [start → end] with the FULL export settings and play '
            'it in the loop player (not saved to disk). Empty end = to the end. '
            'Subtitles use absolute source timecodes, so only cues inside the excerpt appear.',
            'Рендерит отрывок [начало → конец] с ПОЛНЫМИ настройками экспорта и крутит '
            'в плеере (на диск не сохраняется). Пустой конец = до конца. Субтитры используют '
            'абсолютные таймкоды источника, поэтому в отрывке видны только реплики внутри окна.'))
        self.btn_export_excerpt = ttk.Button(rf, text='EXPORT EXCERPT',
                                             command=lambda: self.run('export'),
                                             style='Preview.TButton')
        self.btn_export_excerpt.pack(fill='x', pady=(0, 2), ipady=4)
        Tooltip(self.btn_export_excerpt, bi(
            'Same as PREVIEW (full quality, Excerpt [start → end]) but saved permanently '
            'to a file you choose. The clip starts at the excerpt start; subtitle cues keep '
            'their absolute source timecodes, so only cues inside the window are burned in.',
            'То же, что PREVIEW (полное качество, отрывок [начало → конец]), но сохраняет '
            'в выбранный файл навсегда. Клип начинается с начала отрывка; субтитры сохраняют '
            'абсолютные таймкоды источника - вшиваются только реплики внутри окна.'))
        self.btn_run_full = ttk.Button(rf, text='RENDER FULL VIDEO',
                                       command=lambda: self.run('final'),
                                       style='FullRender.TButton')
        self.btn_run_full.pack(fill='x', pady=(4, 2), ipady=6)
        Tooltip(self.btn_run_full, bi(
            'Render the WHOLE track at full quality and save to a file you choose. '
            'The Excerpt fields are ignored - all subtitles appear at their timecodes.',
            'Рендерит ВЕСЬ трек в полном качестве и сохраняет в выбранный файл. '
            'Поля отрывка игнорируются - все субтитры на своих таймкодах.'))

        # Центр
        center = ttk.Frame(self, style='W95.TFrame', width=self.CENTER_MIN_W)
        center.grid(row=0, column=1, padx=4, pady=8, sticky='nsew')
        tb_c = tk.Frame(center, bg=C_TITLE_BAR, height=28)
        tb_c.pack(fill='x')
        tk.Label(tb_c, text='Disc VPC 01  -  Effects',
                 fg=C_WHITE, bg=C_TITLE_BAR,
                 font=('MS Sans Serif', 11, 'bold')).pack(side='left', padx=6, pady=3)
        tab_strip = tk.Frame(center, bg=C_SILVER)
        tab_strip.pack(fill='x', padx=2, pady=(2, 0))
        content_host = tk.Frame(center, bg=C_SILVER)
        content_host.pack(fill='both', expand=True, padx=2, pady=2)
        effects_frame = tk.Frame(content_host, bg=C_SILVER)
        export_frame = tk.Frame(content_host, bg=C_SILVER)
        color_frame = tk.Frame(content_host, bg=C_SILVER)
        formula_frame = tk.Frame(content_host, bg=C_BSOD_BG)
        mystery_frame = tk.Frame(content_host, bg=C_SILVER)
        self._center_frames = {
            'EFFECTS': effects_frame,
            'EXPORT': export_frame,
            'COLOR': color_frame,
            'FORMULA': formula_frame,
            'MYSTERY': mystery_frame,
        }
        self._build_effects_accordion(effects_frame)
        self._build_export_panel(export_frame)
        self._build_color_panel(color_frame)
        self._build_formula_panel(formula_frame)
        self._build_mystery_panel(mystery_frame)
        self._active_center_tab = None
        self._center_tab_btns = {}
        self._tab_strip = tab_strip
        for label, key in [('EFFECTS', 'EFFECTS'), ('EXPORT', 'EXPORT'),
                           ('COLOR', 'COLOR'), ('FORMULA', 'FORMULA'),
                           ('[ ? ]', 'MYSTERY')]:
            btn = tk.Button(tab_strip, text=label, bg=C_SILVER, fg=C_TEXT,
                            relief='raised', bd=2, padx=7, pady=2,
                            highlightthickness=0, takefocus=0,
                            font=(self._tab_font, self._tab_size),
                            command=lambda k=key: self._switch_center_tab(k))
            btn.pack(side='left', padx=1, pady=2)
            self._center_tab_btns[key] = btn
        tab_strip.bind('<Configure>', self._fit_tab_strip)
        self._switch_center_tab('EFFECTS')
        self.after_idle(self._fit_tab_strip)

        # Правая панель: монитор превью + транспорт + элементы рендера + лог.
        # Раскладка (сверху вниз):
        #   1) Заголовок
        #   2) Preview Monitor (кадр 640×360)
        #   3) Полоса транспорта: Pause / Mute / Volume / очистка монитора
        #   4) Прогресс-бар рендера
        #   5) CANCEL RENDER (активна только пока идёт рендер)
        #   6) Status Log (кнопка Clear встроена в полосу заголовка
        #      LabelFrame, чтобы не занимать отдельную строку).
        right = ttk.Frame(self, style='W95.TFrame', width=self.RIGHT_W)
        right.grid(row=0, column=2, padx=(4, 8), pady=8, sticky='nsew')
        right.grid_propagate(False)
        right.pack_propagate(False)
        tb2 = tk.Frame(right, bg=C_TITLE_BAR, height=28)
        tb2.pack(fill='x')
        tk.Label(tb2, text='Live Preview & Console',
                 fg=C_WHITE, bg=C_TITLE_BAR,
                 font=('MS Sans Serif', 11, 'bold')).pack(side='left', padx=6, pady=3)
        cr = tk.Frame(right, bg=C_SILVER)
        cr.pack(fill='both', expand=True, padx=2, pady=2)

        # 2) Монитор превью
        pw, ph = self.PREVIEW
        pmon = tk.LabelFrame(cr, text='Preview Monitor (%d×%d)' % (pw, ph),
                             bg=C_SILVER, fg=C_TEXT, bd=2, relief='sunken',
                             font=('MS Sans Serif', 10, 'bold'))
        pmon.pack(fill='x', padx=8, pady=(6, 2))
        cage = tk.Frame(pmon, width=pw + 8, height=ph + 8, bg=C_SILVER)
        cage.pack(padx=4, pady=4)
        cage.pack_propagate(False)
        _blank = ImageTk.PhotoImage(Image.new('RGB', (pw, ph), 'black'))
        self.player_label = tk.Label(cage, image=_blank, bg=C_BLACK, bd=2,
                                     relief='sunken')
        self.player_label.imgtk = _blank
        self.player_label.pack(fill='both', expand=True)

        # 3) Полоса транспорта - одна строка, элементы относятся к плееру
        # предпросмотра (НЕ к рендереру). Отключена, пока не загружено
        # превью; включается/выключается вместе через start_playback /
        # stop_and_clear_playback.
        pc = tk.Frame(cr, bg=C_SILVER)
        pc.pack(fill='x', padx=8, pady=(0, 4))
        self.btn_pause = ttk.Button(pc, text='PAUSE', style='W95.TButton',
                                    width=7, command=self._toggle_pause,
                                    state='disabled')
        self.btn_pause.pack(side='left', padx=(0, 4))
        self.btn_mute = ttk.Button(pc, text='MUTE', style='W95.TButton',
                                   width=7, command=self._toggle_mute,
                                   state='disabled')
        self.btn_mute.pack(side='left', padx=(0, 4))
        tk.Label(pc, text='Vol', bg=C_SILVER, fg=C_TEXT,
                 font=('MS Sans Serif', 9, 'bold')).pack(side='left')
        self.var_volume = tk.DoubleVar(value=80.0)
        self.var_volume.trace_add('write', lambda *_: self._on_volume_change())
        vol = ttk.Scale(pc, from_=0, to=100, variable=self.var_volume,
                        orient=tk.HORIZONTAL, style='W95.Horizontal.TScale')
        vol.pack(side='left', fill='x', expand=True, padx=4)
        self._bind_scale_click_jump(vol)
        self.btn_clear_monitor = ttk.Button(pc, text='X', style='W95.TButton',
                                            width=3,
                                            command=self.stop_and_clear_playback,
                                            state='disabled')
        self.btn_clear_monitor.pack(side='left')

        # 4) Прогресс рендера
        self.progress = ttk.Progressbar(cr, style='green.W95.Horizontal.TProgressbar',
                                        mode='determinate', maximum=100,
                                        variable=self.progress_var)
        self.progress.pack(fill='x', padx=8, pady=(2, 2))

        # 5) Cancel Render - отдельная кнопка на всю ширину, отключена вне
        # рендера. Выставляет engine.abort=True (кооперативная отмена
        # реализована в vpc/render/engine.py). Это НЕ то же самое, что
        # кнопка X в транспорте.
        self.btn_cancel_render = ttk.Button(
            cr, text='CANCEL RENDER',
            command=self.cancel_render,
            style='Stop.TButton', state='disabled')
        self.btn_cancel_render.pack(fill='x', padx=8, pady=(2, 4), ipady=4)

        # 6) Status log - кнопка Clear в тонкой полосе сверху над виджетом
        # Text. Используется настоящий frame (а не place()), чтобы сдвиги
        # раскладки из-за HiDPI / движка темы не могли надвинуть кнопку
        # на содержимое лога.
        cp = tk.LabelFrame(cr, text='Status Log', bg=C_SILVER, fg=C_TEXT,
                           bd=2, relief='sunken', font=('MS Sans Serif', 10, 'bold'))
        cp.pack(fill='both', expand=True, padx=8, pady=(2, 6))
        log_top = tk.Frame(cp, bg=C_SILVER)
        log_top.pack(fill='x', padx=4, pady=(2, 0))
        clr_btn = ttk.Button(log_top, text='Clear', style='W95Thin.TButton',
                             width=6, command=self._clear_log)
        clr_btn.pack(side='right')
        copy_btn = ttk.Button(log_top, text='Copy', style='W95Thin.TButton',
                              width=6, command=self._copy_log)
        copy_btn.pack(side='right', padx=(0, 4))
        Tooltip(copy_btn,
                'Copy the entire log to the clipboard.\n──\n'
                'Скопировать весь лог в буфер обмена.')
        Tooltip(clr_btn, 'Clear the log.\n──\nОчистить лог.')
        self.console = tk.Text(cp, height=6, font=('Courier New', 9),
                               bg=C_WHITE, fg=C_BLACK, bd=2, relief='sunken')
        self.console.pack(fill='both', expand=True, padx=4, pady=(2, 4))

    # ─── файлы источников / пресеты / вкладки ───
    @staticmethod
    def _shorten_name(name: str, width: int = 28) -> str:
        """Обрезает имя файла до `width` символов, ставя многоточие в середине.

        `Some_very_long_song_name_2026_master_v3_final_FINAL.mp3` →
        `Some_very_long…3_final_FINAL.mp3`. Расширение остаётся видимым.
        """
        if len(name) <= width:
            return name
        keep_tail = max(8, width // 2)
        keep_head = width - keep_tail - 1
        return name[:keep_head] + '…' + name[-keep_tail:]

    def _build_source_files(self, parent):
        fp = tk.LabelFrame(parent, text='Source Files', bg=C_SILVER, fg=C_TEXT,
                           bd=2, relief='groove', font=('MS Sans Serif', 10, 'bold'))
        fp.pack(pady=4, padx=6, fill='x')
        ar = tk.Frame(fp, bg=C_SILVER); ar.pack(fill='x', padx=6, pady=(4, 0))
        self._audio_dot = tk.Label(ar, text='●', fg='#AAAAAA', bg=C_SILVER, font=('MS Sans Serif', 12))
        self._audio_dot.pack(side='left', padx=(0, 4))
        # Кэшируется, чтобы режим passthrough мог её отключить: аудиофайл не
        # используется, когда движок извлекает собственную звуковую дорожку
        # исходного видео.
        self._audio_btn = ttk.Button(
            ar, text='Load Audio (WAV / MP3)',
            command=self.sel_audio, style='W95.TButton')
        self._audio_btn.pack(side='left', fill='x', expand=True)
        self.lbl_audio_name = tk.Label(fp, text='- not loaded -',
                                       bg=C_SILVER, fg=C_DARK_GRAY,
                                       font=('Courier New', 9), anchor='w',
                                       wraplength=self.SIDEBAR_W - 30,
                                       justify='left')
        self.lbl_audio_name.pack(fill='x', padx=24, pady=(0, 3))

        # Строка собрана на grid, а не на pack: кнопка сброса появляется только
        # когда материалы есть, а grid_remove()/grid() возвращает её ровно на то
        # же место. На pack пришлось бы переупаковывать и саму кнопку загрузки -
        # side='left' + expand=True забирает всё свободное место раньше, чем
        # успевает встать правый виджет.
        vr = tk.Frame(fp, bg=C_SILVER); vr.pack(fill='x', padx=6, pady=(2, 0))
        vr.grid_columnconfigure(1, weight=1)
        self._video_dot = tk.Label(vr, text='●', fg='#AAAAAA', bg=C_SILVER, font=('MS Sans Serif', 12))
        self._video_dot.grid(row=0, column=0, padx=(0, 4))
        ttk.Button(vr, text='Load Source Video',
                   command=self.sel_video, style='W95.TButton'
                   ).grid(row=0, column=1, sticky='ew')
        self._video_clear_btn = ttk.Button(
            vr, text='X', width=3, style='W95.TButton', command=self.clear_video)
        self._video_clear_btn.grid(row=0, column=2, padx=(4, 0))
        Tooltip(self._video_clear_btn,
                'Remove all loaded sources\nУбрать все загруженные материалы')
        self._video_clear_btn.grid_remove()   # покажется, когда что-то загрузят
        self.lbl_video_name = tk.Label(fp, text='- not loaded -',
                                       bg=C_SILVER, fg=C_DARK_GRAY,
                                       font=('Courier New', 9), anchor='w',
                                       wraplength=self.SIDEBAR_W - 30,
                                       justify='left')
        self.lbl_video_name.pack(fill='x', padx=24, pady=(0, 3))

    def _build_seed_panel(self, parent):
        """Сид рендера - «дубль», а не число.

        Живёт внутри блока пресетов и занимает две строки: у боковой панели
        фиксированная высота, и собственная рамка с заголовком выдавливала
        кнопки рендера за нижний край.

        Модель взаимодействия: отрендерил -> понравилось -> нажал Lock -> дальше
        правишь настройки, а монтаж стоит на месте. Поэтому поле ВСЕГДА
        показывает сид последнего рендера, даже когда замок снят.
        """
        row = tk.Frame(parent, bg=C_SILVER); row.pack(fill='x', padx=4, pady=(2, 0))
        tk.Label(row, text='Seed', bg=C_SILVER, fg=C_TEXT,
                 font=('MS Sans Serif', 8)).pack(side='left', padx=(0, 3))
        self.var_seed_text = tk.StringVar(value='-')
        ent = ttk.Entry(row, textvariable=self.var_seed_text,
                        font=('Courier New', 9), width=10)
        ent.pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='Roll', width=5, style='W95.TButton',
                   command=self._roll_seed).pack(side='left', padx=(3, 0))
        Tooltip(ent, 'Seed of the last render. Edit to reproduce a take.\n'
                     'Сид последнего рендера. Впишите свой, чтобы вернуть дубль.')

        row2 = tk.Frame(parent, bg=C_SILVER); row2.pack(fill='x', padx=4, pady=(1, 3))
        self.var_seed_lock = tk.BooleanVar(value=False)
        cb = ttk.Checkbutton(row2, text='Lock', variable=self.var_seed_lock,
                             style='W95.TCheckbutton')
        cb.pack(side='left')
        Tooltip(cb, 'Locked: every render reuses this seed, so you compare only your edits.\n'
                    'Unlocked: every render is a new take (original behaviour).\n\n'
                    'С замком каждый прогон берёт этот сид - видно только ваши правки.\n'
                    'Без замка каждый прогон - новый дубль (как было раньше).')
        ttk.Button(row2, text='Save', width=6, style='W95.TButton',
                   command=self._save_seed_favourite).pack(side='right')
        self.cmb_seed_fav = ttk.Combobox(row2, state='readonly', width=10,
                                         values=[], font=('Courier New', 8))
        self.cmb_seed_fav.pack(side='right', padx=(0, 3))
        self.cmb_seed_fav.bind('<<ComboboxSelected>>', self._recall_seed_favourite)
        Tooltip(self.cmb_seed_fav, 'Saved seeds / Сохранённые сиды')
        self._seed_favourites: list = []

    def _roll_seed(self):
        from vpc.seed import new_master, fmt
        self.var_seed_text.set(fmt(new_master()))
        # Перекатывать имеет смысл только когда сид закреплён, иначе следующий
        # рендер всё равно возьмёт свой. Ставим замок сами - так кнопка делает
        # то, чего от неё ждут, без второго действия.
        self.var_seed_lock.set(True)

    def _save_seed_favourite(self):
        s = self.var_seed_text.get().strip()
        if not s or s == '-' or s in self._seed_favourites:
            return
        self._seed_favourites.insert(0, s)
        del self._seed_favourites[12:]           # список - удобство, не архив
        self.cmb_seed_fav.configure(values=self._seed_favourites)
        self.log(f'Seed saved: {s}')

    def _recall_seed_favourite(self, _evt=None):
        s = self.cmb_seed_fav.get()
        if s:
            self.var_seed_text.set(s)
            self.var_seed_lock.set(True)         # вернули дубль - значит держим его

    def _build_presets_panel(self, parent):
        pp = tk.LabelFrame(parent, text='Presets', bg=C_SILVER, fg=C_TEXT,
                           bd=2, relief='groove', font=('MS Sans Serif', 10, 'bold'))
        pp.pack(pady=4, padx=6, fill='x')
        lbf = tk.Frame(pp, bg=C_SILVER); lbf.pack(fill='x', padx=4, pady=(4, 2))
        sb = ttk.Scrollbar(lbf, orient='vertical')
        self._presets_listbox = tk.Listbox(
            lbf, height=8, yscrollcommand=sb.set,
            bg=C_WHITE, fg=C_TEXT, selectbackground=C_TITLE_BAR,
            selectforeground=C_WHITE, font=('MS Sans Serif', 9),
            activestyle='none', bd=2, relief='sunken')
        sb.config(command=self._presets_listbox.yview)
        self._presets_listbox.pack(side='left', fill='x', expand=True)
        sb.pack(side='left', fill='y')
        self._presets_listbox.bind('<Double-Button-1>', lambda e: self._load_selected_preset())

        # Три кнопки действий с пресетами в одной строке. С `pack(side='left')`
        # каждая кнопка автоматически подгонялась под текст метки, поэтому на
        # зафиксированной 260px боковой панели 'Save Current' съедала большую
        # часть строки, а 'Delete' сжималась до одного символа. Переход на
        # grid с weight=1 на каждой колонке даёт трём кнопкам ровно треть строки.
        br = tk.Frame(pp, bg=C_SILVER); br.pack(fill='x', padx=4, pady=2)
        for col, (label, cmd) in enumerate([
                ('Load', self._load_selected_preset),
                ('Save', self._save_current_preset),
                ('Delete', self._delete_preset)]):
            ttk.Button(br, text=label, style='W95.TButton', command=cmd
                       ).grid(row=0, column=col, padx=2, sticky='ew')
            br.grid_columnconfigure(col, weight=1, uniform='preset_btns')

        # Второй ряд - обмен пресетами. Один пресет теперь один файл, поэтому
        # поделиться им можно, просто отправив файл из этой папки.
        br2 = tk.Frame(pp, bg=C_SILVER); br2.pack(fill='x', padx=4, pady=(0, 2))
        for col, (label, cmd) in enumerate([
                ('Import...', self._import_preset_file),
                ('Folder', self._open_presets_folder)]):
            ttk.Button(br2, text=label, style='W95.TButton', command=cmd
                       ).grid(row=0, column=col, padx=2, sticky='ew')
            br2.grid_columnconfigure(col, weight=1, uniform='preset_btns2')
        self._build_seed_panel(pp)
        self._active_preset_label = tk.Label(pp, text='Active: -',
                                             bg=C_SILVER, fg=C_DARK_GRAY,
                                             font=('MS Sans Serif', 8))
        self._active_preset_label.pack(anchor='w', padx=6, pady=(0, 4))

    # Ступени сжатия полосы вкладок: отступы и кегль. Идём сверху вниз и
    # берём первую, при которой всё влезает. Нужно не ради пятой вкладки (она
    # помещается и на первой ступени), а ради других систем: на маке и в
    # линуксе метрики системного шрифта другие, и жёстко подобранные под
    # Windows отступы там вылезли бы за край.
    # (padx, кегль); ступени нужны для чужих систем, где метрики шрифта другие
    _TAB_STEPS = ((7, 9), (5, 9), (4, 8), (2, 8), (1, 7), (0, 7))
    _TAB_BTN_CHROME = 6          # bd 2+2 и pack padx 1+1
    _tab_font = 'MS Sans Serif'
    _tab_size = 9

    def _fit_tab_strip(self, _evt=None):
        """Поджимает вкладки, пока полоса не перестанет вылезать за край.

        Ширина считается по метрикам шрифта, а не примеркой ступеней на живых
        виджетах: примерка перерисовывала полосу на каждом шаге, и это было
        видно глазом.
        """
        strip = getattr(self, '_tab_strip', None)
        if strip is None or not self._center_tab_btns:
            return
        avail = strip.winfo_width()
        if avail <= 1 or getattr(self, '_tab_fit_avail', None) == avail:
            return

        import tkinter.font as tkfont
        btns = list(self._center_tab_btns.values())
        labels = [b.cget('text') for b in btns]
        px, size = self._TAB_STEPS[-1]
        for step_px, step_size in self._TAB_STEPS:
            f = tkfont.Font(family=self._tab_font, size=step_size, weight='bold')
            need = sum(f.measure(t) + 2 * step_px + self._TAB_BTN_CHROME
                       for t in labels)
            if need <= avail:
                px, size = step_px, step_size
                break

        if size == self._tab_size and px == getattr(self, '_tab_padx', None):
            self._tab_fit_avail = avail
            return
        self._tab_size, self._tab_padx = size, px
        for b in btns:
            bold = b.cget('relief') == 'sunken'
            b.configure(padx=px, font=(self._tab_font, size,
                                       'bold') if bold else
                        (self._tab_font, size))
        self._tab_fit_avail = avail

    def _switch_center_tab(self, key):
        if self._active_center_tab == key:
            return
        if self._active_center_tab:
            self._center_frames[self._active_center_tab].pack_forget()
            prev = self._center_tab_btns.get(self._active_center_tab)
            if prev:
                prev.configure(bg=C_SILVER, relief='raised',
                               font=(self._tab_font, self._tab_size))
        self._center_frames[key].pack(fill='both', expand=True)
        self._active_center_tab = key
        ab = self._center_tab_btns.get(key)
        if ab:
            ab.configure(bg='#B8C8E8', relief='sunken',
                         font=(self._tab_font, self._tab_size, 'bold'))

    # ─── выбор файлов ───
    def sel_audio(self):
        p = filedialog.askopenfilename(filetypes=[('Audio', '*.mp3 *.wav')])
        if p:
            self.audio_path = p
            self.lbl_audio_name.configure(
                text=self._shorten_name(os.path.basename(p)))
            Tooltip(self.lbl_audio_name, p)
            self._audio_dot.configure(fg=C_GREEN_DOT)

    # ─── материалы: одна точка правды для подписей ───
    def _refresh_video_label(self):
        """Приводит подпись, тултип, индикатор и кнопку ✕ к self.video_paths.

        Раньше эти строки дублировались в sel_video и в обработчике
        drag-and-drop, и сброс стал бы третьей копией, которая рано или поздно
        разъехалась бы с остальными. Теперь состояние одно, а отображение
        всегда пересчитывается из него.
        """
        lbl = getattr(self, 'lbl_video_name', None)
        if lbl is None:
            return
        n = len(self.video_paths)
        if n:
            lbl.configure(text=self._shorten_name(os.path.basename(self.video_paths[0]))
                               if n == 1 else f'{n} files loaded')
            Tooltip(lbl, self.video_paths[0] if n == 1 else '\n'.join(self.video_paths))
            self._video_dot.configure(fg=C_GREEN_DOT)
        else:
            lbl.configure(text='- not loaded -')
            Tooltip(lbl, '')            # пустой текст = подсказка не всплывает
            self._video_dot.configure(fg='#AAAAAA')
        btn = getattr(self, '_video_clear_btn', None)
        if btn is not None:
            if n:
                btn.grid()
            else:
                btn.grid_remove()

    def _refresh_overlay_label(self):
        """То же самое для папки оверлеев."""
        lbl = getattr(self, 'lbl_overlay_dir', None)
        if lbl is None:
            return
        if self.overlay_dir:
            lbl.configure(text=os.path.basename(self.overlay_dir))
            Tooltip(lbl, self.overlay_dir)
        else:
            lbl.configure(text='No folder selected')
            Tooltip(lbl, '')
        btn = getattr(self, '_overlay_clear_btn', None)
        if btn is not None:
            if self.overlay_dir:
                btn.grid()
            else:
                btn.grid_remove()

    def clear_video(self):
        """Убирает разом все загруженные видео и картинки."""
        if not self.video_paths:
            return
        n = len(self.video_paths)
        self.video_paths = []
        self._refresh_video_label()
        self.log(f'Sources cleared ({n} file(s) removed)')

    def clear_overlays(self):
        """Отвязывает папку оверлеев."""
        if not self.overlay_dir:
            return
        self.overlay_dir = ''
        self._refresh_overlay_label()
        self.log('Overlay folder cleared')

    def sel_video(self):
        from vpc.render.source import IMAGE_EXTS
        _vid = '*.mp4 *.mov *.mkv *.avi *.wmv *.flv *.mpg *.mpeg'
        _img = ' '.join(sorted('*' + e for e in IMAGE_EXTS))
        ps = filedialog.askopenfilenames(
            title='Select Source(s) - video or photo',
            filetypes=[('Media (video + photo)', f'{_vid} {_img}'),
                       ('Video', _vid),
                       ('Images', _img),
                       ('All files', '*.*')])
        if ps:
            self.video_paths = list(ps)
            self._refresh_video_label()

    def sel_ov(self):
        p = filedialog.askdirectory()
        if p:
            self.overlay_dir = p
            self._refresh_overlay_label()

    # ─── drag-and-drop ───
    def _setup_dnd(self):
        """Включает загрузку файлов перетаскиванием через tkinterdnd2 (опционально).

        Деградирует полностью: если пакета или его нативного tkdnd-бинарника
        нет (например, сборка без него), приложение работает как раньше, файлы
        загружаются через обычные кнопки. Зоны сброса - слоты видео/аудио/
        оверлея, но файл, брошенный на любую из них, классифицируется по
        расширению, так что точная цель не важна.
        """
        try:
            from tkinterdnd2 import TkinterDnD, DND_FILES
            # Загружаем Tcl-пакет tkdnd в этот (обычный tk.Tk) интерпретатор.
            TkinterDnD._require(self)
        except Exception:
            return

        targets = []
        for name in ('lbl_video_name', 'lbl_audio_name', 'lbl_overlay_dir'):
            w = getattr(self, name, None)
            if w is None:
                continue
            # Регистрируем и строку (более крупную цель), и саму метку.
            for tgt in (getattr(w, 'master', None), w):
                if tgt is not None and tgt not in targets:
                    targets.append(tgt)
        for tgt in targets:
            try:
                tgt.drop_target_register(DND_FILES)
                tgt.dnd_bind('<<Drop>>', self._on_dnd_drop)
            except Exception:
                pass

    def _on_dnd_drop(self, event):
        try:
            paths = list(self.tk.splitlist(event.data))
        except Exception:
            paths = [event.data] if getattr(event, 'data', None) else []
        self._handle_dropped_paths([p for p in paths if p])
        return getattr(event, 'action', 'copy')

    def _handle_dropped_paths(self, paths):
        """Классифицирует брошенные пути по расширению и раскладывает по слотам,
        повторяя sel_video / sel_audio / sel_ov (метки, тултипы, статус-точки)."""
        try:
            from vpc.render.source import IMAGE_EXTS
            img_exts = {e.lower() for e in IMAGE_EXTS}
        except Exception:
            img_exts = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.tga', '.webp'}
        vid_exts = {'.mp4', '.mov', '.mkv', '.avi', '.wmv', '.flv',
                    '.mpg', '.mpeg', '.webm', '.m4v'}
        aud_exts = {'.mp3', '.wav', '.flac', '.ogg', '.m4a', '.aac'}

        new_vids, new_audio, new_folder = [], None, None
        for p in paths:
            if os.path.isdir(p):
                new_folder = p
                continue
            ext = os.path.splitext(p)[1].lower()
            if ext in vid_exts or ext in img_exts:
                new_vids.append(p)
            elif ext in aud_exts:
                new_audio = p

        if new_vids:
            merged = list(self.video_paths)
            for v in new_vids:
                if v not in merged:
                    merged.append(v)
            self.video_paths = merged
            self._refresh_video_label()

        if new_audio:
            self.audio_path = new_audio
            self.lbl_audio_name.configure(
                text=self._shorten_name(os.path.basename(new_audio)))
            Tooltip(self.lbl_audio_name, new_audio)
            self._audio_dot.configure(fg=C_GREEN_DOT)

        if new_folder:
            self.overlay_dir = new_folder
            self._refresh_overlay_label()

    # ─── конфиг + I/O пресетов ───
    def get_current_config(self):
        cfg = {}
        for name, var in self.vars.items():
            try:
                cfg[name] = var.get()
            except Exception:
                cfg[name] = self._defaults_all.get(name)

        cfg['scene_buffer_size'] = int(cfg.get('scene_buffer_size', 10))
        cfg['fps'] = int(cfg.get('fps', 24))
        cfg['crf'] = int(cfg.get('crf', 22))
        cfg['fx_ascii_size'] = int(cfg.get('fx_ascii_size', 12))
        cfg['custom_w'] = int(cfg.get('custom_w', 1280))
        cfg['custom_h'] = int(cfg.get('custom_h', 720))

        cfg['resolution'] = self.res_combo.get() if hasattr(self, 'res_combo') else '720p'
        cfg['resolution_mode'] = self.var_resolution_mode.get()
        cfg['export_preset'] = self.preset_enc_combo.get() if hasattr(self, 'preset_enc_combo') else 'medium'
        cfg['video_codec'] = self.fmt_combo.get() if hasattr(self, 'fmt_combo') else 'H.264 (MP4)'
        cfg['tune'] = self.var_tune.get() if hasattr(self, 'var_tune') else 'none'
        cfg['quality_preset'] = (self.var_quality_preset.get()
                                 if hasattr(self, 'var_quality_preset') else 'Custom')
        cfg['silence_mode'] = self.var_silence_mode.get()
        # Референсы грейда - список путей, поэтому мимо self.vars (как
        # video_paths). В пресет попадают, чтобы вид переносился вместе с ним.
        cfg['grade_refs'] = list(self.grade_refs)
        cfg['grade_mode'] = self._grade_mode_key(cfg.get('grade_mode', 'off'))

        cfg['fx_ascii_fg'] = [int(cfg.pop('fx_ascii_fg_r', 0)),
                              int(cfg.pop('fx_ascii_fg_g', 255)),
                              int(cfg.pop('fx_ascii_fg_b', 0))]
        cfg['fx_ascii_bg'] = [int(cfg.pop('fx_ascii_bg_r', 0)),
                              int(cfg.pop('fx_ascii_bg_g', 0)),
                              int(cfg.pop('fx_ascii_bg_b', 0))]
        cfg['fx_overlay_ck_color'] = [int(cfg.pop('fx_overlay_ck_r', 0)),
                                       int(cfg.pop('fx_overlay_ck_g', 255)),
                                       int(cfg.pop('fx_overlay_ck_b', 0))]

        _mystery_keys = ('VESSEL', 'ENTROPY_7', 'DELTA_OMEGA',
                         'STATIC_MIND', 'RESONANCE', 'COLLAPSE',
                         'ZERO', 'FLESH_K', 'DOT')
        cfg['mystery'] = {k: float(cfg.pop(f'mystery_{k}', 0.0))
                          for k in _mystery_keys}
        cfg['mystery_always'] = {k: bool(cfg.pop(f'always_mystery_{k}', False))
                                 for k in _mystery_keys}
        return cfg

    def apply_preset(self, name):
        # Пропускаем запись, если значение уже совпадает - каждый var.set
        # вызывает все зарегистрированные trace (переключение вложенных
        # блоков эффекта, каскадное затенение зависимостей, обновление
        # скролла), поэтому лишние записи заставляли дважды обходить
        # каждый блок эффекта без видимых изменений.
        def _set_if_changed(var, new_val):
            try:
                if var.get() != new_val:
                    var.set(new_val)
            except Exception:
                try: var.set(new_val)
                except Exception: pass

        # Сначала сброс к значениям по умолчанию
        for k, v in self._defaults_all.items():
            if k in self.vars:
                _set_if_changed(self.vars[k], v)
        # Пустой пресет = всё выключено + silence none.
        if name == EMPTY_PRESET_NAME:
            for spec in EFFECTS:
                if spec.enable_key in self.vars:
                    _set_if_changed(self.vars[spec.enable_key], False)
        _set_if_changed(self.var_silence_mode, 'none')
        _set_if_changed(self.var_resolution_mode, 'preset')
        # Применяем переопределения
        for key, val in PRESETS.get(name, {}).items():
            if key in self.vars:
                _set_if_changed(self.vars[key], val)
        self._sync_formula_editor_from_var()
        self.log(f"Preset '{name}' loaded.")

    @property
    def _store(self):
        """Папка с пресетами. Создаётся один раз за сессию.

        Старый общий presets.json передаётся хранилищу как legacy: при первом
        обращении он разбирается на отдельные файлы, а сам переименовывается
        в .bak - пользовательская работа не теряется даже при сбое разбора.
        """
        st = getattr(self, '_preset_store', None)
        if st is None:
            from vpc.preset_store import PresetStore
            from vpc.paths import presets_dir
            st = PresetStore(presets_dir(), legacy_file=presets_path(),
                             log=self.log)
            self._preset_store = st
        return st

    def _load_presets_file(self):
        """Читает ВСЕ файлы пресетов из папки, а не один общий json."""
        from vpc.paths import bundled_starters_dir
        self._store.seed_starters(bundled_starters_dir())
        self._user_presets = self._store.load_all()

        # Empty-пресет должен быть всегда: с него начинается чистый лист.
        if not any(p.get('name') == EMPTY_PRESET_NAME for p in self._user_presets):
            self.res_combo.set('720p')
            self.preset_enc_combo.set('medium')
            self.apply_preset(EMPTY_PRESET_NAME)
            self._store.save(EMPTY_PRESET_NAME, self.get_current_config(),
                             builtin=True)
            self._user_presets = self._store.load_all()

        self._refresh_presets_listbox()
        if self._user_presets:
            self._presets_listbox.selection_set(0)
            self._load_selected_preset()

    def _reload_presets(self, select_name: str | None = None):
        """Перечитывает папку и по возможности возвращает выделение на имя."""
        self._user_presets = self._store.load_all()
        self._refresh_presets_listbox()
        if select_name:
            for i, e in enumerate(self._user_presets):
                if e['name'] == select_name:
                    self._presets_listbox.selection_clear(0, tk.END)
                    self._presets_listbox.selection_set(i)
                    self._presets_listbox.see(i)
                    break

    def _import_preset_file(self):
        """Забирает присланный файл в папку. Понимает и пачку, и одиночный."""
        paths = filedialog.askopenfilenames(
            title='Import preset(s) / Импорт пресетов',
            filetypes=[('Preset', '*.json'), ('All files', '*.*')])
        if not paths:
            return
        total = 0
        for p in paths:
            total += self._store.import_file(p)
        if total:
            self._reload_presets()
            self.log(f'Imported {total} preset(s)')
        else:
            self.log('Nothing imported: file has no presets inside')

    def _open_presets_folder(self):
        """Открывает папку в проводнике - оттуда пресеты и раздают."""
        import subprocess
        folder = str(self._store.folder)
        try:
            if sys.platform == 'win32':
                os.startfile(folder)
            elif sys.platform == 'darwin':
                subprocess.Popen(['open', folder])
            else:
                subprocess.Popen(['xdg-open', folder])
        except Exception as e:
            self.log(f'Could not open folder: {e}')
        self.log(f'Presets folder: {folder}')

    def _refresh_presets_listbox(self):
        self._presets_listbox.delete(0, tk.END)
        for entry in self._user_presets:
            disp = f"[B] {entry['name']}" if entry.get('builtin') else entry['name']
            self._presets_listbox.insert(tk.END, disp)

    # Значения, переименованные между версиями. Пресет, сохранённый старой
    # сборкой, иначе положил бы в комбо вариант, которого в списке уже нет -
    # и пользователь увидел бы пустое или чужое поле.
    _LEGACY_VALUES = {
        'fx_gate_mode':     {'off': 'everywhere',
                             'inside': 'foreground', 'outside': 'background'},
        'fx_gate_key_mode': {'none': 'dominant'},
        # Движок хранит короткое имя режима, в списке оно подписано полнее.
        'grade_mode':       {'whole': 'whole track', 'along': 'along track'},
    }

    def _normalise_legacy(self, cfg: dict) -> dict:
        out = dict(cfg)
        for key, mapping in self._LEGACY_VALUES.items():
            v = out.get(key)
            if v in mapping:
                out[key] = mapping[v]
        return out

    def apply_preset_config(self, cfg, name):
        # СНАЧАЛА сбрасываем все переменные к дефолтам реестра, потом
        # накладываем сохранённый конфиг. Без этого любой ключ, которого
        # нет в `cfg`, сохраняет то, что сейчас в UI - так пресет, сохранённый
        # старой сборкой (без новых ключей fx_viz_*/_drive/_gate/_react),
        # незаметно оставлял бы включёнными старые эффекты и старую
        # разводку audio-drive/gate. Это тот самый класс багов "появляются
        # эффекты, которые я не включал, а правки влияют не на то".
        # Встроенный `apply_preset` уже делает сброс первым; этот путь
        # должен ему соответствовать, чтобы сохранённый конфиг полностью
        # определял состояние.
        cfg = self._normalise_legacy(cfg)
        for k, v in self._defaults_all.items():
            if k in self.vars:
                try:
                    self.vars[k].set(v)
                except Exception:
                    pass
        for k, v in cfg.items():
            if k in self.vars:
                try:
                    self.vars[k].set(v)
                except Exception:
                    pass
        # Распаковка составных RGB
        for compkey, prefix in (('fx_ascii_fg', 'fx_ascii_fg_'),
                                ('fx_ascii_bg', 'fx_ascii_bg_'),
                                ('fx_overlay_ck_color', 'fx_overlay_ck_')):
            if compkey in cfg:
                vals = cfg[compkey]
                for letter, idx in (('r', 0), ('g', 1), ('b', 2)):
                    self.vars[prefix + letter].set(vals[idx])
        if 'mystery' in cfg:
            for k, v in cfg['mystery'].items():
                key = f'mystery_{k}'
                if key in self.vars:
                    self.vars[key].set(v)
        # Восстанавливаем флаги "always". Старые пресеты созданы до
        # появления этого поля, поэтому отсутствующие записи по умолчанию
        # False (поведение для совместимости).
        if 'mystery_always' in cfg:
            for k, v in cfg['mystery_always'].items():
                key = f'always_mystery_{k}'
                if key in self.vars:
                    self.vars[key].set(bool(v))
        # Референсы грейда идут мимо self.vars (это список), поэтому
        # восстанавливаются отдельно. Отсутствие ключа = пустой список, а не
        # "оставить как есть": пресет должен полностью определять состояние,
        # иначе референсы от прошлого пресета молча утекли бы в новый.
        self.grade_refs = [str(q) for q in (cfg.get('grade_refs') or [])]
        self._refresh_grade_refs()
        self.var_silence_mode.set(cfg.get('silence_mode', 'none'))
        self.var_resolution_mode.set(cfg.get('resolution_mode', 'preset'))
        self._sync_formula_editor_from_var()
        self.res_combo.set(cfg.get('resolution', '720p'))
        self.preset_enc_combo.set(cfg.get('export_preset', 'medium'))
        if hasattr(self, 'fmt_combo') and cfg.get('video_codec'):
            self.fmt_combo.set(cfg['video_codec'])
        # Выпадающие списки Tune + Quality. Применяем tune из cfg (по
        # умолчанию 'none', если отсутствует - старые пресеты созданы до
        # появления этого поля). Затем доверяем сохранённой метке
        # quality_preset, если она есть, иначе выводим её заново из тройки
        # (crf, export_preset, tune). Применяем через guard, чтобы trace
        # не конфликтовали друг с другом.
        if hasattr(self, 'var_tune'):
            self._applying_quality = True
            try:
                self.var_tune.set(cfg.get('tune', 'none') or 'none')
            finally:
                self._applying_quality = False
        if hasattr(self, 'var_quality_preset'):
            saved_label = cfg.get('quality_preset')
            if saved_label and saved_label in QUALITY_PRESETS:
                self.var_quality_preset.set(saved_label)
            else:
                self._refresh_quality_label()
        self.log(f"Preset '{name}' loaded.")

    def _load_selected_preset(self):
        sel = self._presets_listbox.curselection()
        if not sel:
            return
        entry = self._user_presets[sel[0]]
        self.apply_preset_config(entry['config'], entry['name'])
        self._active_preset_label.configure(text=f"Active: {entry['name']}")

    def _save_current_preset(self):
        name = simpledialog.askstring('Save Preset', 'Preset name:', parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        names_lower = [p['name'].lower() for p in self._user_presets]
        if name.lower() in names_lower:
            if not messagebox.askyesno('Overwrite?', f"Preset '{name}' exists. Overwrite?",
                                       parent=self):
                return
        cfg = self.get_current_config()
        self._store.save(name, cfg, builtin=False)
        self._reload_presets(select_name=name)
        self._active_preset_label.configure(text=f'Active: {name}')

    def _delete_preset(self):
        sel = self._presets_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        name = self._user_presets[idx]['name']
        if not messagebox.askyesno('Delete Preset', f"Delete '{name}'?", parent=self):
            return
        self._store.delete(self._user_presets[idx].get('path'))
        self._user_presets = self._store.load_all()
        self._refresh_presets_listbox()
        if self._user_presets:
            self._presets_listbox.selection_set(min(idx, len(self._user_presets) - 1))
        cur = self._active_preset_label.cget('text')
        if cur == f'Active: {name}':
            self._active_preset_label.configure(text='Active: -')

    # ─── помощники лога ───
    def _clear_log(self):
        self.console.delete('1.0', tk.END)

    def _copy_log(self):
        """Копирует весь лог статуса в буфер обмена."""
        text = self.console.get('1.0', tk.END).rstrip('\n')
        self.clipboard_clear()
        self.clipboard_append(text)
        self.log('Log copied to clipboard.')

    def log(self, msg):
        self.console.insert(tk.END, f'[{time.strftime("%H:%M:%S")}] > {msg}\n')
        self.console.see(tk.END)

    # ─── подстройка FPS под источник ───
    def _fps_match_source(self):
        """Определяет родной FPS загруженного исходного видео и применяет его.

        Аккуратно ничего не делает (+ лог), если видео ещё не загружено или
        поток не открывается. Использует OpenCV напрямую, поэтому дёшево и
        не затрагивает путь рендера движка.
        """
        if not self.video_paths:
            self.log('Match FPS: no source video loaded yet.')
            return
        import cv2
        from vpc.render.source import is_image
        video_only = [p for p in self.video_paths if not is_image(p)]
        if not video_only:
            self.log('Match FPS: no video source loaded (photos have no FPS).')
            return
        src_path = video_only[0]
        cap = cv2.VideoCapture(src_path)
        try:
            if not cap.isOpened():
                self.log(f'Match FPS: could not open '
                         f'{os.path.basename(src_path)}.')
                return
            src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        finally:
            cap.release()
        if src_fps <= 0.0:
            self.log('Match FPS: source reports zero/unknown FPS.')
            return
        # Округляем до целого - конвейер экспорта ожидает int. В логе
        # показываем исходное значение, чтобы было видно, что округлилось.
        rounded = int(round(src_fps))
        self.vars['fps'].set(float(rounded))
        if hasattr(self, 'fps_combo'):
            self.fps_combo.set(str(rounded))
        self.log(f'Match FPS: source {src_fps:.3f} → output {rounded} fps.')

    # ─── транспорт (плеер превью) ───
    def _apply_player_volume(self):
        """Передаёт эффективную (с учётом mute) громкость живому плееру."""
        if self._player is not None:
            self._player.set_volume(0.0 if self._muted else self._volume)

    def _on_volume_change(self):
        """Колбэк слайдера громкости - применяется к плееру на лету (аудио-
        колбэк читает gain на каждый блок). Движение слайдера также неявно
        снимает mute (как у любого другого медиаплеера)."""
        v = max(0.0, min(1.0, self.var_volume.get() / 100.0))
        if self._muted and v > 0.0:
            self._muted = False
            self.btn_mute.configure(text='MUTE')
        self._volume = v
        if not self._muted:
            self._volume_pre_mute = v
        self._apply_player_volume()

    def _toggle_pause(self):
        if self._player is None:
            return
        if self._player.toggle_pause():
            self.btn_pause.configure(text='PLAY')
        else:
            self.btn_pause.configure(text='PAUSE')

    def _toggle_mute(self):
        if self._muted:
            # Если пользователь вручную дотащил слайдер до 0 *перед*
            # нажатием MUTE, _volume_pre_mute равен 0, и UNMUTE молча
            # оставил бы слайдер на 0 (выглядит как баг). Ставим разумное
            # значение по умолчанию.
            restore = self._volume_pre_mute if self._volume_pre_mute > 0.01 else 0.8
            self._muted = False
            self._volume = restore
            # Установка var_volume вызывает _on_volume_change, который
            # заново применяет громкость к плееру.
            self.var_volume.set(restore * 100.0)
            self.btn_mute.configure(text='MUTE')
        else:
            self._volume_pre_mute = self._volume
            self._muted = True
            self._volume = 0.0
            self.btn_mute.configure(text='UNMUTE')
            self._apply_player_volume()

    # ─── воспроизведение ───
    # Задержка между stop_and_clear_playback() и повторным открытием
    # захвата / перезапуском потоков. Даёт ОС момент на освобождение
    # предыдущего файлового хендла temp preview перед повторным чтением
    # (особенно на Windows, где ещё замапленный файл может отказать в
    # новом открытии VideoCapture). Эмпирически 150мс достаточно.
    _PLAYBACK_RESTART_MS = 150

    def start_playback(self, path):
        """Двухфазный запуск.

        Фаза 1 синхронно в Tk: остановить предыдущее воспроизведение.
        Фаза 2 через `after()`, чтобы пауза на устакивание не морозила GUI.
        """
        self.stop_and_clear_playback()
        self.after(self._PLAYBACK_RESTART_MS,
                   lambda: self._start_playback_phase2(path))

    def _extract_preview_wav(self, path):
        """Извлекает аудио клипа во временный PCM wav для мастер-часов.

        soundfile не умеет читать mp4 напрямую, а плееру с аудио-мастерингом
        нужен сырой PCM. Возвращает путь к wav или None (беззвучное превью
        при ошибке)."""
        wav_fd, wav_path = tempfile.mkstemp(suffix='.wav')
        os.close(wav_fd)
        try:
            from vpc.render.sink import ffmpeg_bin
            _ff = ffmpeg_bin()
            subprocess.run(
                [_ff, '-y', '-i', path, '-vn', '-acodec', 'pcm_s16le',
                 '-ar', '44100', '-ac', '2', wav_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            return wav_path
        except Exception as e:
            self.log(f'WARNING: audio extract failed ({e}); preview will be silent.')
            try: os.remove(wav_path)
            except OSError: pass
            return None

    def _start_playback_phase2(self, path):
        self._audio_wav = self._extract_preview_wav(path) if _AUDIO_OK else None
        self._player = PreviewPlayer(
            path, on_frame=self._present_frame, size=self.PREVIEW,
            wav_path=self._audio_wav, log=self.log)
        self._player.set_volume(0.0 if self._muted else self._volume)
        if not self._player.start():
            self._player = None
            self._cleanup_preview_wav()
            return
        self.log('Playback started (audio-synced, looping).')
        # Включаем элементы транспорта. Mute/Volume имеют смысл только
        # если доступен аудио-бэкенд (sounddevice + soundfile).
        self.btn_pause.configure(state='normal', text='PAUSE')
        self.btn_clear_monitor.configure(state='normal')
        self.btn_mute.configure(state=('normal' if _AUDIO_OK else 'disabled'),
                                text='MUTE')

    def _present_frame(self, rgb):
        """Колбэк рабочего потока плеера: собирает Tk-изображение и
        передаёт его в поток GUI. Сборка PhotoImage вне потока Tk сохраняет
        отзывчивость интерфейса; в основном потоке выполняется только
        дешёвое присваивание виджету."""
        try:
            imgtk = ImageTk.PhotoImage(image=Image.fromarray(rgb))
        except Exception:
            return
        self.after(0, self._show_frame, imgtk)

    def _show_frame(self, imgtk):
        if self._player is None:
            return
        self.player_label.imgtk = imgtk
        self.player_label.configure(image=imgtk, text='')

    def _cleanup_preview_wav(self):
        wav = getattr(self, '_audio_wav', None)
        if wav and os.path.exists(wav):
            try: os.remove(wav)
            except OSError: pass
        self._audio_wav = None

    def stop_and_clear_playback(self):
        if self._player is not None:
            self._player.stop()
            self._player = None
        self._cleanup_preview_wav()
        # Сбрасываем состояние транспорта. _muted/_volume_pre_mute
        # намеренно сохраняются между превью (это настройка пользователя).
        self.btn_pause.configure(state='disabled', text='PAUSE')
        self.btn_mute.configure(state='disabled')
        self.btn_clear_monitor.configure(state='disabled')
        self.player_label.configure(image=None,
                                    text='Preview stopped / ready', bg=C_BLACK)

    def on_closing(self):
        self.stop_and_clear_playback()
        if os.path.exists(self.temp_preview_path):
            try: os.remove(self.temp_preview_path)
            except OSError: pass
        self.destroy()


if __name__ == '__main__':
    app = MainGUI()
    app.protocol('WM_DELETE_WINDOW', app.on_closing)
    app.mainloop()
