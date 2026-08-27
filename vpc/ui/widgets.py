"""Примитивы, из которых собираются панели: строка с подсказкой, слайдер,
выпадающий список, заголовок раздела, показ и скрытие зависимых контролов."""

from __future__ import annotations

import tkinter as tk

from tkinter import ttk

from .theme import C_BLACK, C_DARK_GRAY, C_SILVER, C_TEXT, C_TITLE_BAR, C_WHITE
from .tooltip import Tooltip


class WidgetPrimitivesMixin:
    """Общие строительные блоки панелей."""

    @staticmethod
    def _parent_bg(parent):
        """Возвращает цвет фона родителя, чтобы дочерние строки сливались с ним бесшовно.

        Блоки эффектов живут внутри белых тел аккордеона, а панели
        логики нарезки / экспорта - серебристые. Жёстко прописанный
        bg=C_SILVER внутри хелперов давал видимые серебристые полосы на
        белом фоне - симптом "сломанного UI". Чтение цвета у родителя
        делает каждый хелпер самоадаптирующимся.
        """
        try:
            return parent.cget('bg') or C_SILVER
        except tk.TclError:
            return C_SILVER

    def _bind_scale_click_jump(self, scale: ttk.Scale):
        """Делает так, чтобы ttk.Scale прыгал в точку клика И при этом продолжало работать перетаскивание.

        Поведение ttk.Scale по умолчанию в теме `clam` при клике по желобу -
        это page-step (значение скачет к тому краю, что ближе к клику),
        что неюзабельно для непрерывных слайдеров. Возврат 'break' из
        обработчика нажатия останавливал page-step, но заодно блокировал
        привязку класса, которая обычно запускает перетаскивание - так
        что drag тоже переставал работать.

        Решение - обрабатывать И press, И B1-Motion самостоятельно. Нажатие
        задаёт значение; последующее движение с зажатой B1 продолжает его
        менять. Оба обработчика возвращают 'break', чтобы привязка
        page-step класса никогда не срабатывала. Клики по ползунку слайдера
        по-прежнему отображаются в его центр (визуально ничего не меняя),
        а дальше drag естественным образом продолжает оттуда.
        """
        def _value_from_x(x: int):
            try:
                lo = float(scale.cget('from'))
                hi = float(scale.cget('to'))
            except tk.TclError:
                return None
            w = scale.winfo_width() or 1
            # Учитываем половину ширины ползунка с каждой стороны, чтобы
            # клики по видимым краям чисто отображались в lo/hi.
            margin = 6
            xc = max(margin, min(w - margin, x))
            frac = (xc - margin) / max(1, w - 2 * margin)
            return lo + frac * (hi - lo)

        def _set(ev):
            v = _value_from_x(ev.x)
            if v is not None:
                scale.set(v)
            return 'break'
        scale.bind('<Button-1>', _set)
        scale.bind('<B1-Motion>', _set)

    def _row_with_help(self, parent, text, tooltip='', mono=False):
        """Метка + маленький значок справки [?] справа; оба несут тултип."""
        bg = self._parent_bg(parent)
        row = tk.Frame(parent, bg=bg)
        row.pack(fill='x', padx=(8, 8), pady=(2, 0))
        f = ('Courier New', 9, 'bold') if mono else ('MS Sans Serif', 9)
        lbl = tk.Label(row, text=text, bg=bg, fg=C_TEXT, font=f, anchor='w')
        lbl.pack(side='left')
        if tooltip:
            help_lbl = tk.Label(row, text='[?]', bg=bg, fg='#3060A0',
                                cursor='question_arrow',
                                font=('MS Sans Serif', 8, 'bold'))
            help_lbl.pack(side='left', padx=(4, 0))
            Tooltip(lbl, tooltip); Tooltip(help_lbl, tooltip)
        return row

    def _row_with_help_popup(self, parent, text, short_tip, full_text, mono=False):
        """Как _row_with_help, но значок [?] открывает модальное окно с
        полным текстом вместо одной лишь всплывающей подсказки.

        Используется для полей, чьё объяснение слишком длинное для
        всплывающей подсказки без переполнения экрана (Codec - типичный
        случай - двуязычное EN/RU описание с оговорками про аппаратные
        кодировщики). Наведение по-прежнему показывает короткую однострочную
        сводку, чтобы у пользователя была подсказка без клика.
        """
        bg = self._parent_bg(parent)
        row = tk.Frame(parent, bg=bg)
        row.pack(fill='x', padx=(8, 8), pady=(2, 0))
        f = ('Courier New', 9, 'bold') if mono else ('MS Sans Serif', 9)
        lbl = tk.Label(row, text=text, bg=bg, fg=C_TEXT, font=f, anchor='w')
        lbl.pack(side='left')
        # Отдельный курсор + подкрашенный фон, чтобы значок заметно отличался
        # от обычного [?] с тултипом - сигнализирует "кликни для подробностей".
        help_lbl = tk.Label(row, text='[ ? ]', bg='#E8E8FF', fg='#1A1A80',
                            cursor='hand2', bd=1, relief='raised',
                            font=('MS Sans Serif', 8, 'bold'),
                            padx=2)
        help_lbl.pack(side='left', padx=(6, 0))
        if short_tip:
            Tooltip(lbl, short_tip); Tooltip(help_lbl, short_tip + '\n(click for full info)')
        help_lbl.bind('<Button-1>',
                      lambda _e: self._open_help_popup(text, full_text))
        return row

    def _open_help_popup(self, title, body):
        """Псевдо-модальное окно с прокручиваемым телом. Использует Toplevel +
        transient + grab, чтобы оно плавало над главным окном без настоящей
        ОС-модальности (grab_set у Tk достаточно для окна справки).

        Размер ~600x460 с вертикальной прокруткой - помещается на любом
        экране от 800x600 и избегает проблемы переполнения экрана, которая
        была у длинных всплывающих подсказок, которые это окно заменяет.
        """
        win = tk.Toplevel(self)
        win.title(f'Help - {title}')
        win.configure(bg=C_SILVER)
        win.transient(self)
        win.geometry('600x460')
        win.resizable(True, True)
        # Заголовок (в стиле Win95, соответствует остальному приложению).
        tb = tk.Frame(win, bg=C_TITLE_BAR, height=24)
        tb.pack(fill='x')
        tk.Label(tb, text=title, fg=C_WHITE, bg=C_TITLE_BAR,
                 font=('MS Sans Serif', 10, 'bold')).pack(side='left',
                                                           padx=6, pady=2)
        # Тело: Text + Scrollbar (Text, а не Label, чтобы пользователь мог
        # выделять / копировать фрагменты вроде названий кодеков).
        body_frame = tk.Frame(win, bg=C_SILVER)
        body_frame.pack(fill='both', expand=True, padx=8, pady=(8, 0))
        sb = ttk.Scrollbar(body_frame, orient='vertical')
        sb.pack(side='right', fill='y')
        txt = tk.Text(body_frame, wrap='word',
                      font=('MS Sans Serif', 10),
                      bg=C_WHITE, fg=C_BLACK, bd=2, relief='sunken',
                      yscrollcommand=sb.set)
        txt.pack(side='left', fill='both', expand=True)
        sb.configure(command=txt.yview)
        txt.insert('1.0', body)
        txt.configure(state='disabled')
        # Кнопка Close + привязка Esc для выхода с клавиатуры.
        bottom = tk.Frame(win, bg=C_SILVER)
        bottom.pack(fill='x', padx=8, pady=8)
        ttk.Button(bottom, text='Close', style='W95.TButton',
                   width=10, command=win.destroy).pack(side='right')
        win.bind('<Escape>', lambda _e: win.destroy())
        # Центрируем поверх родительского окна.
        win.update_idletasks()
        try:
            px = self.winfo_rootx() + (self.winfo_width() - win.winfo_width()) // 2
            py = self.winfo_rooty() + (self.winfo_height() - win.winfo_height()) // 2
            win.geometry(f'+{max(0, px)}+{max(0, py)}')
        except tk.TclError:
            pass
        win.grab_set()
        win.focus_set()
        return win

    def _slider(self, parent, name, lo, hi, indent=False):
        """Отдельный слайдер с заголовком, показывающим текущее числовое значение."""
        pad = 20 if indent else 8
        bg = self._parent_bg(parent)
        f = tk.Frame(parent, bg=bg)
        f.pack(fill='x', padx=(pad, 8), pady=(0, 2))
        if name in self._display_vars:
            tk.Label(f, textvariable=self._display_vars[name],
                     bg=bg, fg=C_TEXT,
                     font=('MS Sans Serif', 9, 'bold'),
                     width=7, anchor='e').pack(side='right')
        sc = ttk.Scale(f, from_=lo, to=hi, variable=self.vars[name],
                       orient=tk.HORIZONTAL, style='W95.Horizontal.TScale')
        sc.pack(fill='x', side='right', expand=True)
        self._bind_scale_click_jump(sc)
        return f

    def _combo(self, parent, name, values, indent=False):
        pad = 20 if indent else 8
        bg = self._parent_bg(parent)
        f = tk.Frame(parent, bg=bg)
        f.pack(fill='x', padx=(pad, 8), pady=(0, 2))
        cb = ttk.Combobox(f, values=values, textvariable=self.vars[name],
                          style='W95.TCombobox', width=14)
        cb.pack(side='left')
        # Отслеживаем по ключу cfg + запоминаем полный список вариантов,
        # чтобы такие режимы, как hide-color-fx, могли временно ограничить
        # опции и потом восстановить их.
        cb._sb_full_values = list(values)
        if not hasattr(self, '_combos'):
            self._combos = {}
        self._combos[name] = cb
        return f

    # ─── хелперы условного включения / repack с сохранением позиции ───
    # Двухуровневый UX: HIDE для "вся эта группа элементов неактуальна в
    # текущем режиме" (блок эффекта, когда его enable_key выключен, или
    # любая запись PASSTHROUGH_HIDDEN_KEYS) и DISABLE-серый для "этот
    # элемент управления всё ещё здесь уместен, но родительский флаг
    # зафиксировал его значение" (слайдер chance, пока `always` включён,
    # поле BPM, пока snap-to-beat выключен). Disable каскадируется
    # естественно: предикат вида `lambda: a.get() and b.get()` включён,
    # только когда истинны оба родителя.

    _SKIP_RECOLOR_TEXTS = ('[?]', '[ ? ]')

    def _set_widget_enabled(self, w, enabled: bool):
        """Гасит или возвращает поддерево Tk. Значки справки пропускает.

        Кэш `_sb_enabled` на каждом виджете нужен потому, что применение
        пресета дёргает трейсы всех эффектов разом: без него каждая запись
        обходила бы всё дерево меток и слайдеров.
        """
        prev = getattr(w, '_sb_enabled', None)
        if prev is enabled:
            # Дочерние элементы уже в нужном состоянии тоже: инвариант кэша
            # на всё поддерево означает, что рекурсия не нужна.
            return
        cls = w.winfo_class()
        try:
            if cls in ('TButton', 'TCheckbutton', 'TEntry', 'TCombobox',
                       'TScale', 'TRadiobutton'):
                w.state(['!disabled'] if enabled else ['disabled'])
            elif cls in ('Button', 'Checkbutton', 'Entry', 'Radiobutton',
                         'Scale', 'Spinbox'):
                w.configure(state=('normal' if enabled else 'disabled'))
            elif cls == 'Label':
                if w.cget('text') not in self._SKIP_RECOLOR_TEXTS:
                    w.configure(fg=(C_TEXT if enabled else C_DARK_GRAY))
        except tk.TclError:
            pass
        w._sb_enabled = enabled
        for child in w.winfo_children():
            self._set_widget_enabled(child, enabled)

    def _section_label(self, parent, text):
        """Заголовок раздела: жирная подпись с линией под ней.

        Нужен, чтобы «Edit Vocabulary» и подобные не выглядели как обычная
        строка параметра, у которой почему-то нет контрола.
        """
        bg = self._parent_bg(parent)
        holder = tk.Frame(parent, bg=bg)
        holder.pack(fill='x', padx=6, pady=(8, 2))
        tk.Label(holder, text=text, bg=bg, fg=C_TEXT,
                 font=('MS Sans Serif', 9, 'bold')).pack(anchor='w')
        tk.Frame(holder, bg=C_DARK_GRAY, height=1).pack(fill='x', pady=(1, 0))
        return holder

    def _bind_visible(self, widgets, predicate, watch_vars):
        """Прячет виджеты, когда `predicate()` ложно, и возвращает на место.

        Именно прячет, а не гасит серым: погашенный контрол всё равно занимает
        место и заставляет глазами разбирать, что тут вообще активно. Тот же
        приём уже применён к «always-on intensity» - он появляется только при
        включённой галочке.
        """
        targets = list(widgets)
        parents = {w.master for w in targets}
        for p in parents:
            if not hasattr(p, '_sb_initial_order'):
                self._snapshot_pack_order(p)

        def _apply(*_a):
            show = bool(predicate())
            for w in targets:
                order = getattr(w.master, '_sb_initial_order', [])
                try:
                    mapped = bool(w.winfo_manager())
                except tk.TclError:
                    continue
                if show and not mapped:
                    self._repack_in_order(w, order)
                elif not show and mapped:
                    w.pack_forget()

        for v in watch_vars:
            v.trace_add('write', _apply)
        _apply()

    def _bind_dep(self, widgets, predicate, watch_vars):
        """Привязывает включённое состояние `widgets` к `predicate()`,
        переоцениваемому при каждой записи в любую переменную из
        `watch_vars`. Применяется сразу один раз, чтобы раскладка
        соответствовала текущим значениям переменных.
        """
        targets = list(widgets)
        def _apply(*_a):
            ok = bool(predicate())
            for w in targets:
                self._set_widget_enabled(w, ok)
        for v in watch_vars:
            v.trace_add('write', _apply)
        _apply()

    def _snapshot_pack_order(self, parent):
        """Сохраняет снапшот порядка дочерних элементов родителя И исходные
        параметры pack каждого из них, чтобы `_repack_in_order` мог вернуть
        скрытый дочерний элемент и на исходное место, и с исходной геометрией
        (padx/pady/anchor/side). Без снапшота параметров перепакованные
        слайдеры теряли отступ и прижимались к левому краю.
        """
        children = list(parent.winfo_children())
        parent._sb_initial_order = children
        info = {}
        for ch in children:
            try:
                pi = ch.pack_info()
                for k in ('in', 'before', 'after'):
                    pi.pop(k, None)
                info[ch] = pi
            except tk.TclError:
                pass
        parent._sb_pack_info = info

    def _repack_in_order(self, widget, order, **pack_kw):
        """Перепаковывает `widget` так, чтобы он оказался на исходной позиции
        из `order` (снапшот дочерних элементов родителя, снятый при сборке) И
        с исходными параметрами pack (сохранены в `_sb_pack_info`). Проходит
        по `order` вперёд от слота `widget`, чтобы найти следующего соседа,
        сейчас упакованного, и пакует с `before=` этим соседом. Если дальше
        никого нет, откатывается к обычному pack (в конец). Явный `pack_kw`
        переопределяет снапшот.

        Исправляет баг, при котором виджеты после pack_forget всегда
        оказывались снизу своего родителя (cut-виджеты passthrough, скрытые
        блоки эффектов color-fx).

        Сосед проверяется через winfo_manager, а НЕ winfo_ismapped: последний
        отвечает «нарисован ли на экране» и внутри свёрнутого аккордеона ложен
        сразу для всех детей. Тогда сосед не находился никогда, всё падало в
        конец в порядке срабатывания трейсов, и раскладка свёрнутого блока
        перемешивалась - настройки хромакея уезжали за Edge Softness.
        """
        parent = widget.master
        info_map = getattr(parent, '_sb_pack_info', None)
        opts = dict(info_map[widget]) if info_map and widget in info_map else {}
        opts.update(pack_kw)
        try:
            idx = order.index(widget)
        except ValueError:
            widget.pack(**opts)
            return
        for sibling in order[idx + 1:]:
            try:
                if (sibling.winfo_exists() and sibling.winfo_manager()
                        and sibling.master is parent):
                    widget.pack(before=sibling, **opts)
                    return
            except tk.TclError:
                continue
        widget.pack(**opts)
