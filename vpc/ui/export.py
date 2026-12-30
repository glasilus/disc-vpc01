"""Вкладка EXPORT: частота кадров, разрешение, кодек и качество."""

from __future__ import annotations

from vpc.ui_fonts import UI_FONT
import tkinter as tk

from tkinter import ttk

from ..registry import bi
from ..render.quality import (TUNE_VALUES, QUALITY_PRESETS,
                              preset_names as quality_preset_names,
                              detect_preset as detect_quality)
from ..render.encoders import available_specs as available_encoder_specs
from .theme import C_SILVER, C_TEXT, C_WHITE
from .tooltip import Tooltip


class ExportPanelMixin:
    # ─── панель экспорта ───
    def _build_export_panel(self, parent):
        for w in parent.winfo_children():
            w.destroy()
        wr = tk.Frame(parent, bg=C_SILVER)
        wr.pack(fill='both', expand=True, padx=4, pady=4)

        # Частота кадров
        self._row_with_help(wr, 'Frame Rate', bi(
            'Output FPS. Higher = smoother and bigger files.',
            'FPS выходного видео. Выше - плавнее и тяжелее файл.'))
        fr = tk.Frame(wr, bg=C_SILVER); fr.pack(fill='x', padx=20, pady=2)
        tk.Label(fr, text='FPS:', bg=C_SILVER, width=10, anchor='w').pack(side='left')
        self.fps_combo = ttk.Combobox(fr, values=['12', '24', '30', '60'],
                                      style='W95.TCombobox', width=8)
        self.fps_combo.set('24'); self.fps_combo.pack(side='left', padx=4)
        self.fps_combo.bind('<<ComboboxSelected>>',
                            lambda e: self.vars['fps'].set(float(self.fps_combo.get())))
        # Кнопка Match source: читает нативный FPS загруженного исходного видео
        # через OpenCV и подставляет его в комбобокс + cfg. Полезно в режиме
        # passthrough (чтобы выход был битово точен по времени) и вне его (чтобы
        # пайплайн нарезки сэмплировал с нативной частотой источника). При
        # пустом выборе просто пишет ошибку в лог, а не падает.
        match_btn = ttk.Button(fr, text='Match source FPS',
                               command=self._fps_match_source,
                               style='W95.TButton')
        match_btn.pack(side='left', padx=4)
        Tooltip(match_btn, bi(
            "Read the native FPS of the currently loaded source video and use it. "
            "Requires Load Source Video to be set first.",
            "Считать нативный FPS текущего загруженного видео и поставить его. "
            "Сначала нужно загрузить источник через Load Source Video."))

        # Режим разрешения
        self._row_with_help(wr, 'Resolution Mode', bi(
            'preset = pick from 240p-1080p list. '
            'source = output matches the input video pixel-for-pixel. '
            'custom = type your own width/height.',
            'preset - выбрать из списка 240p-1080p. '
            'source - выход совпадает с источником пиксель в пиксель. '
            'custom - задать свои ширину/высоту.'))
        rmf = tk.Frame(wr, bg=C_SILVER); rmf.pack(fill='x', padx=20, pady=2)
        for val, lbl in [('preset', 'Preset'), ('source', 'Match source'), ('custom', 'Custom')]:
            tk.Radiobutton(rmf, text=lbl, variable=self.var_resolution_mode, value=val,
                           bg=C_SILVER, fg=C_TEXT, selectcolor=C_WHITE,
                           font=(UI_FONT, 9)).pack(side='left', padx=4)

        # Выпадающий список пресетов
        rr = tk.Frame(wr, bg=C_SILVER); rr.pack(fill='x', padx=20, pady=2)
        tk.Label(rr, text='Preset:', bg=C_SILVER, width=10, anchor='w').pack(side='left')
        self.res_combo = ttk.Combobox(rr, values=['240p', '360p', '480p', '720p', '1080p'],
                                      style='W95.TCombobox', width=12)
        self.res_combo.set('720p'); self.res_combo.pack(side='left', padx=4)

        # Произвольные ширина/высота
        cwf = tk.Frame(wr, bg=C_SILVER); cwf.pack(fill='x', padx=20, pady=2)
        tk.Label(cwf, text='Custom W×H:', bg=C_SILVER, width=12, anchor='w').pack(side='left')
        ttk.Spinbox(cwf, from_=64, to=7680, textvariable=self.vars['custom_w'],
                    width=8).pack(side='left', padx=2)
        tk.Label(cwf, text='×', bg=C_SILVER).pack(side='left')
        ttk.Spinbox(cwf, from_=64, to=4320, textvariable=self.vars['custom_h'],
                    width=8).pack(side='left', padx=2)

        # Пресет качества - удобная надстройка, заполняющая CRF / ffmpeg
        # preset / tune ниже. Выбор пункта записывает эти три поля;
        # ручное изменение любого из них переключает выпадающий список
        # обратно в 'Custom'. Ручное управление никогда не блокируется.
        self._row_with_help(wr, 'Quality', bi(
            'Convenience preset that fills CRF, ffmpeg Preset and Tune below. '
            "Pick 'Custom' or just edit any of those manually for full control. "
            'Archive = grain-tuned archival, High = visually lossless default, '
            'Web = smaller/faster, Compact = smallest watchable.',
            'Удобный пресет: заполняет CRF, ffmpeg Preset и Tune ниже одним кликом. '
            "'Custom' или ручное редактирование любого из полей - всё под контролем. "
            'Archive - архив с tune=grain, High - визуально без потерь по умолчанию, '
            'Web - меньше/быстрее, Compact - самый компактный смотрибельный.'))
        qf = tk.Frame(wr, bg=C_SILVER); qf.pack(fill='x', padx=20, pady=2)
        self.quality_combo = ttk.Combobox(
            qf, values=quality_preset_names(), textvariable=self.var_quality_preset,
            style='W95.TCombobox', width=12, state='readonly')
        self.quality_combo.pack(side='left', padx=4)
        self.quality_combo.bind('<<ComboboxSelected>>',
                                lambda e: self._on_quality_preset_changed())

        # CRF / кодек / preset (вручную)
        self._row_with_help(wr, 'Quality CRF', bi(
            '0 = lossless, 18 = visually lossless, 28 = small files, 51 = artifact art.',
            '0 - без потерь, 18 - визуально без потерь, 28 - малый размер, 51 - арт из '
            'артефактов.'))
        self._slider(wr, 'crf', 0, 51)

        self._row_with_help_popup(wr, 'Codec',
            short_tip=bi(
                'Codec / container combo. Click [?] for the full guide '
                '(use cases, HW encoders, fallback behaviour).',
                'Связка кодек / контейнер. Клик по [?] - полный гид '
                '(сценарии, аппаратные кодеры, fallback).'),
            full_text=bi(
            'Codec / container combination.\n\n'
            'GUIDE - pick by use case:\n'
            '• H.264 (MP4) - default. Universal compatibility, libx264 software '
            'encode. Always works. Use this if unsure.\n'
            '• H.265 (MP4/MKV) - ~30% smaller files at same quality, slower CPU '
            'encode. Less compatible playback (older devices, web embeds).\n'
            '• MKV variants - Matroska container. Use if MP4 muxer rejects your '
            'stream (rare; happens with some experimental codec settings).\n'
            '• ProRes (MOV) - editing-grade master, huge files, perfect for '
            'handing off to DaVinci/Premiere. Ignores CRF/preset/tune.\n'
            '• VP9 (WebM) - open codec for web. Slow encode.\n\n'
            'HARDWARE encoders (only listed if your ffmpeg supports them):\n'
            '• NVENC - NVIDIA GPU. Fast at 1080p+. Slight quality loss vs '
            'libx264 at the same bitrate.\n'
            '• QSV - Intel iGPU / Arc. Similar tradeoff.\n'
            '• AMF - AMD GPU on Windows.\n'
            '• VideoToolbox - Apple Silicon / Intel Macs.\n\n'
            'CAVEAT: HW encoders can be SLOWER than libx264 for sub-720p '
            'output (PCIe upload + driver init overhead). For ≤480p material, '
            'use H.264 (MP4).\n\n'
            'SAFETY: before each render the program runs a 1-second self-test '
            'against the chosen HW encoder. If the encoder hangs or errors '
            'out, the render automatically falls back to libx264 with a log '
            'note - no action needed from you. Result is cached for the '
            'session, so the test only fires once per HW encoder.',

            'Связка кодек/контейнер.\n\n'
            'ВЫБОР по сценарию:\n'
            '• H.264 (MP4) - по умолчанию. Универсальная совместимость, '
            'программный libx264. Работает всегда. Выбирайте если не уверены.\n'
            '• H.265 (MP4/MKV) - ~30% меньше файл при том же качестве, '
            'медленнее на CPU. Хуже совместимость (старые устройства, веб).\n'
            '• MKV-варианты - контейнер Matroska. Брать, если MP4 muxer '
            'не пропускает поток (редко; экспериментальные настройки).\n'
            '• ProRes (MOV) - мастер монтажного качества, огромные файлы, '
            'для передачи в DaVinci/Premiere. Игнорирует CRF/preset/tune.\n'
            '• VP9 (WebM) - открытый кодек для веба. Медленный.\n\n'
            'АППАРАТНЫЕ кодеры (показываются только если их есть в ffmpeg):\n'
            '• NVENC - GPU NVIDIA. Быстро на 1080p+. Чуть хуже качество '
            'на том же битрейте, чем libx264.\n'
            '• QSV - Intel iGPU / Arc. Похожий компромисс.\n'
            '• AMF - AMD GPU на Windows.\n'
            '• VideoToolbox - Apple Silicon / Intel Macs.\n\n'
            'ВАЖНО: HW-кодеры могут быть МЕДЛЕННЕЕ libx264 на разрешениях '
            'ниже 720p (PCIe-upload + инициализация драйвера). Для ≤480p '
            'материала используйте H.264 (MP4).\n\n'
            'БЕЗОПАСНОСТЬ: перед каждым рендером программа сама прогоняет '
            '1-секундный self-test выбранного HW-кодера. Если он зависает '
            'или ошибочный - рендер автоматически переключается на libx264 '
            'с записью в лог, никаких действий от вас не требуется. '
            'Результат кешируется на сессию: тест запускается один раз '
            'на каждый HW-кодек.'))
        cf = tk.Frame(wr, bg=C_SILVER); cf.pack(fill='x', padx=20, pady=2)
        # Список кодеков фильтруется при старте по `ffmpeg -encoders` -
        # аппаратные варианты (NVENC/QSV/AMF/VideoToolbox) показываются, только
        # если локальная сборка ffmpeg их реально поддерживает. Fallback в
        # engine.py на стороне рантайма покрывает случай, когда кодер
        # значится в списке, но не смог инициализироваться (нет драйвера, GPU занят и т.п.).
        codec_labels = [s.label for s in available_encoder_specs()]
        self.fmt_combo = ttk.Combobox(
            cf, values=codec_labels,
            style='W95.TCombobox', width=26, state='readonly')
        self.fmt_combo.set('H.264 (MP4)'); self.fmt_combo.pack(side='left', padx=4)

        self._row_with_help(wr, 'ffmpeg Preset', bi(
            'ultrafast = quick test, slow = best compression.',
            'ultrafast - быстрая проверка, slow - лучшее сжатие.'))
        ef = tk.Frame(wr, bg=C_SILVER); ef.pack(fill='x', padx=20, pady=2)
        self.preset_enc_combo = ttk.Combobox(
            ef, values=['ultrafast', 'fast', 'medium', 'slow'],
            style='W95.TCombobox', width=12)
        self.preset_enc_combo.set('medium'); self.preset_enc_combo.pack(side='left', padx=4)
        self.preset_enc_combo.bind('<<ComboboxSelected>>',
                                   lambda e: self._refresh_quality_label())

        # Tune - подсказка film/grain/animation/stillimage только для x264/x265.
        # 'none' означает, что флаг вообще не передаётся. Доступно и для других
        # кодеков, но там игнорируется дальше по цепочке (см. sink.py).
        self._row_with_help(wr, 'Tune', bi(
            'x264/x265 -tune hint. film = clean live action, grain = preserves '
            'noise (good for datamosh/glitch material), animation, stillimage. '
            "'none' = no -tune flag. Ignored for non-x264/x265 codecs.",
            'Подсказка -tune для x264/x265. film - чистое видео, grain - сохраняет '
            'шум (полезно для datamosh/глитча), animation, stillimage. '
            "'none' - флаг не передаётся. Игнорируется для других кодеков."))
        tf = tk.Frame(wr, bg=C_SILVER); tf.pack(fill='x', padx=20, pady=2)
        self.tune_combo = ttk.Combobox(
            tf, values=list(TUNE_VALUES), textvariable=self.var_tune,
            style='W95.TCombobox', width=12, state='readonly')
        self.tune_combo.pack(side='left', padx=4)
        self.tune_combo.bind('<<ComboboxSelected>>',
                             lambda e: self._refresh_quality_label())

        # Ручное изменение CRF переключает выпадающий список качества в Custom.
        # Trace добавляется один раз здесь, после появления var_quality_preset.
        # Защита от реентерабельности не даёт trace сработать во время
        # применения пресета (который сам пишет crf).
        self.vars['crf'].trace_add('write',
                                   lambda *_: self._refresh_quality_label())
        self._refresh_quality_label()

    # ─── синхронизация пресета качества ↔ ручных полей ───
    def _on_quality_preset_changed(self):
        """Выпадающий список качества изменился → записывает (crf, preset, tune)
        в ручные поля. 'Custom' - это маркер, он ничего не меняет."""
        name = self.var_quality_preset.get()
        spec = QUALITY_PRESETS.get(name)
        if spec is None:  # Custom или неизвестное значение
            return
        self._applying_quality = True
        try:
            self.vars['crf'].set(int(spec['crf']))
            if hasattr(self, 'preset_enc_combo'):
                self.preset_enc_combo.set(spec['export_preset'])
            self.var_tune.set(spec['tune'])
        finally:
            self._applying_quality = False

    def _refresh_quality_label(self):
        """Ручное поле изменилось → переключает выпадающий список качества на
        подходящий пресет (если есть), иначе 'Custom'. Пропускается, пока
        идёт применение пресета, чтобы избежать пинг-понга трейсов."""
        if getattr(self, '_applying_quality', False):
            return
        if not hasattr(self, 'quality_combo'):
            return
        try:
            crf = int(round(float(self.vars['crf'].get())))
        except (tk.TclError, TypeError, ValueError):
            return
        preset = (self.preset_enc_combo.get()
                  if hasattr(self, 'preset_enc_combo') else 'medium')
        tune = self.var_tune.get() or 'none'
        label = detect_quality(crf=crf, export_preset=preset, tune=tune)
        if self.var_quality_preset.get() != label:
            self.var_quality_preset.set(label)

    def _sync_silence_radio_visibility(self):
        """Скрывает радиокнопку 'Dim', пока активно скрытие color-fx."""
        radios = getattr(self, '_silence_radios', None)
        if not radios:
            return
        hide_dim = self.var_hide_color_fx.get()
        for val, btn in radios.items():
            if val == 'dim' and hide_dim:
                if btn.winfo_ismapped():
                    btn.pack_forget()
            else:
                if not btn.winfo_ismapped():
                    btn.pack(side='left', padx=4)
