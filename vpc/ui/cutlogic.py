"""Блок CUT LOGIC: нарезка, дуга интенсивности, новизна, словарь монтажа."""

from __future__ import annotations

import os
import io
import base64
import tkinter as tk

from tkinter import filedialog, messagebox, ttk
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk

from ..registry import bi
from .theme import C_BLACK, C_DARK_GRAY, C_SILVER, C_TEXT, C_WHITE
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

class CutLogicMixin:
    def _build_cut_logic(self, body):
        # Виджеты, теряющие смысл в режиме passthrough (нет случайного
        # семплинга → нет буфера сцен, нет нарезки → нет фильтра min-cut)
        # собираются здесь, чтобы `_apply_passthrough_hide` мог делать
        # pack_forget / pack над ними как над группой - так же, как
        # color-fx hide обрабатывает свой набор блоков эффектов.
        self._passthrough_cut_widgets: list = []

        scene_hdr = self._row_with_help(body, 'Smart Scene Detection', bi(
            'Detects scene changes in the source video and prefers to start segments at those '
            'cuts. Off = uniform random sampling.',
            'Находит смены сцен в исходном видео и предпочитает стартовать сегменты с этих '
            'точек. Выкл - равномерная случайная выборка.'))
        scene_cb_wrap = tk.Frame(body, bg=self._parent_bg(body))
        scene_cb_wrap.pack(fill='x')
        ttk.Checkbutton(scene_cb_wrap, text='Detect scene cuts',
                        variable=self.vars['use_scene_detect'],
                        style='W95.TCheckbutton').pack(anchor='w', padx=24, pady=(0, 4))
        self._passthrough_cut_widgets.extend([scene_hdr, scene_cb_wrap])

        # Всегда видимые слайдеры. Те, что важны только вне passthrough,
        # собираются отдельно ниже, чтобы их можно было скрыть группой.
        sliders_always = [
            ('Global Chaos Level', 'chaos_level', 0.0, 1.0, bi(
                'Master dial. Scales every effect chance by 0.3 + 0.7·CHAOS plus stutter/flash '
                'probability. 0 = polite, 1 = unhinged.',
                'Главная ручка. Масштабирует шанс каждого эффекта по 0.3 + 0.7·CHAOS и '
                'вероятность stutter/flash. 0 - спокойно, 1 - без тормозов.')),
            ('Beat Threshold', 'threshold', 0.5, 2.0, bi(
                'How loud (×rms_mean) a segment must be to count as "loud". Lower = more '
                'impacts trigger; higher = only the punchiest beats.',
                'Насколько громким (×rms_mean) должен быть сегмент, чтобы считаться громким. '
                'Ниже - больше импактов; выше - только самые сильные удары.')),
            ('Transient Sensitivity', 'transient_thresh', 0.1, 1.5, bi(
                'How sharp an attack must be to count as IMPACT. Lower = more frequent flashes.',
                'Насколько резкой должна быть атака, чтобы попасть в IMPACT. Ниже - чаще '
                'срабатывают вспышки.')),
        ]
        for lbl, key, lo, hi, tt in sliders_always:
            self._row_with_help(body, lbl, tt)
            self._slider(body, key, lo, hi)

        # Слайдеры только для нарезки: не имеют значения в passthrough.
        sliders_cut_only = [
            ('Min Cut Duration (sec)', 'min_cut_duration', 0.0, 0.3, bi(
                'Drops segments shorter than this. Higher = calmer pacing.',
                'Отбрасывает сегменты короче этого значения. Больше - спокойнее темп.')),
            ('Scene Buffer Size', 'scene_buffer_size', 2, 30, bi(
                'How many detected scene cuts to keep around as candidates.',
                'Сколько найденных точек смены сцен держать в пуле кандидатов.')),
        ]
        cut_only_widgets: dict = {}
        for lbl, key, lo, hi, tt in sliders_cut_only:
            row = self._row_with_help(body, lbl, tt)
            sf = self._slider(body, key, lo, hi)
            self._passthrough_cut_widgets.extend([row, sf])
            cut_only_widgets[key] = (row, sf)

        # Scene Buffer Size важен только при включённой детекции смен сцен -
        # иначе делаем серым, чтобы пользователь видел, что слайдер спит.
        sb_pair = cut_only_widgets.get('scene_buffer_size')
        if sb_pair is not None:
            self._bind_visible(list(sb_pair),
                               lambda: bool(self.vars['use_scene_detect'].get()),
                               [self.vars['use_scene_detect']])

        # ── развитие во времени ─────────────────────────────────────────
        self._section_label(body, 'DEVELOPMENT OVER TIME')
        self._row_with_help(body, 'Intensity Arc', bi(
            'Gives the whole piece a shape: effect density rises and falls across the '
            'track instead of staying flat. Off = every second treated the same.',
            'Задаёт форму всему ролику: плотность эффектов нарастает и спадает по ходу '
            'трека, вместо ровного гула. Выкл - каждая секунда обрабатывается одинаково.'))
        arc_wrap = tk.Frame(body, bg=self._parent_bg(body)); arc_wrap.pack(fill='x')
        ttk.Checkbutton(arc_wrap, text='Shape the whole piece',
                        variable=self.vars['arc_enabled'],
                        style='W95.TCheckbutton').pack(anchor='w', padx=24, pady=(0, 2))
        arc_shape_row = self._row_with_help(body, 'Arc Shape', bi(
            'arch/rise/fall/waves - обычная драматургия. hollow - пусто в середине; '
            'steps - плато-части; spike - тишина и редкие всплески; saw - три '
            'нагнетания с обрывом; drift - плавный шум. Последние три зависят от сида.',
            'arch - пик около 70%; rise - рост до конца; fall - наоборот; waves - накаты; '
            'hollow - провал в середине; steps - плато-части; spike - тишина и редкие '
            'всплески; saw - три нагнетания с обрывом; drift - плавный шум.\n'
            'steps, spike и drift зависят от сида: перекатил дубль - другая форма.'))
        arc_shape_w = self._combo(body, 'arc_shape',
                                   ['arch', 'rise', 'fall', 'waves', 'hollow',
                                    'steps', 'spike', 'saw', 'drift'], indent=True)
        arc_amt_row = self._row_with_help(body, 'Arc Amount', bi(
            'How far the arc pushes density away from your settings. 0 = no change at all.',
            'Насколько сильно дуга уводит плотность от ваших настроек. 0 - ничего не меняется.'))
        arc_amt_w = self._slider(body, 'arc_amount', 0.0, 1.0, indent=True)
        self._bind_visible([arc_shape_row, arc_shape_w, arc_amt_row, arc_amt_w],
                           lambda: bool(self.vars['arc_enabled'].get()),
                           [self.vars['arc_enabled']])

        nov_hdr = self._row_with_help(body, 'Novelty Pressure', bi(
            'Remembers which parts of the source were already shown and steers cuts '
            'toward unseen material. Fixes "after 20 seconds it repeats itself".',
            'Помнит, какие куски источника уже показывали, и уводит склейки к ещё не '
            'показанному. Лечит «после 20 секунд всё повторяется».'))
        nov_wrap = tk.Frame(body, bg=self._parent_bg(body)); nov_wrap.pack(fill='x')
        ttk.Checkbutton(nov_wrap, text='Prefer unseen material',
                        variable=self.vars['novelty_enabled'],
                        style='W95.TCheckbutton').pack(anchor='w', padx=24, pady=(0, 2))
        nov_row = self._row_with_help(body, 'Novelty Amount', bi(
            'How hard to avoid material already used. 0 = plain random, as before.',
            'Насколько настойчиво избегать уже использованного. 0 - обычный случайный выбор.'))
        nov_w = self._slider(body, 'novelty_amount', 0.0, 1.0, indent=True)
        self._bind_visible([nov_row, nov_w],
                           lambda: bool(self.vars['novelty_enabled'].get()),
                           [self.vars['novelty_enabled']])
        self._passthrough_cut_widgets.extend([nov_hdr, nov_wrap, nov_row, nov_w])

        # ── словарь монтажа ─────────────────────────────────────────────
        # Не новые фильтры, а новые СПОСОБЫ СОЕДИНЯТЬ. Выдаёт обычно не
        # текстура, а грамматика: когда каждая склейка устроена одинаково,
        # это считывается независимо от того, сколько эффектов навешано.
        verb_hdr = self._section_label(body, 'EDIT VOCABULARY')
        tk.Label(body,
                 text='Новые способы соединять кадры, а не новые фильтры.\n'
                      'Всё на нуле - только жёсткие склейки, как раньше.',
                 bg=self._parent_bg(body), fg=C_DARK_GRAY,
                 font=('MS Sans Serif', 8), justify='left',
                 anchor='w').pack(fill='x', padx=6, pady=(0, 2))
        verbs = [
            ('Reverse', 'verb_reverse', bi(
                'Chance a segment plays backwards. Cheap and instantly changes how rhythm reads.',
                'Шанс, что сегмент проиграется задом наперёд. Мгновенно меняет восприятие ритма.')),
            ('Hold Frame', 'verb_hold', bi(
                'Chance a segment holds on a single frame for its whole length. Contrast at '
                'the edit level: loud reads as loud only next to a pause. Not the same as '
                'the Freeze + Corrupt effect, which damages pixels - this only holds.',
                'Шанс, что сегмент простоит на одном кадре всю свою длину. Контраст на уровне '
                'монтажа: громкое читается громким только рядом с паузой. Не путать с '
                'эффектом Freeze + Corrupt - тот портит пиксели, этот просто держит кадр.')),
            ('Speed Ramp', 'verb_ramp', bi(
                'Chance a segment slows into the cut or races out of it. Note: at draft fps '
                'slow motion repeats frames, so preview looks worse than the final.',
                'Шанс, что сегмент замедлится к склейке или разгонится от неё. Учтите: на '
                'низком fps черновика замедление повторяет кадры, и превью выглядит хуже финала.')),
        ]
        verb_widgets = []
        for lbl, key, tt in verbs:
            r = self._row_with_help(body, lbl, tt)
            w = self._slider(body, key, 0.0, 1.0, indent=True)
            verb_widgets.extend([r, w])

        # Рисунок повторов статтера живёт рядом с самим эффектом Stutter / Drill
        # в SOURCE FEED, а не здесь: половинки одной настройки в разных разделах
        # расходятся друг с другом и путают.
        self._passthrough_cut_widgets.extend([verb_hdr] + verb_widgets)

        self._row_with_help(body, 'Snap Cuts to Beat Grid', bi(
            'After onset detection, pull each onset to the nearest beat within tolerance. '
            'Improves rhythmic precision; required for tight drillcore sync.',
            'После детекции онсетов притягивает каждый онсет к ближайшему биту в пределах '
            'tolerance. Улучшает ритмическую точность; обязательно для плотного drillcore.'))
        snap_cb = ttk.Checkbutton(body, text='Snap onsets to beat grid',
                        variable=self.vars['snap_to_beat'],
                        style='W95.TCheckbutton')
        snap_cb.pack(anchor='w', padx=24, pady=(0, 2))
        tol_row = self._row_with_help(body, 'Beat Snap Tolerance (sec)', bi(
            'Maximum onset→beat distance for snapping. Larger = more onsets pulled to grid but '
            'at the cost of micro-rhythm.',
            'Максимальное расстояние онсет→бит для снэпа. Больше - больше онсетов прилипает к '
            'сетке, но теряется микро-ритмика.'))
        tol_slider = self._slider(body, 'snap_tolerance', 0.01, 0.15, indent=True)

        # Ручной override BPM - строит равномерную сетку битов из введённого
        # пользователем темпа, когда snap-to-beat включён. Полностью
        # обходит оценщик темпа librosa; полезно для треков со слабыми
        # онсетами или когда точный целевой BPM уже известен.
        bpm_hdr = self._row_with_help(body, 'Manual BPM Override', bi(
            'Bypass automatic tempo detection and use a hand-typed BPM for the snap-to-beat grid. '
            'Requires Snap onsets to beat grid above to be ON.',
            'Подменяет автодетекцию темпа на введённый вручную BPM при снэпе к биту. '
            'Чтобы это сработало, выше должно быть включено «Snap onsets to beat grid».'))
        bpm_row = tk.Frame(body, bg=self._parent_bg(body))
        bpm_row.pack(fill='x', padx=24, pady=(0, 4))
        bpm_cb = ttk.Checkbutton(bpm_row, text='Use manual BPM:',
                        variable=self.vars['use_manual_bpm'],
                        style='W95.TCheckbutton')
        bpm_cb.pack(side='left')
        bpm_entry = ttk.Entry(bpm_row, width=7,
                              textvariable=self._display_vars.get('manual_bpm'))
        bpm_entry.pack(side='left', padx=6)

        # Каскад снэпа. Beat-snap-tolerance и вся подгруппа ручного BPM
        # (заголовок + чекбокс + числовое поле) важны только при
        # включённом snap-to-beat. Внутри этой подгруппы поле BPM имеет
        # дополнительную зависимость от `use_manual_bpm` - остаётся
        # выключенным даже при включённом snap, если пользователь не
        # отметил "Use manual BPM:". Каскад закодирован прямо в
        # предикате (И переменных).
        snap_var = self.vars['snap_to_beat']
        manual_var = self.vars['use_manual_bpm']
        self._bind_visible([tol_row, tol_slider, bpm_hdr, bpm_cb],
                           lambda: bool(snap_var.get()),
                           [snap_var])
        self._bind_visible([bpm_entry],
                           lambda: bool(snap_var.get()) and bool(manual_var.get()),
                           [snap_var, manual_var])

        def _commit_manual_bpm(*_):
            try:
                v = float(self._display_vars['manual_bpm'].get())
                v = max(20.0, min(400.0, v))
                self.vars['manual_bpm'].set(v)
                self._display_vars['manual_bpm'].set(f'{v:.1f}')
            except (ValueError, KeyError):
                # Возвращаемся к текущему значению переменной, если пользователь ввёл мусор.
                self._display_vars['manual_bpm'].set(
                    f"{self.vars['manual_bpm'].get():.1f}")
        bpm_entry.bind('<FocusOut>', _commit_manual_bpm)
        bpm_entry.bind('<Return>', _commit_manual_bpm)

        # Режим Passthrough - читает кадры последовательно из одного
        # исходного видео, анализирует ЕГО СОБСТВЕННУЮ звуковую дорожку,
        # без нарезки/семплинга/рандома. Все эффекты сохраняют здесь
        # соответствие кадров 1:1 вход→выход: Stutter и Flash переключаются
        # в режим замены, Optical Flow и True Datamosh - обычные эффекты
        # цепочки один-в-один.
        self._row_with_help(body, 'Passthrough Mode', bi(
            "Process the source video 1:1 - no cuts, no resampling, native frame order. "
            "Audio is taken from the video's own track and used both for analysis (effect "
            "triggers) and for the output. No external audio file is needed. Stutter / "
            "Flash / Optical Flow / True Datamosh ALL work here too: frame-inserting "
            "effects switch to replace-mode (overwrite frames in place instead of "
            "inserting new ones) so audio stays in sync.",
            "Прогон исходного видео 1:1 - без нарезки, без рандомного семплинга, в "
            "нативном порядке кадров. Аудио берётся из самого видео и используется и для "
            "анализа (триггеры эффектов), и в выводе. Внешний аудиофайл не нужен. "
            "Stutter / Flash / Optical Flow / True Datamosh тоже работают: вставляющие "
            "кадры эффекты переключаются в режим замены кадров (вместо вставки новых) - "
            "аудио остаётся в синхроне."))
        ttk.Checkbutton(body, text='Passthrough mode (use source video as-is)',
                        variable=self.vars['passthrough_mode'],
                        command=self._on_toggle_passthrough,
                        style='W95.TCheckbutton').pack(anchor='w', padx=24, pady=(0, 4))

        # Тишина
        self._row_with_help(body, 'Silence Treatment', bi(
            'How long (>1s) silent stretches are rendered: dim, soft blur, both, or untouched. '
            'Default: none.',
            'Как обрабатывать длинные (>1 с) тихие участки: затемнение, размытие, оба варианта '
            'или без обработки. По умолчанию: none.'))
        sf = tk.Frame(body, bg=self._parent_bg(body))
        sf.pack(fill='x', padx=20, pady=(2, 6))
        # Порядок: None первым, чтобы визуально читалось как значение по умолчанию.
        self._silence_radios = {}
        for val, lbl in [('none', 'None'), ('dim', 'Dim'),
                         ('blur', 'Blur'), ('both', 'Both')]:
            rb = tk.Radiobutton(sf, text=lbl, variable=self.var_silence_mode,
                                value=val, bg=sf.cget('bg'), fg=C_TEXT,
                                selectcolor=C_WHITE,
                                font=('MS Sans Serif', 9))
            rb.pack(side='left', padx=4)
            self._silence_radios[val] = rb
        self._sync_silence_radio_visibility()

        # Снимок порядка детей body + опций pack, чтобы переключатель
        # passthrough мог возвращать cut-only виджеты на исходные места
        # (с исходным отступом), а не сваливать их прижатыми влево внизу.
        self._snapshot_pack_order(body)

    def _build_effect_block(self, parent, spec):
        """Строит GUI-блок для одного EffectSpec.

        Внутри возвращаемого фрейма сотрудничают три уровня видимости:
          • header (чекбокс + подпись + переключатель `always`) виден всегда,
            пока сам блок отображён - это единственная ручка пользователя,
            чтобы снова включить эффект;
          • `inner` (шанс / параметры / интенсивность always-on) СКРЫТ,
            пока enable_key эффекта выключен - панель остаётся опрятной
            и не показывает "мёртвые" слайдеры, на которые пользователь
            не может повлиять;
          • `ai_holder` (интенсивность always-on) скрыт, пока `always` не
            включён, и живёт ВНУТРИ `inner` между строкой шанса и
            параметрами (sentinel фиксирует слот) - исправляет прежний
            баг, когда он появлялся ниже разделителя блока.

        Тонкий разделитель остаётся прямым потомком `block` (НЕ `inner`),
        поэтому продолжает отмечать границу между блоками, даже когда
        эффект выключен и `inner` скрыт.

        Возвращает внешний фрейм, чтобы вызывающие (hide-color-fx,
        passthrough) могли делать pack_forget/pack над ВСЕМ блоком целиком.
        """
        block = tk.Frame(parent, bg=C_WHITE)
        block.pack(fill='x')

        # Строка заголовка: чекбокс + подпись + подсказка + (опционально) переключатель always.
        hr = tk.Frame(block, bg=C_WHITE)
        hr.pack(fill='x', padx=4, pady=(4, 0))
        cb = ttk.Checkbutton(hr, text=spec.label, variable=self.vars[spec.enable_key],
                             style='W95.TCheckbutton')
        cb.pack(side='left', padx=6)
        if spec.tooltip:
            help_lbl = tk.Label(hr, text='[?]', bg=C_WHITE, fg='#3060A0',
                                cursor='question_arrow',
                                font=('MS Sans Serif', 8, 'bold'))
            help_lbl.pack(side='left', padx=(2, 0))
            Tooltip(cb, spec.tooltip); Tooltip(help_lbl, spec.tooltip)

        if spec.supports_always_for_chain():
            ao_tooltip = (
                'When ON, this effect ignores its segment-type triggers and chance slider - '
                'it fires on EVERY frame at the fixed intensity below. Other effects keep '
                'their normal audio-driven behaviour.\n──\n'
                'Когда включено - эффект игнорирует свои триггеры по типу сегмента и слайдер '
                'шанса: он будет применяться на КАЖДОМ кадре с фиксированной интенсивностью. '
                'Остальные эффекты продолжают работать в обычном аудио-реактивном режиме.'
            )
            ao_cb = ttk.Checkbutton(hr, text='always',
                                    variable=self.vars[spec.always_key],
                                    style='W95.TCheckbutton')
            ao_cb.pack(side='right', padx=8)
            Tooltip(ao_cb, ao_tooltip)

        if spec.note:
            tk.Label(block, text=spec.note, bg=C_WHITE, fg=C_DARK_GRAY,
                     font=('MS Sans Serif', 7, 'italic')).pack(
                anchor='w', padx=22, pady=(0, 2))

        # `inner` несёт все ручки настройки эффекта и целиком скрывается,
        # когда чекбокс включения эффекта выключен.
        inner = tk.Frame(block, bg=C_WHITE)

        chance_widgets: list = []
        if spec.chance_key is not None:
            ch_row = self._row_with_help(inner, 'Chance', bi(
                'Probability the effect fires per qualifying frame. Scaled by Global Chaos.',
                'Вероятность срабатывания эффекта на подходящем кадре. Масштабируется ползунком '
                'Global Chaos.'))
            ch_slider = self._slider(inner, spec.chance_key, 0.0, 1.0, indent=True)
            chance_widgets = [ch_row, ch_slider]

        # Интенсивность always-on. Строится ВНУТРИ inner, поэтому её
        # визуальное место оказывается между chance и params. Прикреплённый
        # сразу после неё sentinel нулевой высоты служит якорем `before=`,
        # когда holder позже переключается на видимый - без него повторный
        # pack приземлился бы ниже params.
        ai_holder = None
        params_anchor = None
        if spec.supports_always_for_chain():
            ai_holder = tk.Frame(inner, bg=C_WHITE)
            self._row_with_help(ai_holder, 'Always-on intensity', bi(
                'Fixed intensity used while "always" is ON. Has no effect otherwise.',
                'Фиксированная интенсивность, когда чекбокс «always» включён. В обычном режиме '
                'не используется.'))
            self._slider(ai_holder, spec.always_int_key, 0.0, 1.0, indent=True)
            ai_holder.pack(fill='x')
            params_anchor = tk.Frame(inner, bg=C_WHITE, height=0)
            params_anchor.pack(fill='x')

        # Элементы управления параметрами конкретного эффекта.
        for p in spec.params:
            if p.key in ('fx_paint_canvas_data', 'fx_paint_color_r', 'fx_paint_color_g', 'fx_paint_color_b'):
                continue
            # Шрифт/размер по умолчанию и данные реплик редактируются в окне
            # редактора субтитров, в основном блоке их не показываем.
            if p.key in ('fx_subtitles_font', 'fx_subtitles_size', 'fx_subtitles_data'):
                continue
            if p.kind == 'choice':
                self._row_with_help(inner, p.label, p.tooltip)
                self._combo(inner, p.key, p.choices, indent=True)
            elif p.kind == 'string':
                self._row_with_help(inner, p.label, p.tooltip)
                row = tk.Frame(inner, bg=C_WHITE)
                row.pack(fill='x', padx=20, pady=2)
                ent = ttk.Entry(row, textvariable=self.vars[p.key])
                ent.pack(fill='x')
            elif p.kind == 'file':
                self._build_file_picker(inner, p)
            elif p.kind == 'files':
                self._build_files_picker(inner, p)
            else:
                self._row_with_help(inner, p.label, p.tooltip)
                self._slider(inner, p.key, p.lo, p.hi, indent=True)

        # Чекбокс привязки к аудио (только для эффектов, у которых
        # зарегистрирован парный аудио-дефект в
        # vpc.audio.pipeline.EFFECT_AUDIO_COUPLING). Живёт внизу `inner`,
        # чтобы наследовать авто-скрытие при выключенном эффекте;
        # видимость внутри `inner` дополнительно зависит от passthrough_mode
        # через `_sync_audio_link` ниже.
        from vpc.audio.pipeline import EFFECT_AUDIO_COUPLING
        audio_link_holder = None
        coupling_entry = EFFECT_AUDIO_COUPLING.get(spec.enable_key)
        if coupling_entry is not None:
            link_label, _link_fn, link_tip = coupling_entry
            audio_link_var_key = 'audio_link_' + spec.enable_key
            audio_link_holder = tk.Frame(inner, bg=C_WHITE)
            ttk.Checkbutton(
                audio_link_holder, text=link_label,
                variable=self.vars[audio_link_var_key],
                style='W95.TCheckbutton',
            ).pack(side='left', padx=22, pady=(2, 0))
            for child in audio_link_holder.winfo_children():
                Tooltip(child, link_tip)

        # Нижний разделитель - лежит в `block`, а не в `inner`, поэтому
        # остаётся видимым при выключенном эффекте и продолжает отмечать границы.
        sep = tk.Frame(block, bg=C_DARK_GRAY, height=1)
        sep.pack(fill='x', padx=4)

        # Управление видимостью.
        # `pack_info()` (возвращает dict; пустой, если виджет не управляется
        # `pack`) - АВТОРИТЕТНАЯ проверка здесь, а НЕ `winfo_ismapped()`.
        # Последняя отражает реальную видимость на экране - которая
        # требует, чтобы все предки тоже были отображены. При сборке
        # `_sync_always` выполняется ДО того, как `_sync_inner` упаковывает
        # фрейм `inner`, поэтому `ai_holder.winfo_ismapped()` равен False,
        # даже если `ai_holder.pack()` только что был вызван: это оставляло
        # pack_forget в ветке else недостигнутым, и мгновением позже, когда
        # `_sync_inner` отображал `inner`, всё ещё управляемый `ai_holder`
        # всплывал наружу - видимый слайдер always-int несмотря на выключенный `always`.
        enable_var = self.vars[spec.enable_key]

        def _refresh_scroll():
            fn = getattr(self, '_effects_refresh_scroll', None)
            if fn is not None:
                self.after_idle(fn)

        def _is_packed(w):
            try:
                return bool(w.pack_info())
            except tk.TclError:
                return False

        def _sync_inner(*_a):
            if enable_var.get():
                if not _is_packed(inner):
                    inner.pack(fill='x', before=sep)
            else:
                if _is_packed(inner):
                    inner.pack_forget()
            _refresh_scroll()
            # Держим отображение "Active only" актуальным при переключении эффектов.
            ao = getattr(self, 'var_fx_active_only', None)
            if ao is not None and ao.get():
                self._recompute_block_visibility()

        enable_var.trace_add('write', _sync_inner)

        if ai_holder is not None:
            always_var = self.vars[spec.always_key]

            def _sync_always(*_a):
                if always_var.get():
                    if not _is_packed(ai_holder):
                        # `before=params_anchor` держит ai_holder между
                        # chance и params вместо того, чтобы прыгать
                        # в конец `inner` при каждом переключении.
                        if (params_anchor is not None
                                and _is_packed(params_anchor)):
                            ai_holder.pack(fill='x', before=params_anchor)
                        else:
                            ai_holder.pack(fill='x')
                else:
                    if _is_packed(ai_holder):
                        ai_holder.pack_forget()
                _refresh_scroll()

            always_var.trace_add('write', _sync_always)
            # Chance не имеет смысла при `always` - делаем серым, чтобы
            # пользователь видел, что он зафиксирован. Когда `inner` скрыт
            # (эффект выключен), серое состояние всё равно не видно, и это нормально.
            if chance_widgets:
                self._bind_dep(chance_widgets,
                               lambda av=always_var: not av.get(),
                               [always_var])
            _sync_always()

        if audio_link_holder is not None:
            passthrough_var = self.vars.get('passthrough_mode')

            def _sync_audio_link(*_a, holder=audio_link_holder,
                                 pt_var=passthrough_var):
                # Видим тогда и только тогда, когда включён режим passthrough.
                # Авто-скрытие при выключенном эффекте обеспечивает сворачивание
                # `inner` - здесь не нужно повторно проверять `enable_var`.
                want = bool(pt_var.get()) if pt_var is not None else False
                if want:
                    if not _is_packed(holder):
                        holder.pack(fill='x')
                else:
                    if _is_packed(holder):
                        holder.pack_forget()
                _refresh_scroll()

            if passthrough_var is not None:
                passthrough_var.trace_add('write', _sync_audio_link)
            self._audio_link_holders.append(
                (spec.enable_key, audio_link_holder))
            _sync_audio_link()

        if spec.id == 'paint':
            btn = ttk.Button(inner, text='Open Paint Editor / Открыть холст', style='W95.TButton',
                             command=self._open_paint_window)
            btn.pack(fill='x', padx=20, pady=4)

        if spec.id == 'subtitles':
            btn = ttk.Button(inner, text='Open Subtitle Editor / Редактор субтитров',
                             style='W95.TButton', command=self._open_subtitle_window)
            btn.pack(fill='x', padx=20, pady=4)

        _sync_inner()
        return block

    def _open_paint_window(self):
        old_win = getattr(self, '_paint_win', None)
        if old_win and old_win.winfo_exists():
            old_win.lift()
            old_win.focus_set()
            return

        win = tk.Toplevel(self)
        win.title("Paint Canvas Editor / Редактор холста")
        win.resizable(True, True)
        win.transient(self)
        win.grab_set()
        win.configure(bg=C_SILVER)
        self._paint_win = win

        # Размер холста подбирается под соотношение сторон источника видео
        ratio = self._get_source_aspect_ratio()
        if ratio >= 1.0:
            canvas_w = 640
            canvas_h = int(640 / ratio)
        else:
            canvas_h = 360
            canvas_w = int(360 * ratio)
            
        win.canvas_w = canvas_w
        win.canvas_h = canvas_h

        # Минимальная высота задана так, чтобы панель инструментов не обрезалась
        win.geometry(f"{canvas_w + 180}x{max(canvas_h + 30, 480)}")
        win.minsize(400, 450)

        main_frame = tk.Frame(win, bg=C_SILVER, padx=5, pady=5)
        main_frame.pack(fill='both', expand=True)

        # Боковая панель инструментов
        toolbar = tk.Frame(main_frame, bg=C_SILVER, bd=2, relief='raised', padx=4, pady=4)
        toolbar.pack(side='left', fill='y', padx=(0, 5))

        drawing_frame = tk.Frame(main_frame, bg=C_DARK_GRAY, bd=2, relief='sunken')
        drawing_frame.pack(side='left', fill='both', expand=True)

        canvas = tk.Canvas(drawing_frame, width=canvas_w, height=canvas_h, bg=C_WHITE, highlightthickness=0)
        canvas.pack(padx=10, pady=10, expand=True)
        win.canvas = canvas

        raw_data = self.vars['fx_paint_canvas_data'].get()
        if raw_data:
            from vpc.effects.paint import decode_paint_canvas
            mask = decode_paint_canvas(raw_data)
            if mask is not None:
                if mask.shape[1] != canvas_w or mask.shape[0] != canvas_h:
                    mask = cv2.resize(mask, (canvas_w, canvas_h), interpolation=cv2.INTER_NEAREST)
                win.paint_image = Image.fromarray(mask).convert('L')
            else:
                win.paint_image = Image.new('L', (canvas_w, canvas_h), 255)
        else:
            win.paint_image = Image.new('L', (canvas_w, canvas_h), 255)

        win.paint_draw = ImageDraw.Draw(win.paint_image)

        def refresh_canvas():
            win.tk_photo = ImageTk.PhotoImage(win.paint_image)
            canvas.delete("all")
            canvas.create_image(0, 0, image=win.tk_photo, anchor='nw')

        win.refresh_canvas = refresh_canvas
        refresh_canvas()

        win.current_tool = 'brush'
        win.brush_size = 8
        win.last_x = None
        win.last_y = None

        def save_canvas_to_var():
            self._updating_canvas_var = True
            try:
                buffered = io.BytesIO()
                win.paint_image.save(buffered, format="PNG")
                img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
                self.vars['fx_paint_canvas_data'].set(img_str)
            finally:
                self._updating_canvas_var = False

        def draw_stroke(x1, y1, x2, y2):
            color_val = 0 if win.current_tool == 'brush' else 255
            win.paint_draw.line([x1, y1, x2, y2], fill=color_val, width=win.brush_size, joint='round')
            color_hex = C_BLACK if win.current_tool == 'brush' else C_WHITE
            canvas.create_line(x1, y1, x2, y2, fill=color_hex, width=win.brush_size, capstyle='round', joinstyle='round')

        from PIL import ImageFont

        def get_system_fonts():
            import platform
            fonts = {}
            if platform.system() == 'Windows':
                import winreg   # модуль только для Windows - импорт внутри проверки
                for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        key = winreg.OpenKey(hive, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts')
                        windir = os.environ.get('WINDIR', 'C:\\Windows')
                        local_fonts_dir = os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\Windows\Fonts')
                        num_values = winreg.QueryInfoKey(key)[1]
                        for i in range(num_values):
                            try:
                                name, data, _ = winreg.EnumValue(key, i)
                                clean_name = name.split('(')[0].strip()
                                if not (data.lower().endswith('.ttf') or data.lower().endswith('.otf')):
                                    continue
                                if os.path.isabs(data):
                                    fonts[clean_name] = data
                                else:
                                    sys_path = os.path.join(windir, 'Fonts', data)
                                    if os.path.exists(sys_path):
                                        fonts[clean_name] = sys_path
                                    else:
                                        user_path = os.path.join(local_fonts_dir, data)
                                        if os.path.exists(user_path):
                                            fonts[clean_name] = user_path
                                        else:
                                            fonts[clean_name] = data
                            except OSError:
                                continue
                        winreg.CloseKey(key)
                    except Exception:
                        pass
            # стандартный запасной список шрифтов
            fallback = {
                'Arial': 'arial.ttf',
                'Courier New': 'cour.ttf',
                'Times New Roman': 'times.ttf',
                'Tahoma': 'tahoma.ttf',
                'Verdana': 'verdana.ttf',
                'MS Sans Serif': 'micross.ttf'
            }
            for name, path in fallback.items():
                if name not in fonts:
                    fonts[name] = path
            return fonts

        system_fonts = get_system_fonts()
        font_names = sorted(list(system_fonts.keys()))
        default_font = 'Arial' if 'Arial' in system_fonts else (font_names[0] if font_names else '')

        def get_pil_font(name: str, size: int):
            font_path = system_fonts.get(name, 'arial.ttf')
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                try:
                    return ImageFont.truetype("arial.ttf", size)
                except Exception:
                    return ImageFont.load_default()

        # Ссылки на поля ввода текста
        text_entry = None
        font_combo = None

        def on_click(event):
            if win.current_tool == 'text':
                text_str = text_entry.get() if text_entry else ""
                if not text_str:
                    return
                font_name = font_combo.get() if font_combo else "Arial"
                size = max(8, int(win.brush_size * 2))
                
                pil_font = get_pil_font(font_name, size)
                win.paint_draw.text((event.x, event.y), text_str, fill=0, font=pil_font, anchor='mm')
                canvas.create_text(event.x, event.y, text=text_str, font=(font_name, size), fill=C_BLACK, anchor='center')
                save_canvas_to_var()
            else:
                win.last_x = event.x
                win.last_y = event.y
                draw_stroke(event.x, event.y, event.x, event.y)

        def on_drag(event):
            if win.current_tool == 'text':
                return
            if win.last_x is not None and win.last_y is not None:
                draw_stroke(win.last_x, win.last_y, event.x, event.y)
            win.last_x = event.x
            win.last_y = event.y

        def on_release(event):
            if win.current_tool == 'text':
                return
            win.last_x = None
            win.last_y = None
            save_canvas_to_var()

        canvas.bind('<Button-1>', on_click)
        canvas.bind('<B1-Motion>', on_drag)
        canvas.bind('<ButtonRelease-1>', on_release)

        def on_right_click(event):
            if win.current_tool == 'text':
                return
            win.last_x = event.x
            win.last_y = event.y
            old_tool = win.current_tool
            win.current_tool = 'eraser'
            draw_stroke(event.x, event.y, event.x, event.y)
            win.current_tool = old_tool

        def on_right_drag(event):
            if win.current_tool == 'text':
                return
            if win.last_x is not None and win.last_y is not None:
                old_tool = win.current_tool
                win.current_tool = 'eraser'
                draw_stroke(win.last_x, win.last_y, event.x, event.y)
                win.current_tool = old_tool
            win.last_x = event.x
            win.last_y = event.y

        canvas.bind('<Button-3>', on_right_click)
        canvas.bind('<B3-Motion>', on_right_drag)
        canvas.bind('<ButtonRelease-3>', on_release)

        # 1. Секция инструментов
        tk.Label(toolbar, text="Tools / Инстр.", font=('MS Sans Serif', 8, 'bold'), bg=C_SILVER).pack(anchor='w', padx=2, pady=2)
        
        tools_frame = tk.Frame(toolbar, bg=C_SILVER)
        tools_frame.pack(fill='x', pady=2)

        btn_brush = tk.Button(tools_frame, text="Brush", relief='sunken', bg='#D0D0D0', bd=2)
        btn_eraser = tk.Button(tools_frame, text="Eraser", relief='raised', bg=C_SILVER, bd=2)
        btn_text = tk.Button(tools_frame, text="Text", relief='raised', bg=C_SILVER, bd=2)
        
        btn_brush.pack(side='left', fill='x', expand=True, padx=1)
        btn_eraser.pack(side='left', fill='x', expand=True, padx=1)
        btn_text.pack(side='left', fill='x', expand=True, padx=1)
        
        def set_brush_tool():
            win.current_tool = 'brush'
            btn_brush.configure(relief='sunken', bg='#D0D0D0')
            btn_eraser.configure(relief='raised', bg=C_SILVER)
            btn_text.configure(relief='raised', bg=C_SILVER)
            
        def set_eraser_tool():
            win.current_tool = 'eraser'
            btn_brush.configure(relief='raised', bg=C_SILVER)
            btn_eraser.configure(relief='sunken', bg='#D0D0D0')
            btn_text.configure(relief='raised', bg=C_SILVER)
            
        def set_text_tool():
            win.current_tool = 'text'
            btn_brush.configure(relief='raised', bg=C_SILVER)
            btn_eraser.configure(relief='raised', bg=C_SILVER)
            btn_text.configure(relief='sunken', bg='#D0D0D0')
            
        btn_brush.configure(command=set_brush_tool)
        btn_eraser.configure(command=set_eraser_tool)
        btn_text.configure(command=set_text_tool)

        Tooltip(btn_brush, bi("Draw black strokes (LMB draw, RMB erase)", "Рисовать черным цветом (ЛКМ - кисть, ПКМ - стерка)"))
        Tooltip(btn_eraser, bi("Erase strokes (turns area white)", "Стереть нарисованное (стирает белым цветом)"))
        Tooltip(btn_text, bi("Type text on canvas (click to place)", "Написать текст на холсте (кликните для размещения)"))

        # 1б. Настройки текста (под инструментами)
        tk.Label(toolbar, text="Text / Текст", font=('MS Sans Serif', 8), bg=C_SILVER).pack(anchor='w', padx=2, pady=(4, 0))
        text_entry = ttk.Entry(toolbar, width=12)
        text_entry.insert(0, "VPC")
        text_entry.pack(fill='x', padx=4, pady=1)
        Tooltip(text_entry, bi("Type text to place on click", "Введите текст для вставки по клику"))

        font_combo = ttk.Combobox(toolbar, values=font_names, style='W95.TCombobox', width=10)
        font_combo.set(default_font)
        font_combo.pack(fill='x', padx=4, pady=1)
        Tooltip(font_combo, bi("Select text font", "Выберите шрифт текста"))

        # 2. Секция размера
        tk.Label(toolbar, text="Size / Размер", font=('MS Sans Serif', 8), bg=C_SILVER).pack(anchor='w', padx=2, pady=(6, 0))
        size_label = tk.Label(toolbar, text=f"{win.brush_size} px", font=('MS Sans Serif', 8), bg=C_SILVER)
        
        def on_size_change(val):
            win.brush_size = int(float(val))
            size_label.configure(text=f"{win.brush_size} px")
            
        size_scale = ttk.Scale(toolbar, from_=1, to=50, value=win.brush_size, command=on_size_change, orient='horizontal')
        size_scale.pack(fill='x', padx=4)
        size_label.pack(anchor='w', padx=2)
        Tooltip(size_scale, bi("Adjust brush size or font size", "Настроить размер кисти/ластика или шрифта"))

        tk.Frame(toolbar, bg=C_DARK_GRAY, height=2).pack(fill='x', pady=6)

        # 3. Секция действий с холстом (кнопки в ряд, чтобы не растягивать панель по вертикали)
        tk.Label(toolbar, text="Canvas / Холст", font=('MS Sans Serif', 8, 'bold'), bg=C_SILVER).pack(anchor='w', padx=2, pady=2)

        def clear_canvas():
            if messagebox.askyesno("Clear? / Очистить?", "Clear the whole canvas?\nОчистить весь холст?", parent=win):
                win.paint_draw.rectangle([0, 0, canvas_w, canvas_h], fill=255)
                refresh_canvas()
                save_canvas_to_var()

        def invert_canvas():
            img_arr = np.array(win.paint_image)
            inverted_arr = 255 - img_arr
            win.paint_image = Image.fromarray(inverted_arr).convert('L')
            win.paint_draw = ImageDraw.Draw(win.paint_image)
            refresh_canvas()
            save_canvas_to_var()

        def ask_import_mode(parent):
            dialog = tk.Toplevel(parent)
            dialog.title("Import Mode / Режим импорта")
            dialog.transient(parent)
            dialog.grab_set()
            dialog.resizable(False, False)
            dialog.configure(bg=C_SILVER)

            # Центрируем относительно родительского окна
            dialog.geometry("+%d+%d" % (parent.winfo_rootx() + 100, parent.winfo_rooty() + 100))

            choice = [None]  # изменяемый контейнер для хранения выбора

            tk.Label(
                dialog,
                text="Choose image import mode / Выберите режим импорта:",
                font=('MS Sans Serif', 9, 'bold'),
                bg=C_SILVER,
                padx=15,
                pady=10
            ).pack()

            btn_frame = tk.Frame(dialog, bg=C_SILVER, pady=10)
            btn_frame.pack()

            def choose(mode):
                choice[0] = mode
                dialog.destroy()

            b_contours = tk.Button(btn_frame, text="Contours / Контуры", font=('MS Sans Serif', 9), bg=C_SILVER, bd=2, relief='raised', command=lambda: choose('contours'))
            b_contours.pack(side='left', padx=5)
            Tooltip(b_contours, bi("Extract thin outlines of the image", "Извлечь тонкие контуры изображения (линии)"))

            b_silhouette = tk.Button(btn_frame, text="Silhouette / Силуэт", font=('MS Sans Serif', 9), bg=C_SILVER, bd=2, relief='raised', command=lambda: choose('silhouette'))
            b_silhouette.pack(side='left', padx=5)
            Tooltip(b_silhouette, bi("Binarize image into black and white regions", "Бинаризовать изображение на черные и белые области (заливка)"))

            b_cancel = tk.Button(btn_frame, text="Cancel / Отмена", font=('MS Sans Serif', 9), bg=C_SILVER, bd=2, relief='raised', command=dialog.destroy)
            b_cancel.pack(side='left', padx=5)

            parent.wait_window(dialog)
            return choice[0]

        def load_image_outline():
            path = filedialog.askopenfilename(
                title="Select Photo / Выберите фото",
                filetypes=[("Image files", "*.jpg *.jpeg *.png *.bmp *.webp")],
                parent=win
            )
            if not path:
                return
            
            mode = ask_import_mode(win)
            if mode is None:
                return

            try:
                # Сначала читаем байты файла, чтобы корректно работать с юникодными путями на Windows (например, кириллицей)
                with open(path, "rb") as f:
                    file_bytes = np.frombuffer(f.read(), dtype=np.uint8)
                img_bgr = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
                
                if img_bgr is None:
                    messagebox.showerror("Error", "Could not read image.\nНе удалось загрузить изображение.", parent=win)
                    return
                img_resized = cv2.resize(img_bgr, (canvas_w, canvas_h))
                gray = cv2.cvtColor(img_resized, cv2.COLOR_BGR2GRAY)

                if mode == 'contours':
                    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
                    edges = cv2.Canny(blurred, 40, 120)
                    outline = 255 - edges
                else:  # silhouette
                    # Метод Оцу дает чистую черно-белую маску
                    _, binarized = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                    outline = binarized
                
                win.paint_image = Image.fromarray(outline).convert('L')
                win.paint_draw = ImageDraw.Draw(win.paint_image)
                refresh_canvas()
                save_canvas_to_var()
            except Exception as ex:
                messagebox.showerror("Error", f"Failed to load image:\n{ex}", parent=win)

        actions_frame = tk.Frame(toolbar, bg=C_SILVER)
        actions_frame.pack(fill='x', pady=2)

        btn_clear = tk.Button(actions_frame, text="Clear", bg=C_SILVER, bd=2, relief='raised', command=clear_canvas)
        btn_invert = tk.Button(actions_frame, text="Invert", bg=C_SILVER, bd=2, relief='raised', command=invert_canvas)
        btn_load = tk.Button(actions_frame, text="Load", bg=C_SILVER, bd=2, relief='raised', command=load_image_outline)

        btn_clear.pack(side='left', fill='x', expand=True, padx=1)
        btn_invert.pack(side='left', fill='x', expand=True, padx=1)
        btn_load.pack(side='left', fill='x', expand=True, padx=1)

        Tooltip(btn_clear, bi("Clear the entire canvas to white", "Полностью очистить холст в белый цвет"))
        Tooltip(btn_invert, bi("Invert colors (black <-> white)", "Инвертировать цвета (черный <-> белый)"))
        Tooltip(btn_load, bi("Load a photo and extract its contours/outlines", "Загрузить фото и извлечь его контуры (рисунок)"))

        tk.Frame(toolbar, bg=C_DARK_GRAY, height=2).pack(fill='x', pady=6)

        # 4. Секция выбора цвета
        tk.Label(toolbar, text="Overlay Color / Цвет", font=('MS Sans Serif', 8, 'bold'), bg=C_SILVER).pack(anchor='w', padx=2, pady=2)

        color_top_frame = tk.Frame(toolbar, bg=C_SILVER)
        color_top_frame.pack(fill='x', pady=2)

        color_preview = tk.Frame(color_top_frame, width=24, height=24, bd=2, relief='sunken')
        color_preview.pack(side='left', padx=4)
        color_preview.pack_propagate(False)

        color_box = tk.Frame(color_preview, bg='#00ff00')
        color_box.pack(fill='both', expand=True)

        def update_color_preview():
            r = int(self.vars['fx_paint_color_r'].get())
            g = int(self.vars['fx_paint_color_g'].get())
            b = int(self.vars['fx_paint_color_b'].get())
            hex_color = f"#{r:02x}{g:02x}{b:02x}"
            color_box.configure(bg=hex_color)

        update_color_preview()

        # Сетка образцов (2 ряда по 5 классических цветов Paint)
        swatches_frame = tk.Frame(toolbar, bg=C_SILVER)
        swatches_frame.pack(pady=4)

        classic_colors = [
            (0, 0, 0),        # Черный
            (128, 128, 128),  # Темно-серый
            (255, 0, 0),      # Красный
            (0, 255, 0),      # Зеленый
            (0, 0, 255),      # Синий
            
            (255, 255, 255),  # Белый
            (192, 192, 192),  # Светло-серый
            (255, 255, 0),    # Желтый
            (255, 0, 255),    # Пурпурный
            (0, 255, 255),    # Голубой
        ]

        def select_color(r, g, b):
            self.vars['fx_paint_color_r'].set(r)
            self.vars['fx_paint_color_g'].set(g)
            self.vars['fx_paint_color_b'].set(b)
            update_color_preview()

        for idx, (r, g, b) in enumerate(classic_colors):
            row_idx = idx // 5
            col_idx = idx % 5
            hex_c = f"#{r:02x}{g:02x}{b:02x}"
            btn = tk.Button(swatches_frame, bg=hex_c, width=2, height=0, bd=1, relief='raised',
                            command=lambda r=r, g=g, b=b: select_color(r, g, b))
            btn.grid(row=row_idx, column=col_idx, padx=1, pady=1)
            Tooltip(btn, bi(f"Set color to {hex_c}", f"Выбрать цвет {hex_c}"))

        from tkinter import colorchooser

        def choose_custom_color():
            r = int(self.vars['fx_paint_color_r'].get())
            g = int(self.vars['fx_paint_color_g'].get())
            b = int(self.vars['fx_paint_color_b'].get())
            initial = f"#{r:02x}{g:02x}{b:02x}"
            color_choice = colorchooser.askcolor(initialcolor=initial, parent=win)
            if color_choice and color_choice[0]:
                rc, gc, bc = color_choice[0]
                select_color(int(rc), int(gc), int(bc))

        btn_palette = tk.Button(color_top_frame, text="Palette...", font=('MS Sans Serif', 8), bg=C_SILVER, bd=2, relief='raised', command=choose_custom_color)
        btn_palette.pack(side='left', fill='x', expand=True, padx=4)
        Tooltip(btn_palette, bi("Open system color picker to select custom color", "Открыть системную палитру для выбора цвета"))

    def _build_overlay_dir_picker(self, body):
        bf = tk.Frame(body, bg=C_WHITE)
        bf.pack(fill='x', padx=10, pady=(4, 8))
        row = tk.Frame(bf, bg=C_WHITE); row.pack(fill='x')
        row.grid_columnconfigure(0, weight=1)
        ttk.Button(row, text='Select Overlay Folder...',
                   command=self.sel_ov, style='W95.TButton'
                   ).grid(row=0, column=0, sticky='ew')
        self._overlay_clear_btn = ttk.Button(
            row, text='X', width=3, style='W95.TButton', command=self.clear_overlays)
        self._overlay_clear_btn.grid(row=0, column=1, padx=(4, 0))
        Tooltip(self._overlay_clear_btn,
                'Clear overlay folder\nУбрать папку оверлеев')
        self._overlay_clear_btn.grid_remove()
        self.lbl_overlay_dir = tk.Label(bf, text='No folder selected',
                                        bg=C_WHITE, fg=C_DARK_GRAY,
                                        font=('Courier New', 9))
        self.lbl_overlay_dir.pack(anchor='w', pady=(2, 0))

    def _build_file_picker(self, parent, p):
        """Кнопка выбора файла + подпись с именем для ParamSpec kind='file'.

        Путь хранится в self.vars[p.key] как обычная строка cfg, поэтому
        подхватывается сохранением/загрузкой пресетов без доп. кода.
        """
        var = self.vars[p.key]
        bf = tk.Frame(parent, bg=C_WHITE)
        bf.pack(fill='x', padx=20, pady=2)

        lbl = tk.Label(bf, bg=C_WHITE, fg=C_DARK_GRAY, font=('Courier New', 9),
                       anchor='w')

        def _refresh(*_a):
            cur = var.get()
            lbl.configure(text=os.path.basename(cur) if cur else 'No file selected')

        def _pick():
            path = filedialog.askopenfilename(
                filetypes=[('Image files', '*.png *.jpg *.jpeg *.bmp *.webp')])
            if path:
                var.set(path)

        def _clear():
            var.set('')

        btns = tk.Frame(bf, bg=C_WHITE)
        btns.pack(fill='x')
        ttk.Button(btns, text=p.label, command=_pick,
                   style='W95.TButton').pack(side='left', fill='x', expand=True)
        ttk.Button(btns, text='×', width=3, command=_clear,
                   style='W95.TButton').pack(side='left', padx=(4, 0))
        lbl.pack(fill='x', pady=(2, 0))
        var.trace_add('write', _refresh)
        _refresh()
        if p.tooltip:
            Tooltip(lbl, p.tooltip)

    def _build_files_picker(self, parent, p):
        """Мульти-выбор файлов для ParamSpec kind='files'.

        Пути лежат в self.vars[p.key] JSON-списком, поэтому сохранение и
        загрузка пресетов работают без отдельного кода. Главная кнопка
        заменяет набор, `+` дописывает - так набор можно собрать из разных папок.
        """
        from vpc.effects.sprite_field import decode_paths, encode_paths

        var = self.vars[p.key]
        bf = tk.Frame(parent, bg=C_WHITE)
        bf.pack(fill='x', padx=20, pady=2)
        lbl = tk.Label(bf, bg=C_WHITE, fg=C_DARK_GRAY, font=('Courier New', 9),
                       anchor='w', justify='left')

        def _refresh(*_a):
            paths = decode_paths(var.get())
            if not paths:
                lbl.configure(text='No files selected')
                return
            names = [os.path.basename(x) for x in paths]
            more = f' +{len(names) - 3}' if len(names) > 3 else ''
            lbl.configure(text=f'{len(names)}: {", ".join(names[:3])}{more}')
            Tooltip(lbl, '\n'.join(paths))

        def _ask():
            return filedialog.askopenfilenames(filetypes=[
                ('Images / video / GIF',
                 '*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.webp '
                 '*.mp4 *.avi *.mov *.mkv *.webm'),
                ('All files', '*.*')])

        def _pick():
            picked = _ask()
            if picked:
                var.set(encode_paths(picked))

        def _add():
            picked = _ask()
            if not picked:
                return
            have = decode_paths(var.get())
            var.set(encode_paths(have + [x for x in picked if x not in have]))

        btns = tk.Frame(bf, bg=C_WHITE)
        btns.pack(fill='x')
        ttk.Button(btns, text=p.label, command=_pick,
                   style='W95.TButton').pack(side='left', fill='x', expand=True)
        btn_add = ttk.Button(btns, text='+', width=3, command=_add,
                             style='W95.TButton')
        btn_add.pack(side='left', padx=(4, 0))
        Tooltip(btn_add, bi('Add more files to the current set.',
                            'Дописать файлы к текущему набору.'))
        ttk.Button(btns, text='×', width=3, command=lambda: var.set(''),
                   style='W95.TButton').pack(side='left', padx=(4, 0))
        lbl.pack(fill='x', pady=(2, 0))
        var.trace_add('write', _refresh)
        _refresh()
        if p.tooltip and not decode_paths(var.get()):
            Tooltip(lbl, p.tooltip)

    def _get_source_aspect_ratio(self):
        if self.video_paths:
            path = self.video_paths[0]
            from vpc.render.source import is_image
            from vpc.render.image_source import imread_unicode
            if is_image(path):
                img = imread_unicode(path)
                if img is not None and img.shape[0] > 0:
                    return img.shape[1] / img.shape[0]
            else:
                cap = cv2.VideoCapture(path)
                try:
                    if cap.isOpened():
                        w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
                        h = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
                        if w > 0 and h > 0:
                            return w / h
                finally:
                    cap.release()
        return 16.0 / 9.0
