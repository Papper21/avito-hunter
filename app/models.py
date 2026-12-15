"""Модели данных."""

import re
from dataclasses import dataclass, field
from typing import Optional

# слова-«вода» в начале заголовков объявлений: «Ноутбук Lenovo...», «Игровой ноутбук ASUS...»
_TITLE_PREFIX_RE = re.compile(
    r"^\s*(?:ноутбук|ноутбуки|ноут|игровой|игровая|игровое|игровые)\b[\s:;,.\-–—]*",
    re.IGNORECASE,
)


def clean_display_title(title: str) -> str:
    """Убрать в начале заголовка лишние слова вроде «ноутбук» и «игровой».

    Если после очистки ничего не остаётся — вернуть исходный заголовок.
    """
    if not title:
        return title
    t = title.strip()
    changed = True
    while changed:
        changed = False
        m = _TITLE_PREFIX_RE.match(t)
        if m and m.end() > 0 and t[m.end():].strip():
            t = t[m.end():].strip()
            changed = True
    if t == title.strip():
        return title
    return t[0].upper() + t[1:] if t else title


@dataclass
class Listing:
    """Объявление о продаже ноутбука."""

    id: int
    title: str
    url: str
    price: int                       # текущая цена, руб.
    old_price: Optional[int]         # старая цена (до скидки)
    discount_percent: Optional[int]  # скидка, %
    description: str                 # текст описания (фрагмент из поиска)
    images: list                     # список URL фото
    location: str                    # город
    address: str                     # адрес/метро
    date_text: str                   # "3 дня назад"
    seller_name: str
    seller_rating: Optional[float]
    seller_reviews: Optional[int]
    is_company: bool                 # компания / частное лицо

    # вычисляемые поля (заполняются анализатором)
    specs: dict = field(default_factory=dict)   # диагональ, RAM, CPU, SSD...
    model_key: str = ""                         # нормализованная модель для сравнения
    model_name: str = ""                        # красивое имя модели для таблицы
    group_count: int = 0                        # сколько объявлений той же модели
    market_price: Optional[int] = None          # рыночная (медианная) цена модели
    deviation: float = 0.0                      # % выгоды: >0 — дешевле рынка

    def benefit_text(self) -> str:
        """Текст выгоды для отображения."""
        if self.market_price is None:
            return "—"
        return f"{self.deviation:+.0f}%"

    def specs_text(self) -> str:
        """Одной строкой: диагональ / RAM / CPU / SSD."""
        s = self.specs
        parts = []
        if s.get("diagonal"):
            parts.append(f"экран {s['diagonal']}\"")
        if s.get("ram"):
            parts.append(f"RAM {s['ram']} ГБ")
        if s.get("storage"):
            parts.append(f"{s['storage']} ГБ")
        if s.get("cpu"):
            parts.append(s["cpu"].strip())
        if s.get("gpu"):
            parts.append(s["gpu"].strip())
        if s.get("year"):
            parts.append(f"{s['year']} г.")
        if s.get("resolution"):
            parts.append(s["resolution"])
        if s.get("matrix"):
            parts.append(f"матрица {s['matrix'].upper()}")
        if s.get("brightness"):
            parts.append(f"{s['brightness']} нит")
        return ", ".join(parts) if parts else "характеристики не распознаны"
