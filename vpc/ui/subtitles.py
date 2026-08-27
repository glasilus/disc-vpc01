"""Редактор субтитров: отдельное окно с превью, списком реплик и таймкодами."""

from __future__ import annotations

import os
import json
import tkinter as tk

from tkinter import ttk
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk

from ..registry import bi
from .theme import (C_BLACK, C_DARK_GRAY, C_SILVER, C_TEXT, C_TUI_AMBER,
                    C_TUI_DIM, C_TUI_FG, C_TUI_RED, C_WHITE)
from .tooltip import Tooltip


class SubtitleEditorMixin:
    # ─── редактор субтитров ───
    def _open_subtitle_window(self):
        from tkinter import colorchooser
        from vpc.fonts import get_system_fonts, default_font_name
        from vpc.effects.subtitles import decode_subtitles, REF_H

        old = getattr(self, '_subtitle_win', None)
        if old and old.winfo_exists():
            old.lift(); old.focus_set(); return

        win = tk.Toplevel(self)
        win.title('Subtitle Editor / Редактор субтитров')
        win.configure(bg=C_SILVER)
        win.transient(self)
        self._subtitle_win = win

        # --- источник кадра для холста ---
        # Холст вписывается в бокс с сохранением пропорций - одинаково корректно
        # и для 16:9, и для вертикальных 9:16 (там холст высокий и узкий).
        ratio = self._get_source_aspect_ratio()
        BOX_W, BOX_H = 540, 500
        if ratio >= BOX_W / BOX_H:
            cw = BOX_W
            ch = int(round(cw / ratio))
        else:
            ch = BOX_H
            cw = int(round(ch * ratio))
        cw = max(200, cw)
        ch = max(150, ch)
        passthrough = bool(self.vars.get('passthrough_mode')
                           and self.vars['passthrough_mode'].get())
        win.cap = None
        win.static_rgb = None
        win.fps = 24.0
        win.nframes = 0
        win.duration = 0.0
        if self.video_paths:
            path = self.video_paths[0]
            from vpc.render.source import is_image
            if is_image(path):
                from vpc.render.image_source import imread_unicode
                img = imread_unicode(path)
                if img is not None:
                    win.static_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                win.duration = 10.0
            else:
                cap = cv2.VideoCapture(path)
                if cap.isOpened():
                    win.cap = cap
                    win.fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0) or 24.0
                    win.nframes = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                    win.duration = (win.nframes / win.fps) if win.fps else 0.0
                else:
                    cap.release()
        if win.duration <= 0:
            # Нет видео/длительности - берём длину аудио или запас, чтобы
            # скраббер и таймкоды всё равно работали.
            win.duration = 60.0

        # --- рабочее состояние ---
        win.cues = decode_subtitles(self.vars['fx_subtitles_data'].get())
        win.selected = None
        win.scrub_t = 0.0
        win.beats = None            # ленивая сетка битов
        win._drag = False
        win._syncing = False        # защита от обратной связи ползунка
        win.playing = False
        win._tick_id = None
        win.audio_data = None       # сэмплы для прослушивания (ленивая загрузка)
        win.sr = 0
        win._audio_failed = False
        win._tmp_audio = None       # temp-wav, извлечённый из видео (passthrough)
        win._last_fi = -1           # кэш кадра по индексу (сглаживает проигрывание)
        win._last_rgb = None
        try:
            import sounddevice as _sd
            import soundfile as _sf
            _AUDIO_OK = True
        except Exception:
            _sd = _sf = None
            _AUDIO_OK = False
        import time as _time
        fonts = get_system_fonts()
        font_names = sorted(fonts.keys())
        def_font = self.vars['fx_subtitles_font'].get() or default_font_name()

        def cur_defaults():
            """Глобальные дефолты эффекта из основного блока (для новых реплик)."""
            def _iv(k, d):
                try: return int(self.vars[k].get())
                except Exception: return d
            return dict(
                mode=self.vars['fx_subtitles_mode'].get() or 'overlay',
                color=[_iv('fx_subtitles_color_r', 255), _iv('fx_subtitles_color_g', 255),
                       _iv('fx_subtitles_color_b', 255)],
                size=_iv('fx_subtitles_size', 48),
                font=def_font,
            )

        # ── компоновка ──
        main = tk.Frame(win, bg=C_SILVER, padx=6, pady=6)
        main.pack(fill='both', expand=True)
        left = tk.Frame(main, bg=C_SILVER)
        left.pack(side='left', fill='both', expand=True)
        right = tk.Frame(main, bg=C_SILVER, width=210)
        right.pack(side='left', fill='y', padx=(6, 0))
        right.pack_propagate(False)

        # холст с фаской
        cframe = tk.Frame(left, bg=C_DARK_GRAY, bd=2, relief='sunken')
        cframe.pack()
        canvas = tk.Canvas(cframe, width=cw, height=ch, bg=C_BLACK,
                           highlightthickness=0)
        canvas.pack()
        win.canvas = canvas

        # LCD-таймкод + LED-счётчик реплик (стиль CD Player / Minesweeper)
        meter = tk.Frame(left, bg=C_SILVER)
        meter.pack(fill='x', pady=(4, 0))
        lcd = tk.Label(meter, text='00:00.0', bg=C_BLACK, fg=C_TUI_FG,
                       font=('Courier New', 15, 'bold'), bd=2, relief='sunken',
                       padx=8, width=9)
        lcd.pack(side='left')
        led = tk.Label(meter, text='000', bg=C_BLACK, fg=C_TUI_RED,
                       font=('Courier New', 15, 'bold'), bd=2, relief='sunken',
                       padx=6, width=4)
        led.pack(side='right')
        tk.Label(meter, text='CUES', bg=C_SILVER, fg=C_TEXT,
                 font=('MS Sans Serif', 8)).pack(side='right', padx=(0, 4))

        def _fmt_lcd(t):
            m = int(t // 60); s = t - m * 60
            return f'{m:02d}:{s:04.1f}'

        # осциллограмма аудио: помогает подбирать субтитры под звук. Кликабельна
        # (перемотка), рисует линию воспроизведения. Заполняется при загрузке аудио.
        WAVE_H = 46
        wave = tk.Canvas(left, width=cw, height=WAVE_H, bg=C_BLACK,
                         highlightthickness=0, bd=2, relief='sunken')
        wave.pack(fill='x', pady=(4, 0))
        win.wave = wave

        # скраббер + транспорт
        scrub = ttk.Scale(left, from_=0.0, to=max(0.01, win.duration),
                          orient='horizontal')
        scrub.pack(fill='x', pady=(2, 0))
        trans = tk.Frame(left, bg=C_SILVER)
        trans.pack(fill='x', pady=(2, 0))

        def set_scrub(t):
            t = max(0.0, min(win.duration, float(t)))
            win.scrub_t = t
            lcd.configure(text=_fmt_lcd(t))
            win._syncing = True
            try:
                scrub.set(t)
            finally:
                win._syncing = False
            redraw()

        def _step(dt):
            if win.playing:
                stop_play()
            set_scrub(win.scrub_t + dt)

        # Кнопка воспроизведения аудио (слушать и одновременно смотреть кадр).
        play_btn = tk.Button(trans, text='▶ Play', bg=C_SILVER, bd=2,
                             relief='raised', width=7, font=('MS Sans Serif', 8),
                             command=lambda: toggle_play())
        play_btn.pack(side='left', padx=(0, 4))
        Tooltip(play_btn, bi('Play/stop the audio from the current position while the '
                             'frame follows along.',
                             'Играть/стоп аудио с текущей позиции; кадр следует за звуком.'))

        for txt, dt, tip in (('|◀', -1e9, 'To start / В начало'),
                             ('◀◀', -1.0, '-1 s'),
                             ('◀', -1.0 / win.fps, '-1 frame / кадр'),
                             ('▶', 1.0 / win.fps, '+1 frame / кадр'),
                             ('▶▶', 1.0, '+1 s'),
                             ('▶|', 1e9, 'To end / В конец')):
            b = tk.Button(trans, text=txt, bg=C_SILVER, bd=2, relief='raised',
                          width=3, font=('MS Sans Serif', 8),
                          command=lambda d=dt: _step(d))
            b.pack(side='left', padx=1)
            Tooltip(b, tip)

        snap_var = tk.BooleanVar(value=False)
        snap_chk = tk.Checkbutton(trans, text='snap beat', variable=snap_var,
                                  bg=C_SILVER, font=('MS Sans Serif', 8),
                                  activebackground=C_SILVER)
        snap_chk.pack(side='right')
        Tooltip(snap_chk, bi('Snap set/typed timecodes to the nearest beat.',
                             'Притягивать таймкоды (set/ввод) к ближайшему биту.'))

        def get_beats():
            """Ленивая сетка битов: ручной BPM либо анализ аудио. Кэш на окно."""
            if win.beats is not None:
                return win.beats
            beats = []
            try:
                if bool(self.vars.get('use_manual_bpm') and self.vars['use_manual_bpm'].get()) \
                        and float(self.vars['manual_bpm'].get()) > 0:
                    period = 60.0 / float(self.vars['manual_bpm'].get())
                    n = int(win.duration / period) + 1
                    beats = [i * period for i in range(n)]
                elif self.audio_path:
                    import librosa
                    y, sr = librosa.load(self.audio_path, sr=None, mono=True)
                    _tempo, bf = librosa.beat.beat_track(y=y, sr=sr)
                    beats = list(librosa.frames_to_time(bf, sr=sr))
            except Exception as e:
                self.log(f'Subtitle beat grid unavailable: {e}')
                beats = []
            win.beats = beats
            return beats

        def snap_time(t):
            if not snap_var.get():
                return t
            beats = get_beats()
            if not beats:
                return t
            nearest = min(beats, key=lambda b: abs(b - t))
            return nearest if abs(nearest - t) <= 0.15 else t

        # ── правая панель: редактор выбранной реплики ──
        ed = tk.LabelFrame(right, text='Selected cue', bg=C_SILVER,
                           font=('MS Sans Serif', 8, 'bold'))
        ed.pack(fill='x')

        tk.Label(ed, text='Text', bg=C_SILVER, font=('MS Sans Serif', 8)).pack(anchor='w', padx=4)
        v_text = tk.StringVar()
        e_text = ttk.Entry(ed, textvariable=v_text)
        e_text.pack(fill='x', padx=4, pady=(0, 2))

        tk.Label(ed, text='Font', bg=C_SILVER, font=('MS Sans Serif', 8)).pack(anchor='w', padx=4)
        v_font = tk.StringVar(value=def_font)
        c_font = ttk.Combobox(ed, values=font_names, textvariable=v_font,
                              style='W95.TCombobox', state='readonly')
        c_font.pack(fill='x', padx=4, pady=(0, 2))

        srow = tk.Frame(ed, bg=C_SILVER); srow.pack(fill='x', padx=4)
        tk.Label(srow, text='Size', bg=C_SILVER, font=('MS Sans Serif', 8)).pack(side='left')
        v_size = tk.IntVar(value=48)
        l_size = tk.Label(srow, textvariable=v_size, bg=C_SILVER, width=4,
                          font=('MS Sans Serif', 8))
        l_size.pack(side='right')
        s_size = ttk.Scale(ed, from_=8, to=200, orient='horizontal',
                           command=lambda v: (v_size.set(int(float(v))), on_field_change()))
        s_size.pack(fill='x', padx=4, pady=(0, 2))

        mrow = tk.Frame(ed, bg=C_SILVER); mrow.pack(fill='x', padx=4, pady=2)
        tk.Label(mrow, text='Mode', bg=C_SILVER, font=('MS Sans Serif', 8)).pack(side='left')
        v_mode = tk.StringVar(value='overlay')
        c_mode = ttk.Combobox(mrow, values=['overlay', 'lag', 'warp_video', 'lag_warp'],
                              textvariable=v_mode, style='W95.TCombobox',
                              state='readonly', width=10)
        c_mode.pack(side='right')

        crow = tk.Frame(ed, bg=C_SILVER); crow.pack(fill='x', padx=4, pady=2)
        tk.Label(crow, text='Color', bg=C_SILVER, font=('MS Sans Serif', 8)).pack(side='left')
        v_color = [255, 255, 255]
        swatch = tk.Frame(crow, bg='#ffffff', width=22, height=16, bd=2, relief='sunken')
        swatch.pack(side='right'); swatch.pack_propagate(False)

        def pick_color():
            if win.selected is None:
                self.log('Subtitles: select or add a cue first to set its colour.')
                return
            init = '#%02x%02x%02x' % tuple(int(c) for c in v_color)
            win.lift()
            try:
                res = colorchooser.askcolor(color=init, parent=win,
                                            title='Cue colour / Цвет реплики')
            except Exception as e:
                self.log(f'Colour picker failed: {e}')
                return
            if res and res[0]:
                v_color[:] = [int(c) for c in res[0]]
                swatch.configure(bg='#%02x%02x%02x' % tuple(v_color))
                on_field_change()
        btn_color = tk.Button(crow, text='…', bg=C_SILVER, bd=2, relief='raised',
                              width=2, command=pick_color)
        btn_color.pack(side='right', padx=(0, 3))

        trow = tk.Frame(ed, bg=C_SILVER); trow.pack(fill='x', padx=4, pady=2)
        tk.Label(trow, text='Start', bg=C_SILVER, font=('MS Sans Serif', 8)).grid(row=0, column=0, sticky='w')
        v_start = tk.StringVar()
        ttk.Entry(trow, textvariable=v_start, width=7).grid(row=0, column=1, padx=2)
        tk.Button(trow, text='◉', bg=C_SILVER, bd=2, relief='raised', width=2,
                  command=lambda: (v_start.set(f'{snap_time(win.scrub_t):.2f}'), on_field_change())
                  ).grid(row=0, column=2)
        tk.Label(trow, text='End', bg=C_SILVER, font=('MS Sans Serif', 8)).grid(row=1, column=0, sticky='w')
        v_end = tk.StringVar()
        ttk.Entry(trow, textvariable=v_end, width=7).grid(row=1, column=1, padx=2)
        tk.Button(trow, text='◉', bg=C_SILVER, bd=2, relief='raised', width=2,
                  command=lambda: (v_end.set(f'{snap_time(win.scrub_t):.2f}'), on_field_change())
                  ).grid(row=1, column=2)
        Tooltip(trow, bi('◉ grabs the current scrubber time.',
                         '◉ берёт текущее время скраббера.'))

        arow = tk.Frame(ed, bg=C_SILVER); arow.pack(fill='x', padx=4, pady=(4, 4))
        tk.Button(arow, text='+ Add', bg=C_SILVER, bd=2, relief='raised',
                  command=lambda: add_cue()).pack(side='left', expand=True, fill='x', padx=1)
        tk.Button(arow, text='Dup', bg=C_SILVER, bd=2, relief='raised',
                  command=lambda: dup_cue()).pack(side='left', expand=True, fill='x', padx=1)
        tk.Button(arow, text='Delete', bg=C_SILVER, bd=2, relief='raised',
                  command=lambda: del_cue()).pack(side='left', expand=True, fill='x', padx=1)

        # список реплик
        tk.Label(right, text='Cues', bg=C_SILVER,
                 font=('MS Sans Serif', 8, 'bold')).pack(anchor='w', pady=(6, 0))
        lb_frame = tk.Frame(right, bg=C_DARK_GRAY, bd=2, relief='sunken')
        lb_frame.pack(fill='both', expand=True)
        listbox = tk.Listbox(lb_frame, bg=C_WHITE, font=('MS Sans Serif', 8),
                             activestyle='none', highlightthickness=0, bd=0)
        listbox.pack(fill='both', expand=True)

        # ── логика ──
        def _color_hex(c):
            return '#%02x%02x%02x' % (int(c[0]), int(c[1]), int(c[2]))

        # ── аудио: загрузка, осциллограмма, воспроизведение ──
        def ensure_audio():
            """Ленивая загрузка аудио: внешний файл, либо (passthrough) извлечение
            из видео. Возвращает True, если сэмплы готовы."""
            if win.audio_data is not None:
                return True
            if win._audio_failed or not _AUDIO_OK:
                return False
            src = self.audio_path
            if not src and self.video_paths:
                from vpc.render.source import is_image
                p0 = self.video_paths[0]
                if not is_image(p0):
                    try:
                        from vpc.render.engine_setup import extract_audio_track
                        self.log('Subtitle editor: extracting audio from video...')
                        src = extract_audio_track(p0, self.log)
                        win._tmp_audio = src
                    except Exception as e:
                        self.log(f'Audio extract failed: {e}')
            if not src:
                win._audio_failed = True
                return False
            try:
                data, sr = _sf.read(src, dtype='float32', always_2d=False)
                if getattr(data, 'ndim', 1) > 1:
                    data = data.mean(axis=1)
                win.audio_data = np.ascontiguousarray(data, dtype=np.float32)
                win.sr = int(sr) or 44100
                adur = len(win.audio_data) / win.sr if win.sr else 0.0
                # В обычном режиме длину таймлайна задаёт песня; в passthrough - видео.
                if not passthrough and adur > 0:
                    win.duration = adur
                    scrub.configure(to=max(0.01, win.duration))
                build_wave()
                return True
            except Exception as e:
                self.log(f'Audio load failed: {e}')
                win._audio_failed = True
                return False

        def build_wave():
            wave.delete('all')
            data = win.audio_data
            if data is None or len(data) == 0:
                return
            n = max(16, cw)
            edges = np.linspace(0, len(data), n + 1).astype(np.int64)
            env = np.zeros(n, np.float32)
            absd = np.abs(data)
            for i in range(n):
                a, b = edges[i], max(edges[i] + 1, edges[i + 1])
                env[i] = absd[a:b].max() if b > a else 0.0
            peak = float(env.max()) or 1.0
            mid = WAVE_H / 2.0
            for x in range(n):
                h = (env[x] / peak) * (WAVE_H / 2.0 - 1)
                wave.create_line(x, mid - h, x, mid + h, fill=C_TUI_DIM)

        def draw_playhead():
            wave.delete('ph')
            if win.duration <= 0:
                return
            x = int(win.scrub_t / win.duration * cw)
            wave.create_line(x, 0, x, WAVE_H, fill=C_TUI_AMBER, tags='ph')

        def _play_tick():
            if not win.playing:
                return
            t = win._play_t0 + (_time.monotonic() - win._play_wall0)
            if t >= win.duration:
                set_scrub(win.duration)
                stop_play()
                return
            set_scrub(t)
            win._tick_id = win.after(40, _play_tick)

        def start_play():
            if win.playing:
                return
            if not _AUDIO_OK:
                self.log('Audio backend unavailable (sounddevice / soundfile).')
                return
            if not ensure_audio() or win.audio_data is None:
                self.log('No audio available for this source.')
                return
            i0 = int(win.scrub_t * win.sr)
            if i0 >= len(win.audio_data):
                i0 = 0
                set_scrub(0.0)
            try:
                _sd.stop()
                _sd.play(win.audio_data[i0:], win.sr)
            except Exception as e:
                self.log(f'Audio playback failed: {e}')
                return
            win.playing = True
            win._play_wall0 = _time.monotonic()
            win._play_t0 = win.scrub_t
            play_btn.configure(text='⏸ Stop', relief='sunken')
            _play_tick()

        def stop_play():
            win.playing = False
            try:
                if _sd is not None:
                    _sd.stop()
            except Exception:
                pass
            if win._tick_id:
                try: win.after_cancel(win._tick_id)
                except Exception: pass
                win._tick_id = None
            play_btn.configure(text='▶ Play', relief='raised')

        def toggle_play():
            stop_play() if win.playing else start_play()

        def frame_at(t):
            if win.static_rgb is not None:
                return win.static_rgb
            if win.cap is None:
                return None
            fi = int(t * win.fps)
            fi = max(0, min(fi, max(0, win.nframes - 1)))
            # Кэш по индексу: при мелком движении/проигрывании один кадр видео
            # не перечитывается многократно (cv2.seek дорогой).
            if fi == win._last_fi and win._last_rgb is not None:
                return win._last_rgb
            try:
                win.cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
                ok, bgr = win.cap.read()
                if not ok:
                    return win._last_rgb
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                win._last_fi = fi
                win._last_rgb = rgb
                return rgb
            except cv2.error:
                return win._last_rgb

        def _draw_cue(i, cue, ghost=False):
            px = max(6, int(round((cue['size'] or 48) * ch / REF_H)))
            fname = cue['font'] or def_font
            x = int(cue['x'] * cw); y = int(cue['y'] * ch)
            col = _color_hex(cue['color'] or [255, 255, 255])
            item = canvas.create_text(
                x, y, text=cue['text'] or ' ', fill=col, anchor='center',
                font=(fname, -px), justify=cue.get('align', 'center'),
                tags=('cue', f'cue{i}'))
            if i == win.selected:
                bb = canvas.bbox(item)
                if bb:
                    canvas.create_rectangle(bb[0] - 3, bb[1] - 3, bb[2] + 3, bb[3] + 3,
                                            outline=C_TUI_AMBER,
                                            dash=(2, 2) if ghost else (4, 2))
                    if ghost:
                        canvas.create_text(x, bb[1] - 8, text='(outside its time)',
                                           fill=C_TUI_AMBER, font=('MS Sans Serif', 7))

        def redraw():
            canvas.delete('all')
            rgb = frame_at(win.scrub_t)
            if rgb is not None:
                try:
                    disp = cv2.resize(rgb, (cw, ch), interpolation=cv2.INTER_AREA)
                    win._photo = ImageTk.PhotoImage(Image.fromarray(disp))
                    canvas.create_image(0, 0, image=win._photo, anchor='nw')
                except Exception:
                    canvas.create_rectangle(0, 0, cw, ch, fill=C_DARK_GRAY, outline='')
            else:
                canvas.create_rectangle(0, 0, cw, ch, fill=C_DARK_GRAY, outline='')
                canvas.create_text(cw // 2, ch // 2, text='no video source',
                                   fill=C_WHITE, font=('MS Sans Serif', 10))
            # активные реплики
            t = win.scrub_t
            selected_active = False
            for i, cue in enumerate(win.cues):
                if cue['t_start'] <= t < cue['t_end']:
                    _draw_cue(i, cue)
                    if i == win.selected:
                        selected_active = True
            # Выбранную реплику показываем ВСЕГДА (даже вне её окна времени),
            # чтобы её можно было двигать, не подгоняя сначала таймкоды.
            if (win.selected is not None and not selected_active
                    and 0 <= win.selected < len(win.cues)):
                _draw_cue(win.selected, win.cues[win.selected], ghost=True)
            led.configure(text=f'{len(win.cues):03d}')
            draw_playhead()

        def refresh_list(keep=True):
            listbox.delete(0, 'end')
            for cue in win.cues:
                txt = (cue['text'][:14] + '…') if len(cue['text']) > 15 else cue['text']
                listbox.insert('end', f"{cue['t_start']:.1f}-{cue['t_end']:.1f} {txt}")
            if keep and win.selected is not None and 0 <= win.selected < len(win.cues):
                listbox.selection_clear(0, 'end')
                listbox.selection_set(win.selected)

        def save():
            self._updating_subtitle_var = True
            try:
                self.vars['fx_subtitles_data'].set(json.dumps(win.cues, ensure_ascii=False))
            finally:
                self._updating_subtitle_var = False

        def load_editor(cue):
            win._loading = True
            try:
                v_text.set(cue['text'])
                v_font.set(cue['font'] or def_font)
                v_size.set(int(cue['size'] or 48))
                s_size.set(int(cue['size'] or 48))
                v_mode.set(cue['mode'] or (self.vars['fx_subtitles_mode'].get() or 'overlay'))
                v_color[:] = list(cue['color'] or [255, 255, 255])
                swatch.configure(bg=_color_hex(v_color))
                v_start.set(f"{cue['t_start']:.2f}")
                v_end.set(f"{cue['t_end']:.2f}")
            finally:
                win._loading = False

        def select_cue(idx, jump=True):
            win.selected = idx
            if idx is not None and 0 <= idx < len(win.cues):
                cue = win.cues[idx]
                load_editor(cue)
                # Если скраббер вне окна реплики - прыгаем в её середину, чтобы
                # субтитр сразу появился на холсте и его можно было двигать.
                if jump and not (cue['t_start'] <= win.scrub_t < cue['t_end']):
                    if not win.playing:
                        mid = min(win.duration, (cue['t_start'] + cue['t_end']) / 2.0)
                        set_scrub(mid)
                        refresh_list()
                        return
            refresh_list()
            redraw()

        def on_field_change(*_):
            if getattr(win, '_loading', False) or win.selected is None:
                return
            if not (0 <= win.selected < len(win.cues)):
                return
            cue = win.cues[win.selected]
            cue['text'] = v_text.get()
            cue['font'] = v_font.get() or def_font
            cue['size'] = int(v_size.get())
            cue['mode'] = v_mode.get()
            cue['color'] = list(v_color)
            t0 = snap_time(self._parse_timecode(v_start.get()) or 0.0)
            t1 = self._parse_timecode(v_end.get())
            t1 = snap_time(t1) if t1 is not None else t0 + 2.0
            if t1 <= t0:
                t1 = t0 + 0.1
            cue['t_start'], cue['t_end'] = t0, t1
            refresh_list()
            redraw()
            save()

        def add_cue():
            d = cur_defaults()
            t0 = snap_time(win.scrub_t)
            cue = {'text': 'TEXT', 'x': 0.5, 'y': 0.85, 'align': 'center',
                   'size': d['size'], 'font': d['font'], 'mode': d['mode'],
                   'color': list(d['color']), 't_start': t0, 't_end': t0 + 2.0}
            win.cues.append(cue)
            select_cue(len(win.cues) - 1)
            save()

        def dup_cue():
            if win.selected is None:
                return
            import copy
            cue = copy.deepcopy(win.cues[win.selected])
            # Смещаем копию чуть вниз, чтобы она не пряталась ровно под оригиналом
            # (перекрытие по времени при этом сохраняется - это допустимо).
            cue['y'] = min(1.0, (cue.get('y', 0.85)) + 0.06)
            win.cues.append(cue)
            select_cue(len(win.cues) - 1, jump=False)
            save()

        def del_cue():
            if win.selected is None:
                return
            del win.cues[win.selected]
            win.selected = None
            refresh_list(keep=False)
            redraw()
            save()

        # привязки полей
        v_text.trace_add('write', on_field_change)
        c_font.bind('<<ComboboxSelected>>', on_field_change)
        c_mode.bind('<<ComboboxSelected>>', on_field_change)
        v_start.trace_add('write', on_field_change)
        v_end.trace_add('write', on_field_change)

        def on_list_select(_e):
            sel = listbox.curselection()
            if sel:
                select_cue(sel[0])
        listbox.bind('<<ListboxSelect>>', on_list_select)
        listbox.bind('<Double-Button-1>', on_list_select)

        def on_scale(v):
            if win._syncing:
                return
            if win.playing:
                stop_play()
            set_scrub(float(v))
        scrub.configure(command=on_scale)

        def on_wave_seek(e):
            if win.playing:
                stop_play()
            set_scrub(max(0.0, min(1.0, e.x / cw)) * win.duration)
        wave.bind('<Button-1>', on_wave_seek)
        wave.bind('<B1-Motion>', on_wave_seek)

        # drag реплики по холсту
        def on_canvas_press(e):
            items = canvas.find_withtag('cue')
            # ищем ближайший активный текст среди нарисованных
            hit = None
            for it in reversed(items):
                bb = canvas.bbox(it)
                if bb and bb[0] - 4 <= e.x <= bb[2] + 4 and bb[1] - 4 <= e.y <= bb[3] + 4:
                    hit = it; break
            if hit is None:
                return
            tags = canvas.gettags(hit)
            for tg in tags:
                if tg.startswith('cue') and tg != 'cue':
                    idx = int(tg[3:])
                    win._drag = True
                    select_cue(idx, jump=False)
                    return

        def on_canvas_drag(e):
            if not win._drag or win.selected is None:
                return
            cue = win.cues[win.selected]
            cue['x'] = max(0.0, min(1.0, e.x / cw))
            cue['y'] = max(0.0, min(1.0, e.y / ch))
            redraw()

        def on_canvas_release(_e):
            if win._drag:
                win._drag = False
                save()

        canvas.bind('<Button-1>', on_canvas_press)
        canvas.bind('<B1-Motion>', on_canvas_drag)
        canvas.bind('<ButtonRelease-1>', on_canvas_release)

        def on_close():
            stop_play()
            save()
            if win.cap is not None:
                try: win.cap.release()
                except Exception: pass
            if win._tmp_audio and os.path.exists(win._tmp_audio):
                try: os.remove(win._tmp_audio)
                except OSError: pass
            win.destroy()
            self._subtitle_win = None
        win.protocol('WM_DELETE_WINDOW', on_close)

        win.geometry(f'{cw + 250}x{max(ch + 200, 560)}')
        win.minsize(cw + 250, 520)
        refresh_list(keep=False)
        # Предзагружаем аудио заранее только если есть внешний файл (быстро);
        # в passthrough извлечение из видео дороже - грузим по кнопке Play.
        if _AUDIO_OK and self.audio_path:
            ensure_audio()
        set_scrub(0.0)
        # Автовыбор первой реплики, чтобы редактор (в т.ч. кнопка цвета) сразу
        # был активен, а не молчал до ручного выделения.
        if win.cues:
            select_cue(0)

    def _setup_paint_canvas_trace(self):
        self.vars['fx_paint_canvas_data'].trace_add('write', self._on_paint_canvas_data_changed)

    def _on_paint_canvas_data_changed(self, *args):
        if getattr(self, '_updating_canvas_var', False):
            return
        win = getattr(self, '_paint_win', None)
        if win and win.winfo_exists():
            raw_data = self.vars['fx_paint_canvas_data'].get()
            canvas_w = win.canvas_w
            canvas_h = win.canvas_h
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
            if hasattr(win, 'refresh_canvas'):
                win.refresh_canvas()

