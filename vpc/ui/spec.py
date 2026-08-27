"""Строки панели как данные.

Каждый класс - одна строка на экране. Про tk не знает ничего, рисует их
vpc/ui/builder.py.

`key` - имя переменной в self.vars, `tip` - двуязычная подсказка от bi().
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional, Sequence


@dataclass
class Section:
    """жирная подпись с линией под ней"""
    title: str


@dataclass
class Note:
    """пояснение мелким серым"""
    text: str


@dataclass
class Spacer:
    height: int = 6


@dataclass
class Slider:
    key: str
    label: str
    lo: float
    hi: float
    tip: str = ''


@dataclass
class Combo:
    key: str
    label: str
    values: Sequence[str]
    tip: str = ''


@dataclass
class Check:
    key: str
    label: str
    tip: str = ''


@dataclass
class Entry:
    key: str
    label: str
    tip: str = ''
    width: int = 10


@dataclass
class Button:
    label: str
    command: Callable
    tip: str = ''
    width: int = 12


@dataclass
class Row:
    """несколько элементов в одну строку"""
    items: List[Any] = field(default_factory=list)


@dataclass
class Custom:
    """builder(parent) рисует сам; для того, что не ложится в обычные строки"""
    builder: Callable
    tag: str = ''


@dataclass
class Group:
    """вложенные строки, видимые пока visible_when() истинно

    `watch` - имена переменных, при записи в которые видимость пересчитывается.
    """
    rows: List[Any] = field(default_factory=list)
    visible_when: Optional[Callable] = None
    watch: Sequence[str] = ()
    indent: bool = False
