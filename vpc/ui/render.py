"""Запуск рендера, прогресс и отмена."""

from __future__ import annotations

import os
import random
import sys
import threading
import time
import tkinter as tk

from tkinter import filedialog

from ..render import BreakcoreEngine


def _wait_file_writable(path: str, timeout: float = 2.0) -> None:
    """Ждёт в цикле, пока `path` не откроется для эксклюзивной записи, либо пока не пройдёт `timeout` секунд.

    На Windows 11 cv2.VideoCapture использует backend Media Foundation (MSMF),
    который освобождает нижележащий файловый хендл ОС асинхронно через
    рабочие потоки MF после вызова cap.release(). Из-за этого хендл может
    оставаться живым ещё ~100-200 мс после того, как поток Python завершился
    и join() вернул управление. ffmpeg нужен доступ GENERIC_WRITE (без
    расшаривания на чтение), чтобы перезаписать файл; пока MSMF всё ещё
    держит его с FILE_SHARE_READ, такое открытие падает с
    ERROR_SHARING_VIOLATION. Эта функция повторяет попытку каждые 50 мс через
    Win32 API CreateFile с dwShareMode=0 (эксклюзивный доступ) - это самая
    строгая проверка: если она проходит, то и ffmpeg пройдёт.
    """
    if sys.platform != 'win32':
        return
    import ctypes
    k32 = ctypes.windll.kernel32
    # Явно задаём restype, чтобы Python получал знаковое 32-битное число.
    # Без этого ctypes и так по умолчанию использует c_int, но явное указание
    # избегает ловушки сравнения: INVALID_HANDLE_VALUE как c_int равен -1,
    # а ctypes.c_void_p(-1).value на 64-битной системе - это
    # 0xFFFFFFFFFFFFFFFF - как числа Python они не равны, хотя представляют
    # один и тот же хендл, из-за чего проверка тихо сломалась бы.
    k32.CreateFileW.restype = ctypes.c_long  # знаковое 32-бит; INVALID_HANDLE_VALUE → -1
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_NONE = 0
    OPEN_EXISTING = 3
    INVALID_HANDLE_VALUE = -1
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        h = k32.CreateFileW(path, GENERIC_WRITE, FILE_SHARE_NONE,
                            None, OPEN_EXISTING, 0, None)
        if h != INVALID_HANDLE_VALUE:
            k32.CloseHandle(h)
            return
        time.sleep(0.05)

