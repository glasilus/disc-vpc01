"""Вкладка COLOR MATCH: грейд по референсу."""

from __future__ import annotations

import os
import tkinter as tk

from tkinter import filedialog, ttk
import cv2
import numpy as np
from PIL import Image, ImageTk

from ..registry import bi
from .theme import C_DARK_GRAY, C_SILVER, C_TEXT, C_WHITE
from .tooltip import Tooltip
from . import spec as S


class ColorPanelMixin:
    # ─── COLOR MATCH ───
    #
    # Раскладка снята с диалога «Variations» из Photoshop 5 (1998, тот же
    # чиселёный серый Win95): сверху пара «до / после», рядом регуляторы, снизу
    # ряд миниатюр. У нас миниатюры не сгенерированные варианты, а реальные
    # референсы пользователя, а вместо ползунка Fine-Coarse три регулятора силы.
    #
    # Вкладка своя, а не блок в аккордеоне эффектов: это ступень ПОСЛЕ всей
    # цепочки, а не фильтр внутри неё. В EXPORT ей тоже не место - там страница
    # кодировщика, и грейд рядом с CRF читался бы как настройка сжатия.

    _GRADE_MODES = ('off', 'whole track', 'along track')
    _EMIT_MODES = ('off', 'projector')
    _GRADE_CLIP_EXTS = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.m4v',
                        '.wmv', '.flv', '.gif'}

    @staticmethod
    def _grade_mode_key(label):
        """Подпись в списке -> имя режима для движка."""
        return {'whole track': 'whole', 'along track': 'along'}.get(label, 'off')

    def _build_color_panel(self, parent):
        for w in parent.winfo_children():
            w.destroy()
        wr = tk.Frame(parent, bg=C_SILVER)
        wr.pack(fill='both', expand=True, padx=6, pady=6)

        on = lambda: self.vars['grade_mode'].get() != 'off'
        emit_on = lambda: self.vars['emit_mode'].get() != 'off'
        self.build_rows(wr, [
            S.Custom(self._build_grade_head, tag='grade_head'),
            S.Section('COLOR MATCH'),
            S.Combo('grade_mode', 'Match', self._GRADE_MODES, bi(
                'off = no grading at all, the frame goes out untouched. '
                'whole track = every reference folded into one look for the entire '
                'video. along track = the references are walked in order.',
                'off - грейда нет вообще, кадр уходит нетронутым. '
                'whole track - все референсы сводятся в один вид на весь ролик. '
                'along track - очередь референсов проходится от начала к концу.')),
            S.Group(watch=['grade_mode'], visible_when=on, rows=[
                S.Slider('grade_palette', 'Palette', 0, 100, bi(
                    'How far to follow the hue and saturation of the reference. '
                    'Brightness is left to Tone.',
                    'Насколько следовать оттенку и насыщенности референса. '
                    'Яркость не трогает - это дело Tone.')),
                S.Slider('grade_tone', 'Tone', 0, 100, bi(
                    'How far to follow the brightness distribution: contrast and '
                    'black point.',
                    'Насколько следовать распределению яркости: контраст и точка '
                    'чёрного.')),
                S.Slider('grade_light', 'Light', 0, 100, bi(
                    'How far to follow WHERE the light falls in the reference, not '
                    'what colour it is. The most aggressive of the three.',
                    'Насколько следовать тому, КУДА в референсе падает свет, а не '
                    'какой он. Самый агрессивный из трёх.')),
                S.Spacer(6),
                S.Custom(self._build_grade_refs, tag='grade_refs'),
            ]),
            S.Spacer(10),
            S.Section('PROJECTOR'),
            S.Combo('emit_mode', 'Output', self._EMIT_MODES, bi(
                'off = the frame goes out as it is, for a screen. projector = the '
                'frame is prepared for a dark room: shadows are cut to true black so '
                'they vanish along with the edges of the picture, and the bright parts '
                'are pushed up so they read as emitted light.',
                'off - кадр уходит как есть, под экран. projector - кадр готовится под '
                'тёмный зал: тени подрезаются в честный ноль и исчезают вместе с '
                'границами картинки, а светлое разгоняется и читается как свечение.')),
            S.Group(watch=['emit_mode'], visible_when=emit_on, rows=[
                S.Slider('emit_black', 'Black Point', 0, 64, bi(
                    'Everything below this level goes to zero. Raise it until the dark '
                    'parts of the frame stop glowing grey on the wall.',
                    'Всё ниже этого уровня уходит в ноль. Поднимайте, пока тёмные части '
                    'кадра не перестанут светиться серым на стене.')),
                S.Slider('emit_gamma', 'Gamma', 0.5, 2.5, bi(
                    'Midtones after the cut. Below 1 lifts them back, above 1 leaves '
                    'only the brightest.',
                    'Средние тона после подрезки. Ниже 1 возвращает их, выше 1 оставляет '
                    'только самое яркое.')),
                S.Slider('emit_gain', 'Highlight Gain', 100, 250, bi(
                    'How hard the top of the range is pushed. Weighted towards the '
                    'highlights, so midtones stay where Gamma put them.',
                    'Насколько разгоняется верх диапазона. Взвешено в сторону светов, '
                    'поэтому середина остаётся там, куда её поставила Gamma.')),
            ]),
        ])

        for key in ('grade_mode', 'grade_palette', 'grade_tone', 'grade_light',
                    'emit_mode', 'emit_black', 'emit_gamma', 'emit_gain'):
            self.vars[key].trace_add('write', self._schedule_grade_preview)
        self.vars['grade_mode'].trace_add('write',
                                          lambda *_a: self._refresh_grade_refs())
        self._refresh_grade_refs()

    def _build_grade_head(self, parent):
        """пара «до / после»; после - это обе ступени сразу, грейд и проектор"""
        top = tk.Frame(parent, bg=self._parent_bg(parent))
        top.pack(fill='x', padx=6, pady=(4, 6))
        self._grade_thumb_orig = self._grade_preview_box(top, 'Original')
        self._grade_thumb_out = self._grade_preview_box(top, 'Output')
        return top

    def _build_grade_refs(self, parent):
        bg = self._parent_bg(parent)
        holder = tk.Frame(parent, bg=bg)
        holder.pack(fill='x')

        hdr = tk.Frame(holder, bg=bg)
        hdr.pack(fill='x', padx=6, pady=(0, 2))
        tk.Label(hdr, text='References', bg=bg, fg=C_TEXT,
                 font=('MS Sans Serif', 9, 'bold')).pack(side='left')
        ttk.Button(hdr, text='X', width=3, style='W95.TButton',
                   command=self._clear_grade_refs).pack(side='right')
        ttk.Button(hdr, text='Add...', width=8, style='W95.TButton',
                   command=self._add_grade_refs).pack(side='right', padx=(0, 4))

        self._grade_refs_hint = tk.Label(holder, text='', bg=bg, fg=C_DARK_GRAY,
                                         font=('MS Sans Serif', 8),
                                         justify='left', anchor='w')
        self._grade_refs_hint.pack(fill='x', padx=6)
        self._grade_strip = tk.Frame(holder, bg=bg)
        self._grade_strip.pack(fill='x', padx=6, pady=(2, 0))
        return holder

    _GRADE_THUMB = (148, 84)

    def _grade_preview_box(self, parent, caption):
        """Утопленная рамка с подписью, пара Original / Match."""
        holder = tk.Frame(parent, bg=C_SILVER)
        holder.pack(side='left', padx=(0, 6))
        tk.Label(holder, text=caption, bg=C_SILVER, fg=C_TEXT,
                 font=('MS Sans Serif', 8)).pack(anchor='w')
        # размер задаёт рамка: у Label width/height - это символы и строки
        w, h = self._GRADE_THUMB
        cage = tk.Frame(holder, width=w + 4, height=h + 4, bg=C_SILVER)
        cage.pack()
        cage.pack_propagate(False)
        box = tk.Label(cage, bd=2, relief='sunken', bg='#000000')
        box.pack(fill='both', expand=True)
        return box

    # ── список референсов ───────────────────────────────────────────────────
    def _add_grade_refs(self):
        paths = filedialog.askopenfilenames(
            title='Add colour references',
            filetypes=[('Images and clips',
                        '*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff '
                        '*.mp4 *.mov *.avi *.mkv *.webm *.gif'),
                       ('All files', '*.*')])
        if not paths:
            return
        added = [q for q in paths if q not in self.grade_refs]
        self.grade_refs.extend(added)
        self._refresh_grade_refs()
        if added:
            self.log('Colour references added (%d).' % len(added))

    def _clear_grade_refs(self):
        if not self.grade_refs:
            return
        n = len(self.grade_refs)
        self.grade_refs = []
        self._refresh_grade_refs()
        self.log('Colour references cleared (%d removed).' % n)

    def _remove_grade_ref(self, idx):
        if 0 <= idx < len(self.grade_refs):
            self.grade_refs.pop(idx)
            self._refresh_grade_refs()

    def _move_grade_ref(self, idx, delta):
        """Порядок значим только в режиме along - это порядок по таймлайну."""
        j = idx + delta
        if 0 <= idx < len(self.grade_refs) and 0 <= j < len(self.grade_refs):
            r = self.grade_refs
            r[idx], r[j] = r[j], r[idx]
            self._refresh_grade_refs()

    def _refresh_grade_refs(self):
        """Перерисовывает ряд миниатюр под текущий список файлов."""
        strip = getattr(self, '_grade_strip', None)
        if strip is None:
            return
        for w in strip.winfo_children():
            w.destroy()
        # Ссылки на PhotoImage надо держать самим: Tk их не удерживает, и
        # без этого миниатюры молча превращаются в пустые рамки.
        self._grade_thumb_imgs = []

        n = len(self.grade_refs)
        along = self._grade_mode_key(self.vars['grade_mode'].get()) == 'along'
        if n == 0:
            hint = ('Референсов нет - грейд не применяется. '
                    'Добавьте картинки, видео или GIF.')
        elif along:
            hint = ('%d шт. Порядок слева направо - это порядок по таймлайну; '
                    'между соседями палитра переходит плавно.' % n)
        else:
            hint = ('%d шт. сведены в один общий вид на весь ролик '
                    '(усредняются замеры, не пиксели).' % n)
        self._grade_refs_hint.configure(text=hint)

        for i, path in enumerate(self.grade_refs):
            cell = tk.Frame(strip, bg=C_SILVER)
            cell.pack(side='left', padx=(0, 4), pady=2)
            thumb = tk.Label(cell, bd=2, relief='sunken', bg='#000000')
            thumb.pack()
            img = self._grade_thumbnail(path, 72, 40)
            if img is not None:
                thumb.configure(image=img)
                self._grade_thumb_imgs.append(img)
            else:
                thumb.configure(text='?', fg=C_WHITE, width=9, height=2)
            Tooltip(thumb, path)

            row = tk.Frame(cell, bg=C_SILVER)
            row.pack(fill='x')
            tk.Label(row, text=(str(i + 1) if along else '-'), bg=C_SILVER,
                     fg=C_TEXT, font=('MS Sans Serif', 8)).pack(side='left')
            ttk.Button(row, text='x', width=2, style='W95Thin.TButton',
                       command=lambda k=i: self._remove_grade_ref(k)).pack(side='right')
            if along and n > 1:
                ttk.Button(row, text='>', width=2, style='W95Thin.TButton',
                           command=lambda k=i: self._move_grade_ref(k, 1)
                           ).pack(side='right')
                ttk.Button(row, text='<', width=2, style='W95Thin.TButton',
                           command=lambda k=i: self._move_grade_ref(k, -1)
                           ).pack(side='right')
        self._schedule_grade_preview()

    def _grade_thumbnail(self, path, w, h):
        rgb = self._grade_read_rgb(path)
        if rgb is None:
            return None
        try:
            return ImageTk.PhotoImage(
                Image.fromarray(rgb).resize((w, h), Image.LANCZOS))
        except Exception:
            return None

    @classmethod
    def _grade_read_rgb(cls, path):
        """Один кадр RGB из файла любого поддерживаемого типа."""
        if not path or not os.path.isfile(path):
            return None
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in cls._GRADE_CLIP_EXTS:
                from vpc.effects.clip_reader import ClipReader
                rd = ClipReader(path, max_w=512)
                if not rd.ok:
                    return None
                try:
                    # Треть длины, а не начало: первые кадры часто чёрные.
                    fr = rd.frame_at(rd.duration / 3.0)
                finally:
                    rd.release()
                return None if fr is None else np.ascontiguousarray(fr[:, :, :3])
            with Image.open(path) as im:
                return np.array(im.convert('RGB'))
        except Exception:
            return None

    # ── превью «до / после» ─────────────────────────────────────────────────
    def _schedule_grade_preview(self, *_a):
        """Откладывает пересчёт: перетаскивание ползунка шлёт десятки событий."""
        job = getattr(self, '_grade_preview_job', None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._grade_preview_job = self.after(200, self._refresh_grade_preview)

    def _refresh_grade_preview(self):
        """Рисует пару «до / после» на первом исходном видео.

        Всё под try/except: панель предпросмотра не имеет права ронять GUI
        из-за битого файла, а пожаловаться на него - дело рендера.
        """
        self._grade_preview_job = None
        box_o = getattr(self, '_grade_thumb_orig', None)
        box_m = getattr(self, '_grade_thumb_out', None)
        if box_o is None or box_m is None:
            return
        src = self._grade_read_rgb(self.video_paths[0]) if self.video_paths else None
        if src is None:
            for b in (box_o, box_m):
                b.configure(image='', text='no source', fg=C_WHITE,
                            font=('MS Sans Serif', 8))
            self._grade_preview_imgs = []
            return

        small = cv2.resize(src, (148, 84), interpolation=cv2.INTER_AREA)
        out = small
        try:
            from vpc.render.grade import ColorMatch, load_reference_looks
            mode = self._grade_mode_key(self.vars['grade_mode'].get())
            looks = load_reference_looks(self.grade_refs) if mode != 'off' else []
            if looks:
                amt = lambda k: float(self.vars[k].get()) / 100.0
                cm = ColorMatch(mode, looks, amt('grade_palette'),
                                amt('grade_tone'), amt('grade_light'))
                # Середина таймлайна: в режиме along показывает характерное
                # состояние очереди, а не её край.
                out = cm.apply(small, small, 'preview', 0.5)
        except Exception:
            out = small
        try:
            from vpc.render.emission import Emission
            if self.vars['emit_mode'].get() != 'off':
                out = Emission(
                    float(self.vars['emit_black'].get()) / 255.0,
                    float(self.vars['emit_gamma'].get()),
                    float(self.vars['emit_gain'].get()) / 100.0).apply(out)
        except Exception:
            pass

        imgs = []
        for box, arr in ((box_o, small), (box_m, out)):
            try:
                ph = ImageTk.PhotoImage(Image.fromarray(arr))
                box.configure(image=ph, text='')
                imgs.append(ph)
            except Exception:
                pass
        self._grade_preview_imgs = imgs
