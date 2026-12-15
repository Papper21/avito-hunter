"""База годов выпуска ноутбуков и определение года объявления.

Три источника (по приоритету):
1. База соответствий «модель -> год выпуска» (ThinkPad T480 -> 2018 и т.п.).
2. Явное упоминание года в заголовке/описании («MacBook Air 2020»).
3. Оценка по поколению процессора (i5-8250U -> 2017, Ryzen 5 4500U -> 2020).
"""

import re

from .textnorm import smart_latinize

# ---------------------------------------------------------------- правила
# (регулярка по нижнему регистру заголовка/модели, год)
# Порядок важен: более специфичные правила идут раньше общих.

MODEL_RULES: list[tuple[re.Pattern, int]] = [
    (re.compile(p), y) for p, y in [
        # --- Lenovo ThinkPad ---
        (r"carbon\s*gen\s*6\b", 2018),
        (r"carbon\s*gen\s*7\b", 2019),
        (r"carbon\s*gen\s*8\b", 2020),
        (r"carbon\s*gen\s*9\b", 2021),
        (r"carbon\s*gen\s*(?:10)\b", 2022),
        (r"carbon\s*gen\s*(?:11)\b", 2023),
        (r"carbon\s*gen\s*(?:12)\b", 2024),
        (r"carbon\s*gen\s*(?:13)\b", 2025),
        (r"carbon\s*gen\s*(?:14)\b", 2026),
        (r"carbon\s*gen\s*5\b", 2017),
        (r"carbon\s*gen\s*4\b", 2016),
        (r"carbon\s*gen\s*3\b", 2015),
        (r"carbon\s*gen\s*2\b", 2014),
        (r"carbon\s*gen\s*1\b", 2012),
        (r"x1\s*yoga.*?\bgen\s*1\b", 2016),
        (r"x1\s*yoga.*?\bgen\s*2\b", 2017),
        (r"x1\s*yoga.*?\bgen\s*3\b", 2018),
        (r"x1\s*yoga.*?\bgen\s*4\b", 2019),
        (r"x1\s*yoga.*?\bgen\s*5\b", 2020),
        (r"x1\s*yoga.*?\bgen\s*6\b", 2021),
        (r"x1\s*yoga.*?\bgen\s*7\b", 2022),
        (r"x1\s*yoga.*?\bgen\s*8\b", 2023),
        (r"\bt480s?\b", 2018),
        (r"\bt490s?\b", 2019),
        (r"\bt495s?\b", 2019),
        (r"\bt470s?\b", 2017),
        (r"\bt460s?\b", 2016),
        (r"\bt450s?\b", 2015),
        (r"\bt440s?\b", 2013),
        (r"\bt570\b", 2017),
        (r"\bt590\b", 2019),
        (r"\bt14s?\b.*?\bgen\s*1\b", 2020),
        (r"\bt14s?\b.*?\bgen\s*2\b", 2021),
        (r"\bt14s?\b.*?\bgen\s*3\b", 2022),
        (r"\bt14s?\b.*?\bgen\s*4\b", 2023),
        (r"\bt14s?\b.*?\bgen\s*5\b", 2024),
        (r"\bt14s?\b.*?\bgen\s*6\b", 2025),
        (r"\bt16\b.*?\bgen\s*1\b", 2022),
        (r"\bt16\b.*?\bgen\s*2\b", 2023),
        (r"\bt16\b.*?\bgen\s*3\b", 2024),
        (r"\bx13\b.*?\bgen\s*1\b", 2020),
        (r"\bx13\b.*?\bgen\s*2\b", 2021),
        (r"\bx13\b.*?\bgen\s*3\b", 2022),
        (r"\bx13\b.*?\bgen\s*4\b", 2023),
        (r"\bl14\b.*?\bgen\s*1\b", 2020),
        (r"\bl14\b.*?\bgen\s*2\b", 2021),
        (r"\bl14\b.*?\bgen\s*3\b", 2022),
        (r"\bl14\b.*?\bgen\s*4\b", 2023),
        (r"\bl15\b.*?\bgen\s*1\b", 2020),
        (r"\be14\b.*?\bgen\s*1\b", 2020),
        (r"\be14\b.*?\bgen\s*2\b", 2021),
        (r"\be14\b.*?\bgen\s*3\b", 2022),
        (r"\be14\b.*?\bgen\s*4\b", 2023),
        (r"\be15\b.*?\bgen\s*1\b", 2020),
        (r"\be15\b.*?\bgen\s*2\b", 2021),
        (r"\bp14s\b.*?\bgen\s*1\b", 2020),
        (r"\bp14s\b.*?\bgen\s*2\b", 2021),
        (r"\bp14s\b.*?\bgen\s*3\b", 2022),
        (r"\bp14s\b.*?\bgen\s*4\b", 2023),
        (r"\bp15s\b.*?\bgen\s*1\b", 2020),
        (r"\bp15s\b.*?\bgen\s*2\b", 2021),
        (r"\bp16\b.*?\bgen\s*1\b", 2022),
        (r"\bp16\b.*?\bgen\s*2\b", 2023),
        (r"\bp1\b.*?\bgen\s*1\b", 2018),
        (r"\bp1\b.*?\bgen\s*2\b", 2019),
        (r"\bp1\b.*?\bgen\s*3\b", 2020),
        (r"\bp1\b.*?\bgen\s*4\b", 2021),
        (r"\bp1\b.*?\bgen\s*5\b", 2022),
        (r"\bp1\b.*?\bgen\s*6\b", 2023),
        (r"\bp1\b.*?\bgen\s*7\b", 2024),
        (r"\bl480\b", 2018), (r"\bl490\b", 2019),
        (r"\bl380\b", 2018), (r"\bl390\b", 2019),
        (r"\bl540\b", 2013), (r"\bl570\b", 2017),
        (r"\be480\b", 2018), (r"\be490\b", 2019),
        (r"\be580\b", 2018), (r"\be590\b", 2019),
        (r"\bx280\b", 2018), (r"\bx390\b", 2019),
        (r"\bx220\b", 2011), (r"\bx230\b", 2012),
        (r"\bx240\b", 2014), (r"\bx250\b", 2015),
        (r"\bx260\b", 2016), (r"\bx270\b", 2017),
        (r"\bw541\b", 2014), (r"\bw540\b", 2013),
        (r"\bp50\b", 2015), (r"\bp51\b", 2017),
        (r"\bp52\b", 2018), (r"\bp53\b", 2019),
        # --- Lenovo IdeaPad / Legion ---
        (r"\blegion\s*5\s*pro\b", 2021),
        (r"\blegion\s*7\s*pro\b", 2021),
        (r"\blegion\s*5i?\b", 2020),
        (r"\blegion\s*7i?\b", 2020),
        (r"\blegion\s*3\b", 2021),
        (r"\by520\b", 2017), (r"\by530\b", 2018),
        (r"\by540\b", 2019), (r"\by7000\b", 2018),
        (r"\bideapad\s*320\b", 2017), (r"\bideapad\s*330\b", 2018),
        (r"\bideapad\s*520\b", 2017), (r"\bideapad\s*530\b", 2018),
        # --- HP ---
        (r"elitebook.*?\bg1\b", 2013),
        (r"elitebook.*?\bg2\b", 2014),
        (r"elitebook.*?\bg(3|4|5|6|7|8|9|10|11)\b", None),
        (r"probook.*?\bg1\b", 2013),
        (r"probook.*?\bg2\b", 2014),
        # --- Dell Latitude ---
        (r"latitude\s*7490\b", 2018), (r"latitude\s*7480\b", 2017),
        (r"latitude\s*7400\b", 2019), (r"latitude\s*7410\b", 2020),
        (r"latitude\s*7420\b", 2021), (r"latitude\s*7430\b", 2022),
        (r"latitude\s*7440\b", 2023), (r"latitude\s*7450\b", 2024),
        (r"latitude\s*7390\b", 2018), (r"latitude\s*7380\b", 2017),
        (r"latitude\s*7300\b", 2019), (r"latitude\s*7320\b", 2021),
        (r"latitude\s*7340\b", 2023),
        (r"latitude\s*5490\b", 2018), (r"latitude\s*5480\b", 2017),
        (r"latitude\s*5400\b", 2019), (r"latitude\s*5410\b", 2020),
        (r"latitude\s*5420\b", 2021), (r"latitude\s*5430\b", 2022),
        (r"latitude\s*5440\b", 2023), (r"latitude\s*5450\b", 2024),
        (r"latitude\s*5590\b", 2018), (r"latitude\s*5580\b", 2017),
        (r"latitude\s*5500\b", 2019), (r"latitude\s*5510\b", 2020),
        (r"latitude\s*5520\b", 2021), (r"latitude\s*5530\b", 2022),
        (r"latitude\s*5540\b", 2023), (r"latitude\s*5550\b", 2024),
        (r"latitude\s*3500\b", 2019), (r"latitude\s*3510\b", 2020),
        (r"latitude\s*3520\b", 2021), (r"latitude\s*3530\b", 2022),
        (r"latitude\s*3540\b", 2023),
        (r"latitude\s*e7470\b", 2016), (r"latitude\s*e7450\b", 2015),
        (r"latitude\s*e7270\b", 2016), (r"latitude\s*e7280\b", 2017),
        (r"latitude\s*e7290\b", 2018),
        (r"latitude\s*e5440\b", 2014), (r"latitude\s*e5450\b", 2015),
        (r"latitude\s*e5470\b", 2016), (r"latitude\s*e5480\b", 2017),
        # --- Dell Precision / XPS ---
        (r"precision\s*5540\b", 2019), (r"precision\s*5530\b", 2018),
        (r"precision\s*5520\b", 2017), (r"precision\s*5550\b", 2020),
        (r"precision\s*5560\b", 2021), (r"precision\s*5570\b", 2022),
        (r"precision\s*3560\b", 2021), (r"precision\s*3561\b", 2022),
        (r"precision\s*7510\b", 2016), (r"precision\s*7520\b", 2017),
        (r"precision\s*7540\b", 2019), (r"precision\s*7550\b", 2020),
        (r"xps\s*13\s*9370\b", 2018), (r"xps\s*13\s*9380\b", 2019),
        (r"xps\s*13\s*9300\b", 2020), (r"xps\s*13\s*9310\b", 2021),
        (r"xps\s*13\s*9315\b", 2022), (r"xps\s*13\s*9320\b", 2022),
        (r"xps\s*13\s*9340\b", 2024), (r"xps\s*13\s*9345\b", 2024),
        (r"xps\s*13\s*9350\b", 2025),
        (r"xps\s*15\s*7590\b", 2019), (r"xps\s*15\s*9500\b", 2020),
        (r"xps\s*15\s*9510\b", 2021), (r"xps\s*15\s*9520\b", 2022),
        (r"xps\s*15\s*9530\b", 2023),
        (r"xps\s*17\s*9700\b", 2020), (r"xps\s*17\s*9710\b", 2021),
        (r"xps\s*17\s*9720\b", 2022), (r"xps\s*17\s*9730\b", 2023),
        # --- MSI ---
        (r"katana\s*gf66\b", 2021),
        # --- Samsung / Huawei / Honor ---
        (r"galaxy\s*book\s*2\b", 2022), (r"galaxy\s*book\s*3\b", 2023),
        (r"galaxy\s*book\s*4\b", 2024), (r"galaxy\s*book\s*5\b", 2025),
    ]
]