class RenderControlMixin:
    # ─── рендер ───
    def _get_preview_seconds(self) -> float:
        """Читает длину превью из спинбокса, ограничивает диапазоном [1, 90].

        Изолирует движок от любого мусора, введённого пользователем в
        спинбокс (TclError у `.get()` на нечисловом вводе). При любой
        ошибке разбора откатывается на 5с, чтобы рендер всё равно был
        возможен.
        """
        try:
            v = float(self.var_preview_seconds.get())
        except (tk.TclError, ValueError, TypeError):
            v = 5.0
        return max(1.0, min(90.0, v))

    @staticmethod
    def _parse_timecode(text):
        """Разбирает 'сс', 'сс.с' или 'mm:ss(.s)' в секунды. Пусто/мусор -> None."""
        if text is None:
            return None
        s = str(text).strip()
        if not s:
            return None
        try:
            if ':' in s:
                parts = s.split(':')
                if len(parts) != 2:
                    return None
                m, sec = parts
                return max(0.0, float(m or 0) * 60.0 + float(sec or 0))
            return max(0.0, float(s))
        except (ValueError, TypeError):
            return None

    def _get_preview_window(self):
        """Возвращает (start, end) окна отрывка в секундах. end может быть None."""
        start = self._parse_timecode(self.var_preview_start.get()) or 0.0
        end = self._parse_timecode(self.var_preview_end.get())
        # Некорректный конец (<=start) трактуем как «до конца».
        if end is not None and end <= start:
            end = None
        return start, end

    def _warn_subtitle_window(self, mode, win_start, win_end):
        """Объективная проверка связки субтитры↔окно отрывка.

        Субтитры и окно живут на одном абсолютном таймлайне источника, поэтому
        реплики НЕ съезжают - но реплики с таймкодами вне окна просто не
        появятся в отрывке. Считаем, сколько реплик реально попадает в окно, и
        честно сообщаем об этом (это выглядит как «съехало», хотя тайминг точен).
        """
        if not self.vars.get('fx_subtitles') or not self.vars['fx_subtitles'].get():
            return
        from vpc.effects.subtitles import decode_subtitles
        try:
            cues = decode_subtitles(self.vars['fx_subtitles_data'].get())
        except Exception:
            cues = []
        if not cues:
            return
        t0 = win_start
        # DRAFT берёт 5 секунд от старта; preview/export - окно до end (или конца).
        if mode == 'draft':
            t1 = win_start + 5.0
        else:
            t1 = win_end if win_end is not None else float('inf')
        if t0 <= 0.001 and t1 == float('inf'):
            return   # окно = весь трек, все реплики на месте
        end_lbl = 'end' if t1 == float('inf') else f'{t1:g}s'
        inside = sum(1 for c in cues if c['t_start'] < t1 and c['t_end'] > t0)
        total = len(cues)
        if inside == 0:
            self.log(f'WARNING: none of your {total} subtitle cue(s) fall inside this '
                     f'excerpt [{t0:g}s -> {end_lbl}] - no subtitles will show here. '
                     f'Cues use absolute source timecodes; adjust the Excerpt or the cue '
                     f'timings so they overlap.')
        elif inside < total:
            self.log(f'NOTE: {inside}/{total} subtitle cue(s) fall inside this excerpt '
                     f'[{t0:g}s -> {end_lbl}]; the others are outside the window and will '
                     f'not appear (this is expected, not a drift).')

    def run(self, mode='final'):
        passthrough = bool(self.vars.get('passthrough_mode')
                           and self.vars['passthrough_mode'].get())
        if not self.video_paths:
            self.log('ERROR: Select a source video!')
            return
        if not passthrough and not self.audio_path:
            self.log('ERROR: Select an audio file '
                     '(or enable Passthrough mode in Cut Logic).')
            return
        cfg = self.get_current_config()
        cfg['_job'] = mode
        cfg['audio_path'] = self.audio_path
        cfg['video_paths'] = self.video_paths
        cfg['overlay_dir'] = self.overlay_dir

        # Окно отрывка применяется к draft/preview/export (но не к full render).
        win_start, win_end = self._get_preview_window()

        if mode in ('draft', 'preview', 'export'):
            self._warn_subtitle_window(mode, win_start, win_end)
            # PREVIEW/EXPORT рендерят выбранное окно в полном качестве экспорта;
            # DRAFT игнорирует конец окна и берёт быстрые 5с/480p от старта.
            cfg['preview_start'] = win_start
            cfg['preview_end'] = None if mode == 'draft' else win_end
            win_label = (f'{win_start:g}s'
                         + ('→end' if win_end is None else f'→{win_end:g}s'))

            if mode == 'export':
                cfg['render_mode'] = 'preview'   # полное качество, но на диск
                from vpc.render.sink import EXPORT_FORMATS
                fmt = EXPORT_FORMATS.get(cfg.get('video_codec', 'H.264 (MP4)'),
                                         EXPORT_FORMATS['H.264 (MP4)'])
                ext = fmt['ext']
                out = filedialog.asksaveasfilename(
                    defaultextension=f'.{ext}',
                    filetypes=[(ext.upper(), f'*.{ext}'), ('All files', '*.*')],
                    initialfile=f'excerpt_{random.randint(1000, 9999)}.{ext}')
                if not out:
                    return
                cfg['output_path'] = out
                cfg['max_duration'] = None
                self.log(f'Starting EXPORT EXCERPT ({win_label})...')
                self.progress.configure(mode='determinate', value=0)
            else:
                cfg['render_mode'] = mode
                cfg['max_duration'] = 5.0 if mode == 'draft' else None
                cfg['output_path'] = self.temp_preview_path
                label = ('DRAFT (5 sec · 480p)' if mode == 'draft'
                         else f'PREVIEW ({win_label})')
                self.log(f'Starting {label}...')
                self.progress.configure(mode='indeterminate'); self.progress.start(10)
        else:
            cfg['render_mode'] = 'final'
            # Полный рендер игнорирует окно отрывка.
            cfg['preview_start'] = 0.0
            cfg['preview_end'] = None
            # Выводим расширение контейнера из выбранной метки кодека,
            # чтобы диалог сохранения и ffmpeg-сток сходились по типу файла.
            from vpc.render.sink import EXPORT_FORMATS
            fmt = EXPORT_FORMATS.get(cfg.get('video_codec', 'H.264 (MP4)'),
                                     EXPORT_FORMATS['H.264 (MP4)'])
            ext = fmt['ext']
            out = filedialog.asksaveasfilename(
                defaultextension=f'.{ext}',
                filetypes=[(ext.upper(), f'*.{ext}'), ('All files', '*.*')],
                initialfile=f'disc_{random.randint(1000, 9999)}.{ext}')
            if not out:
                return
            # Если пользователь ввёл другое расширение, доверяем, но предупреждаем.
            user_ext = os.path.splitext(out)[1].lower().lstrip('.')
            if user_ext and user_ext != ext:
                self.log(f'WARNING: extension .{user_ext} does not match codec '
                         f'container .{ext} - keeping user extension.')
            cfg['output_path'] = out
            cfg['max_duration'] = None
            self.log('Starting FULL RENDER...')
            self.progress.configure(mode='determinate', value=0)

        if not self.overlay_dir and cfg.get('fx_overlay'):
            self.log('WARNING: Overlay folder not set - overlay effect skipped.')
        if cfg.get('fx_sfield'):
            from vpc.effects.sprite_field import decode_paths
            if not decode_paths(cfg.get('fx_sfield_files', '')):
                self.log('WARNING: No sprites selected - Sprite Field skipped.')

        for btn in (self.btn_draft, self.btn_preview, self.btn_export_excerpt, self.btn_run_full):
            btn.configure(state='disabled')
        # Кнопка Cancel работает наоборот: активна ровно во время рендера.
        self.btn_cancel_render.configure(state='normal', text='CANCEL RENDER')
        # Останавливаем воспроизведение перед рендером - рендер пишет в
        # temp_preview_path, а на Windows cv2.VideoCapture в цикле
        # воспроизведения держит файл открытым, из-за чего ffmpeg падает
        # или cv2 читает битые данные и падает с segfault на втором draft.
        if mode in ('draft', 'preview'):
            self.stop_and_clear_playback()
            # Windows 11 использует бэкенд Media Foundation (MSMF) для
            # cv2.VideoCapture. MSMF освобождает файловый хендл ОС
            # асинхронно через рабочие потоки MF ПОСЛЕ возврата
            # из cap.release(), поэтому даже после join потока
            # воспроизведения хендл может жить ещё ~100-200 мс.
            # ffmpeg нужен доступ GENERIC_WRITE для перезаписи
            # файла; если MSMF всё ещё держит его с FILE_SHARE_READ
            # (без разделения на запись), ffmpeg получает
            # ERROR_SHARING_VIOLATION и рендер молча падает или
            # крашится. Опрашиваем через CreateFile, пока файл не
            # станет доступен для записи.
            if sys.platform == 'win32' and os.path.exists(self.temp_preview_path):
                _wait_file_writable(self.temp_preview_path)
        threading.Thread(target=self._render_thread, args=(cfg,), daemon=True).start()

    def cancel_render(self):
        """Запрашивает кооперативную остановку текущего рендера.

        Движок проверяет `self.abort` на границах сегмента / кадра / пада
        (см. vpc/render/engine.py). Установка флага из потока GUI безопасна -
        CPython делает запись атрибута атомарной под GIL, а рабочий
        поток читает тот же атрибут.

        Замечание: определение сцен выполняется синхронно до цикла по
        сегментам и не имеет точки проверки abort, поэтому отмена
        может сработать только после этой фазы.
        """
        eng = self.engine
        if eng is not None and not eng.abort:
            eng.abort = True
            self.log('Cancel requested - finishing current frame and closing sink...')
            self.btn_cancel_render.configure(state='disabled', text='CANCELLING...')

    def _render_thread(self, cfg):
        job = cfg.get('_job', cfg['render_mode'])
        # is_preview: индикатор-«марширующий» прогресс + автопроигрывание temp.
        # Export рендерит в полном качестве, но пишет в пользовательский файл,
        # поэтому ведёт себя как full render (детерминантный прогресс, без
        # автопроигрывания).
        is_preview = job in ('draft', 'preview')

        def on_progress(message=None, value=None):
            if message:
                self.after(0, self.log, message)
            if not is_preview and value is not None:
                self.after(0, self.progress_var.set, value)

        # Сид: передаём только когда стоит замок. Без замка движок возьмёт
        # свежий - это прежнее поведение, каждый прогон новый дубль.
        from vpc.seed import parse as _parse_seed, fmt as _fmt_seed
        cfg['render_seed'] = (_parse_seed(self.var_seed_text.get())
                              if self.var_seed_lock.get() else None)

        engine = BreakcoreEngine(cfg, progress_callback=on_progress)
        # Публикуем ссылку на движок ДО engine.run(), чтобы быстрый
        # клик по Cancel между стартом потока и входом в run() всё равно сработал.
        self.engine = engine
        try:
            ok = engine.run(render_mode=cfg['render_mode'],
                            max_output_duration=cfg.get('max_duration'))
            label = {'draft': 'DRAFT', 'preview': 'PREVIEW',
                     'export': 'EXPORT EXCERPT'}.get(job, 'FULL RENDER')
            if engine.abort or not ok:
                # Не удаляем частичный результат автоматически - для
                # полного рендера путь выбирал сам пользователь и мог перезаписать
                # существующий файл. Просто логируем путь.
                self.after(0, self.log,
                           f"--- {label} CANCELLED. Partial output left at: "
                           f"{cfg['output_path']} ---")
            else:
                self.after(0, self.log,
                           f"--- {label} COMPLETE: {cfg['output_path']} ---")
                if is_preview:
                    self.after(0, self.start_playback, self.temp_preview_path)
        except Exception as e:
            self.after(0, self.log, f'ERROR: {e}')
        finally:
            # Показываем сид, которым рендер реально прошёл - даже без замка.
            # Это и есть ключевой жест: отрендерил, понравилось, нажал Lock.
            used = getattr(engine, 'last_seed', None)
            if used is not None:
                self.after(0, self.var_seed_text.set, _fmt_seed(used))
            self.engine = None
            for btn in (self.btn_draft, self.btn_preview, self.btn_export_excerpt, self.btn_run_full):
                self.after(0, lambda b=btn: b.configure(state='normal'))
            self.after(0, lambda: self.btn_cancel_render.configure(
                state='disabled', text='CANCEL RENDER'))
            self.after(0, self.progress.stop)
            self.after(0, self.progress_var.set, 0)
            if is_preview:
                self.after(0, self.progress.configure,
                           {'mode': 'determinate', 'value': 0})

