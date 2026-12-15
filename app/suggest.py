"""Подсказки прошлых поколений модели.

Если по запрошенной модели ничего не нашлось — предлагаем ту же модель,
но предыдущего поколения: «carbon gen 10» -> «carbon gen 9»,
«elitebook 840 g10» -> «g9», «macbook pro m3» -> «m2»,
«matebook 14 2021» -> «2020», «alienware m16 r2» -> «r1».
"""

import re

_GEN_WORD = re.compile(r"\bgen\s*[- ]?(\d{1,2})\b", re.IGNORECASE)
_G_SHORT = re.compile(r"\bg(\d{1,2})\b", re.IGNORECASE)
_YEAR = re.compile(r"\b(20\d{2})\b")
_MCHIP = re.compile(r"\bm([1-4])\b", re.IGNORECASE)
_ALIEN_R = re.compile(r"\br(\d{1,2})\b", re.IGNORECASE)


def alternatives(model: str, limit: int = 3) -> list[str]:
    """Прошлые поколения той же модели (до limit вариантов)."""
    model = (model or "").strip()
    if not model:
        return []

    def decrement(rx, current: int) -> list[str]:
        out = []
        for step in range(1, limit + 1):
            prev = current - step
            if prev <= 0:
                break

            def repl(mm):
                g0, num = mm.group(0), mm.group(1)
                i = g0.lower().rfind(num)
                return g0[:i] + str(prev) + g0[i + len(num):]

            out.append(rx.sub(repl, model))
        return out

    m = _GEN_WORD.search(model)
    if m:
        return decrement(
            _GEN_WORD, int(m.group(1)))
    m = _G_SHORT.search(model)
    if m:
        return decrement(_G_SHORT, int(m.group(1)))
    m = _MCHIP.search(model)
    if m:
        return decrement(_MCHIP, int(m.group(1)))
    m = _YEAR.search(model)
    if m:
        year = int(m.group(1))
        return [ _YEAR.sub(str(year - step), model)
                 for step in range(1, limit + 1) ]
    m = _ALIEN_R.search(model)
    if m:
        return decrement(_ALIEN_R, int(m.group(1)))
    return []
