"""Нормализация текста объявлений.

Продавцы маскируют латинские буквы кириллическими двойниками:
«Intеl», «8 GВ», «IРS», «UНD Grарhiсs». Функция smart_latinize заменяет
такие буквы на латинские ТОЛЬКО в смешанных словах (где уже есть латинские
буквы), чтобы не ломать обычные русские слова («память», «экран»).
"""

import re

_HOMOGLYPHS = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O",
    "Р": "P", "С": "C", "Т": "T", "У": "Y", "Х": "X", "І": "I", "Ј": "J",
    "Ѕ": "S",
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o",
    "р": "p", "с": "c", "т": "t", "у": "y", "х": "x", "і": "i", "ј": "j",
    "ѕ": "s", "ԁ": "d", "һ": "h", "ԛ": "q", "ԝ": "w", "ӏ": "l", "ɡ": "g",
})

_LATIN_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁёІіЈјЅѕԁһԛԝӏɡ]+")


def latinize(text: str) -> str:
    """Заменить все кириллические буквы-двойники на латинские."""
    return (text or "").translate(_HOMOGLYPHS)


def smart_latinize(text: str) -> str:
    """Заменить двойники только в смешанных словах (латиница + кириллица)."""
    if not text:
        return text or ""

    def repl(m):
        tok = m.group(0)
        if _LATIN_RE.search(tok):
            return tok.translate(_HOMOGLYPHS)
        return tok

    return _WORD_RE.sub(repl, text)
