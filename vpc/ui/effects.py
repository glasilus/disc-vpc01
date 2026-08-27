"""Вкладка EFFECTS: аккордеон групп, поиск, навигация, блоки эффектов и CUT LOGIC."""

from __future__ import annotations

import tkinter as tk

from tkinter import ttk

from ..registry import (EFFECTS, GROUP_ORDER, GROUP_DISPLAY_NAMES,
                        ACCORDION_HIDDEN_GROUPS)
from .theme import C_SILVER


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

class EffectsAccordionMixin:
    # ─── effects accordion (registry-driven) ───
    def _build_effects_accordion(self, parent):
        for w in parent.winfo_children():
            w.destroy()
        outer = tk.Frame(parent, bg=C_SILVER)
        outer.pack(fill='both', expand=True)

        # Реестры, которые читает навигационный контракт. Инициализируются до
        # построения любой группы/блока (в них пишут и _acc_group, и
        # _build_effect_block).
        self._acc_groups: dict = {}
        self._effect_block_group: dict = {}
        self._fx_filter_group_snapshot = None
        # Желаемая видимость блока по фильтру, отслеживается отдельно от
        # winfo_ismapped (который тоже возвращает False, если просто свёрнута
        # группа - это разные вещи). Блоки стартуют упакованными → True.
        self._block_visible: dict = {}
        self._combos: dict = {}
        self._build_search_index()

        # Верхняя панель навигации (поиск / фильтры / переход по группам).
        # Заменяет старый тулбар с одним чекбоксом; переключатель
        # Hide color-altering теперь живёт внутри неё.
        self._build_effects_navbar(outer)

        canvas = tk.Canvas(outer, bg=C_SILVER, highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient='vertical', command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        cf = tk.Frame(canvas, bg=C_SILVER)
        cf_window = canvas.create_window((0, 0), window=cf, anchor='nw')

        # Пересчитывает scrollregion И подтягивает текущий просмотр в его
        # границы. Дебаунсится через один слот after_idle, чтобы несколько
        # событий <Configure> (cf + canvas + переключение аккордеона могут
        # сработать в один тик) схлопывались в одно обновление - иначе было
        # заметное "задвоение" / мерцание бегунка скроллбара при каждом
        # раскрытии группы.
        _scroll_state = {'pending': False, 'last_w': -1}

        def _do_refresh():
            _scroll_state['pending'] = False
            bbox = canvas.bbox('all')
            if bbox is None:
                return
            x1, y1, x2, y2 = bbox
            canvas.configure(scrollregion=(x1, y1, x2, y2))
            top, _bot = canvas.yview()
            content_h = max(1, y2 - y1)
            canvas_h = canvas.winfo_height() or 1
            max_top = max(0.0, 1.0 - canvas_h / content_h)
            if top > max_top:
                canvas.yview_moveto(max_top)
            elif top < 0:
                canvas.yview_moveto(0.0)

        def _refresh_scrollregion(_evt=None):
            if _scroll_state['pending']:
                return
            _scroll_state['pending'] = True
            self.after_idle(_do_refresh)

        cf.bind('<Configure>', _refresh_scrollregion)

        def _on_canvas_configure(e):
            # Растягиваем внутренний фрейм заново только если ширина
            # реально изменилась - itemconfig с той же шириной всё равно
            # порождает каскад <Configure>, который питал обновление
            # и вызывал мерцание.
            if e.width != _scroll_state['last_w']:
                _scroll_state['last_w'] = e.width
                canvas.itemconfig(cf_window, width=e.width)
            _refresh_scrollregion()
        canvas.bind('<Configure>', _on_canvas_configure)
        self._effects_refresh_scroll = _refresh_scrollregion

        # Прокрутка колесом мыши только когда курсор над этим канвасом.
        # bind_all - единственный надёжный способ поймать события колеса,
        # которые иначе поглотили бы дочерние виджеты; паруем с Enter/Leave,
        # чтобы глобальный обработчик висел только пока курсор здесь.
        def _wheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)), 'units')
        canvas.bind('<Enter>', lambda e: canvas.bind_all('<MouseWheel>', _wheel))
        canvas.bind('<Leave>', lambda e: canvas.unbind_all('<MouseWheel>'))

        # Ссылки на канвас, которые использует контракт навигации для scroll_to_group.
        self._effects_canvas = canvas
        self._effects_cf = cf

        # Учёт фреймов каждого блока эффекта, чтобы переключатель color-fx hide мог
        # делать pack_forget / pack заново без пересборки всего дерева.
        self._effect_block_frames: dict = {}

        # Группа CUT LOGIC - вручную заданные поля (это не эффекты, а настройки cfg)
        body = self._acc_group(cf, 'CUT LOGIC', open=True)
        self._build_cut_logic(body)

        # FX REGION - не группа эффектов, а рамка, ограничивающая ГДЕ они видны.
        # Свёрнута по умолчанию: пользуются ей редко, а место вверху списка
        # эффектов дорогое.
        body = self._acc_group(cf, 'FX REGION', open=False,
                               bg_color='#7A2020', fg_color='#FFFFFF')
        self._build_fx_region(body)

        # Сгенерированные группы эффектов
        by_group = {}
        for spec in EFFECTS:
            by_group.setdefault(spec.group, []).append(spec)
        for group_name in GROUP_ORDER:
            if group_name in ACCORDION_HIDDEN_GROUPS:
                continue
            specs = by_group.get(group_name)
            if not specs:
                continue
            opened = group_name in ('CORE FX', 'PAINT')
            title = GROUP_DISPLAY_NAMES.get(group_name, group_name)
            if group_name == 'PAINT':
                body = self._acc_group(cf, title, open=opened, bg_color='#008080', fg_color='#FFFFFF')
            else:
                body = self._acc_group(cf, title, open=opened)
            for s in specs:
                blk = self._build_effect_block(body, s)
                self._effect_block_frames[s.enable_key] = blk
                self._effect_block_group[s.enable_key] = title
            if group_name == 'OVERLAYS':
                self._build_overlay_dir_picker(body)
            # Снимок порядка детей + опций pack, чтобы восстановление
            # passthrough/color-fx возвращало скрытые блоки на их исходные
            # места (и геометрию), а не сваливало их в конец.
            self._snapshot_pack_order(body)

        # Применяем текущее состояние hide-color-fx к только что собранным блокам.
        if self.var_hide_color_fx.get():
            self._apply_hide_color_fx(active=True, take_snapshot=False)
        # То же для passthrough - если чекбокс уже был включён (например,
        # загружен из сохранённого пресета), убеждаемся, что блоки
        # вставляющих кадры эффектов скрыты сразу после сборки.
        if self.vars.get('passthrough_mode') and self.vars['passthrough_mode'].get():
            self._apply_passthrough_hide(active=True, take_snapshot=False)

        # Устанавливаем видимость через единый источник истины, чтобы
        # активный поиск / фильтр "только активные" отражались при пересборке.
        self._recompute_block_visibility()

    # ─── переключатель скрытия color-fx ───
    def _on_toggle_passthrough(self):
        """Обработчик чекбокса - скрывает/восстанавливает блоки вставляющих кадры эффектов."""
        active = bool(self.vars['passthrough_mode'].get())
        self._apply_passthrough_hide(active=active, take_snapshot=True)

    def _apply_passthrough_hide(self, *, active: bool, take_snapshot: bool):
        """Скрывает и принудительно выключает вставляющие кадры эффекты при включённом passthrough.

        Повторяет `_apply_hide_color_fx`: снимок прежних состояний при
        включении, восстановление при выключении. Снимок хранится в
        `_passthrough_snapshot`, чтобы при выключении галочки пользователь
        получал обратно свой исходный набор эффектов, а не "всё выключено".
        """
        if active:
            if take_snapshot:
                snap = {}
                # Некоторые ключи (например fx_flash) состоят и в PASSTHROUGH_HIDDEN_KEYS,
                # и в COLOR_EFFECT_KEYS. Если hide-color-fx сейчас включён,
                # живая переменная равна False (принудительно выключена этим режимом) - но
                # ИСТИННЫЙ выбор пользователя хранится в `_color_fx_snapshot`.
                # Снимок нужно брать оттуда, иначе восстановление позже
                # запишет устаревший False обратно в пресет пользователя.
                color_snap = self._color_fx_snapshot or {}
                for key in PASSTHROUGH_HIDDEN_KEYS:
                    if key in self.vars:
                        if key in color_snap:
                            snap[key] = bool(color_snap[key])
                        else:
                            try:
                                snap[key] = bool(self.vars[key].get())
                            except Exception:
                                snap[key] = False
                self._passthrough_snapshot = snap
            # Принудительно выключаем ключи; видимость блоков следует через
            # _recompute_block_visibility (единый источник истины).
            for key in PASSTHROUGH_HIDDEN_KEYS:
                if key in self.vars:
                    try:
                        self.vars[key].set(False)
                    except Exception:
                        pass
            # Виджеты Cut Logic, не имеющие смысла в passthrough.
            for w in getattr(self, '_passthrough_cut_widgets', []):
                if w.winfo_ismapped():
                    w.pack_forget()
            # Отключаем выбор аудиофайла - passthrough использует
            # собственную звуковую дорожку исходного видео. Пользователь
            # всё ещё видит прежний выбор (подпись сохраняет состояние),
            # просто не может его изменить.
            btn = getattr(self, '_audio_btn', None)
            if btn is not None:
                btn.state(['disabled'])
        else:
            snap = self._passthrough_snapshot or {}
            color_active = self.var_hide_color_fx.get()
            for key in PASSTHROUGH_HIDDEN_KEYS:
                if key in self.vars and key in snap:
                    if color_active and key in COLOR_EFFECT_KEYS:
                        # для этого ключа hide-color-fx всё ещё действует - если
                        # записать `snap[key]=True` в живую переменную, color-fx
                        # при следующей синхронизации принудительно вернёт её в
                        # False, и выбор пользователя незаметно потеряется при
                        # последующем выключении hide-color-fx. Вместо этого
                        # пишем в снимок color-fx, чтобы значение дожило
                        # до выхода из этого режима.
                        self._color_fx_snapshot[key] = snap[key]
                    else:
                        try:
                            self.vars[key].set(snap[key])
                        except Exception:
                            pass
            # на исходные места: обычный pack добавляет в конец
            for w in getattr(self, '_passthrough_cut_widgets', []):
                if not w.winfo_ismapped():
                    order = getattr(w.master, '_sb_initial_order', None)
                    if order is not None:
                        self._repack_in_order(w, order, fill='x')
                    else:
                        w.pack(fill='x')
            # Снова включаем выбор аудио.
            btn = getattr(self, '_audio_btn', None)
            if btn is not None:
                btn.state(['!disabled'])
            self._passthrough_snapshot = {}

        self._recompute_block_visibility()

    def _on_toggle_hide_color_fx(self):
        """Обработчик чекбокса. Снимает состояния + применяет, либо восстанавливает."""
        active = self.var_hide_color_fx.get()
        self._apply_hide_color_fx(active=active, take_snapshot=True)

    def _apply_hide_color_fx(self, *, active: bool, take_snapshot: bool):
        """Скрывает+выключает все меняющие цвет эффекты, либо восстанавливает их.

        Владеет только *семантикой*: снимок/восстановление состояния
        включённости и silence_mode, принудительное выключение цветовых
        ключей. Видимость блоков делегирована `_recompute_block_visibility`,
        единому источнику истины - этот метод больше сам ничего не
        packs/unpacks.
        """
        if active:
            if take_snapshot:
                snap = {}
                for key in COLOR_EFFECT_KEYS:
                    if key in self.vars:
                        try:
                            snap[key] = bool(self.vars[key].get())
                        except Exception:
                            snap[key] = False
                snap['__silence_mode__'] = self.var_silence_mode.get()
                if 'fx_ascii_color_mode' in self.vars:
                    snap['__ascii_color_mode__'] = \
                        self.vars['fx_ascii_color_mode'].get()
                self._color_fx_snapshot = snap

            # Выключаем (видимость следует через _recompute_block_visibility).
            for key in COLOR_EFFECT_KEYS:
                if key in self.vars:
                    try:
                        self.vars[key].set(False)
                    except Exception:
                        pass
            # Принудительно выключаем silence_mode 'dim' (остальные режимы сохраняются)
            if self.var_silence_mode.get() == 'dim':
                self.var_silence_mode.set('none')
            self._sync_silence_radio_visibility()
            # Режимы ASCII 'fixed'/'inverted' перекрашивают вывод, поэтому
            # блокируем выпадающий список на 'original', пока включён color-fx hide.
            self._lock_ascii_color_mode(True)
        else:
            # Восстанавливаем
            snap = self._color_fx_snapshot or {}
            for key in COLOR_EFFECT_KEYS:
                if key in self.vars and key in snap:
                    try:
                        self.vars[key].set(snap[key])
                    except Exception:
                        pass
            prev_silence = snap.get('__silence_mode__')
            if prev_silence:
                self.var_silence_mode.set(prev_silence)
            # Разблокируем выпадающий список ASCII-цвета и восстанавливаем выбор пользователя.
            self._lock_ascii_color_mode(False)
            prev_ascii = snap.get('__ascii_color_mode__')
            if prev_ascii and 'fx_ascii_color_mode' in self.vars:
                self.vars['fx_ascii_color_mode'].set(prev_ascii)
            self._color_fx_snapshot = {}
            self._sync_silence_radio_visibility()

        self._recompute_block_visibility()

    def _lock_ascii_color_mode(self, locked: bool):
        """Ограничивает выпадающий список ASCII цвет-режима до 'original'
        (locked) или восстанавливает полный список. 'fixed' и 'inverted'
        перекрашивают кадр, поэтому они недоступны, пока включён
        Hide color-altering. Чистая UI-блокировка - при locked принудительно
        ставит 'original'; предыдущее значение снимается/восстанавливается
        вызывающим кодом.
        """
        combo = getattr(self, '_combos', {}).get('fx_ascii_color_mode')
        if combo is None:
            return
        try:
            if locked:
                if self.vars['fx_ascii_color_mode'].get() != 'original':
                    self.vars['fx_ascii_color_mode'].set('original')
                combo.configure(values=['original'])
            else:
                combo.configure(values=getattr(
                    combo, '_sb_full_values', ['fixed', 'original', 'inverted']))
        except tk.TclError:
            pass