# HP: EliteBook/ProBook G3..G11 -> год = 2013 + G
_HP_GEN_RE = re.compile(r"(?:elitebook|probook).*?\bg(\d{1,2})\b", re.IGNORECASE)

# --- MacBook: правила по чипу ---
_MAC_AIR_RE = re.compile(r"macbook\s*air", re.IGNORECASE)
_MAC_PRO_RE = re.compile(r"macbook\s*pro", re.IGNORECASE)
_CHIP_RE = re.compile(r"\bm([1-4])\b(?:\s*(pro|max))?", re.IGNORECASE)
_YEAR_IN_TEXT_RE = re.compile(r"(?<!\d)(20(?:1[0-9]|2[0-6]))(?!\d)")
_BAD_AFTER_YEAR_RE = re.compile(
    r"\s*(?:₽|руб|р\.|rub|гб|gb|трл|млн|тыс)", re.IGNORECASE)

# --- год по поколению процессора ---
_INTEL_RE = re.compile(r"\bi([3579])[-\s]*(\d{3,5})", re.IGNORECASE)
_ULTRA_RE = re.compile(r"\bultra\s*([579])[-\s]*(\d{3})", re.IGNORECASE)
_RYZEN_RE = re.compile(r"\bryzen\s*[3579]\s*(\d{4})", re.IGNORECASE)
_APPLE_RE = re.compile(r"\bm([1-4])\b", re.IGNORECASE)

_INTEL_GEN_YEAR = {3: 2012, 4: 2013, 5: 2014, 6: 2015, 7: 2016, 8: 2017,
                   9: 2018, 10: 2019, 11: 2020, 12: 2022, 13: 2023, 14: 2024}
_RYZEN_SERIES_YEAR = {2: 2018, 3: 2019, 4: 2020, 5: 2021, 6: 2022, 7: 2023,
                      8: 2024, 9: 2024}
_APPLE_YEAR = {1: 2020, 2: 2022, 3: 2023, 4: 2024}


def year_from_cpu(cpu: str) -> int | None:
    """Оценка года выпуска по процессору."""
    cpu = (cpu or "").strip()
    if not cpu:
        return None
    m = _APPLE_RE.search(cpu)
    if m and ("m" in cpu[:4].lower() or "apple" in cpu.lower()):
        return _APPLE_YEAR.get(int(m.group(1)))
    m = _ULTRA_RE.search(cpu)
    if m:
        num = m.group(2)
        return 2024 if num.startswith("1") else 2025
    m = _INTEL_RE.search(cpu)
    if m:
        num = m.group(2)
        gen = int(num[:2]) if num[0] == "1" else int(num[0])
        return _INTEL_GEN_YEAR.get(gen)
    m = _RYZEN_RE.search(cpu)
    if m:
        return _RYZEN_SERIES_YEAR.get(int(m.group(1)) // 1000)
    return None


def _year_in_text(text: str) -> int | None:
    """Явно указанный год в тексте (не цена и не гигабайты)."""
    for m in _YEAR_IN_TEXT_RE.finditer(text or ""):
        after = text[m.end():m.end() + 8]
        if _BAD_AFTER_YEAR_RE.match(after):
            continue
        # «до 2024 года» — тоже год, ок; исключаем только цены/объёмы
        return int(m.group(1))
    return None


def _rules_year(text: str) -> int | None:
    low = (text or "").lower()
    for rx, year in MODEL_RULES:
        if year is None:
            continue
        if rx.search(low):
            return year
    m = _HP_GEN_RE.search(low)
    if m:
        g = int(m.group(1))
        if g == 1:
            return 2013
        if g == 2:
            return 2014
        if 3 <= g <= 12:
            return 2013 + g
    return None


def _macbook_year(text: str) -> int | None:
    low = (text or "").lower()
    is_air = bool(_MAC_AIR_RE.search(low))
    is_pro = bool(_MAC_PRO_RE.search(low))
    if not (is_air or is_pro):
        return None
    m = _CHIP_RE.search(low)
    if not m:
        return None
    chip = int(m.group(1))
    if is_air:
        return {1: 2020, 2: 2022, 3: 2024, 4: 2025}.get(chip)
    # MacBook Pro
    is13 = bool(re.search(r"\b13\b", low))
    if chip == 1:
        return 2020 if is13 else 2021
    if chip == 2:
        return 2022 if is13 else 2023
    if chip == 3:
        return 2023
    if chip == 4:
        return 2024
    return None


def extract_year(title: str, description: str = "", specs: dict | None = None,
                 model_name: str = "") -> int | None:
    """Определить год выпуска ноутбука по объявлению."""
    specs = specs or {}
    title = smart_latinize(title or "")
    description = smart_latinize(description or "")
    model_name = smart_latinize(model_name or "")
    text = f"{title} {model_name}".strip()
    # 1) база моделей
    y = _rules_year(text)
    if y:
        return y
    y = _macbook_year(text)
    if y:
        return y
    if text != (title or "").strip():
        y = _rules_year(title or "")
        if y:
            return y
        y = _macbook_year(title or "")
        if y:
            return y
    # 2) явный год в заголовке, затем в описании
    for t in (title or "", description or ""):
        y = _year_in_text(t)
        if y:
            return y
    # 3) оценка по процессору
    return year_from_cpu(specs.get("cpu") or "")


def available_years() -> list[str]:
    """Список годов для фильтра (по возрастанию) + «любой»."""
    return ["любой"] + [str(y) for y in range(2010, 2027)]
