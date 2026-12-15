"""Анализ рынка: нормализация моделей, медианные цены, оценка выгодности.

Идея: объявления группируются по модели (например, «thinkpad t480»),
внутри группы считается медианная цена — это и есть «рыночная цена».
Если объявление дешевле медианы своей группы — оно выгодное.
"""

import re
from statistics import median

from .models import Listing
from .textnorm import smart_latinize

# Известные серии ноутбуков -> каноническое имя
SERIES = {
    "thinkpad": "thinkpad",
    "ideapad": "ideapad",
    "legion": "legion",
    "yoga": "yoga",
    "thinkbook": "thinkbook",
    "loq": "loq",
    "elitebook": "elitebook",
    "probook": "probook",
    "pavilion": "pavilion",
    "victus": "victus",
    "omen": "omen",
    "spectre": "spectre",
    "envy": "envy",
    "zbook": "zbook",
    "latitude": "latitude",
    "inspiron": "inspiron",
    "precision": "precision",
    "vostro": "vostro",
    "alienware": "alienware",
    "xps": "xps",
    "vivobook": "vivobook",
    "zenbook": "zenbook",
    "rog": "rog",
    "tuf": "tuf",
    "expertbook": "expertbook",
    "proart": "proart",
    "aspire": "aspire",
    "nitro": "nitro",
    "predator": "predator",
    "swift": "swift",
    "extensa": "extensa",
    "travelmate": "travelmate",
    "katana": "katana",
    "modern": "msi modern",
    "prestige": "prestige",
    "raider": "raider",
    "stealth": "stealth",
    "creator": "creator",
    "macbook air": "macbook air",
    "macbook pro": "macbook pro",
    "macbook": "macbook",
    "galaxy book": "galaxy book",
    "galaxybook": "galaxy book",
    "matebook": "matebook",
    "redmibook": "redmibook",
    "honor magicbook": "magicbook",
    "magicbook": "magicbook",
}

# Токен модели: T480, X220, E14, T14s, X1, L15, G5, 5i и т.п.
_MODEL_RE = re.compile(
    r"\b([A-Za-z]{1,2}\s?\d{2,4}(?:[a-z]{1,2})?)\b", re.IGNORECASE
)
# «T480», «X1 Carbon» — у X1 модель «x1»
_X1_RE = re.compile(r"\bx\s?1\b", re.IGNORECASE)
# У MacBook — важнее чип M1/M2/M3
_MCHIP_RE = re.compile(r"\bm([1-4])\b", re.IGNORECASE)
# Год/поколение: «Gen 2», «2019», «G11»
_GEN_RE = re.compile(r"\bgen\s*[- ]?(\d{1,2})\b|\bg(\d{1,2})\b", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(20[12]\d)\b")

_STOP_WORDS = {
    "gb", "gб", "гб", "ssd", "hdd", "tb", "ips", "fhd", "full", "hd", "ram",
    "ru", "rus", "russian", "гб", "windows", "win", "pro", "core", "intel",
    "amd", "ryzen", "bios", "на", "с", "и", "для", "или", "не", "от",
}


def find_series(title: str) -> str:
    """Определить серию по заголовку."""
    low = title.lower()
    for name, canonical in SERIES.items():
        if name in low:
            return canonical
    return ""


def find_model_token(title: str) -> str:
    """Токен модели из заголовка: 't480', 't14', 'x1', 'e14'..."""
    if _X1_RE.search(title):
        return "x1"
    m = _MODEL_RE.search(title)
    if m:
        tok = re.sub(r"\s+", "", m.group(1)).lower()
        if tok not in _STOP_WORDS and len(tok) >= 3:
            if not tok.startswith(("rtx", "gtx", "intel", "amd")):
                return tok
    return ""


def model_key(title: str, brand: str = "", series: str = "") -> str:
    """Нормализованный ключ модели для сравнения цен.

    Примеры: 'thinkpad t480', 'thinkpad t14 gen2', 'macbook air m1',
    'lenovo ideapad 3', 'как есть' (если модель не распознана — полный заголовок).
    """
    s = (series or find_series(title)).lower()
    tok = find_model_token(title)

    # номер модели сразу после названия серии: «EliteBook 840», «ProBook 450»
    if s:
        m = re.search(r"\b" + re.escape(s) + r"\s*[- ]?\s*(\d{2,4})\b",
                      title, re.IGNORECASE)
        if m:
            tok = m.group(1)

    parts = []
    if s:
        parts.append(s)
    if tok:
        parts.append(tok)
    if s in ("macbook", "macbook air", "macbook pro"):
        m = _MCHIP_RE.search(title)
        if m:
            parts.append(f"m{m.group(1)}")
        yr = _YEAR_RE.search(title)
        if yr:
            parts.append(yr.group(1))
    g = _GEN_RE.search(title)
    if g and parts:
        gen = g.group(1) or g.group(2)
        # не дублируем поколение, если оно уже в токене («g10», «gen10»)
        if not (tok.endswith(f"g{gen}") or tok.endswith(f"gen{gen}")):
            parts.append(f"gen{gen}")
    if brand and not s:
        parts.insert(0, brand.lower())

    if not parts:
        # совсем не распознано — используем нормализованный заголовок
        norm = re.sub(r"[^\wа-яё ]", " ", title.lower())
        norm = re.sub(r"\s+", " ", norm).strip()
        return norm[:60]

    return " ".join(parts)


MIN_GROUP = 3  # минимум объявлений, чтобы считать медиану группы надёжной

# ---------------------------------------------------------------- модель (для показа)

_SERIES_DISPLAY = {
    "thinkpad": "ThinkPad", "ideapad": "IdeaPad", "legion": "Legion",
    "yoga": "Yoga", "thinkbook": "ThinkBook", "loq": "LOQ",
    "elitebook": "EliteBook", "probook": "ProBook", "pavilion": "Pavilion",
    "victus": "Victus", "omen": "Omen", "spectre": "Spectre", "envy": "Envy",
    "zbook": "ZBook", "latitude": "Latitude", "xps": "XPS",
    "inspiron": "Inspiron", "precision": "Precision", "vostro": "Vostro",
    "alienware": "Alienware", "vivobook": "VivoBook", "zenbook": "ZenBook",
    "rog": "ROG", "tuf": "TUF", "expertbook": "ExpertBook", "proart": "ProArt",
    "aspire": "Aspire", "nitro": "Nitro", "predator": "Predator",
    "swift": "Swift", "extensa": "Extensa", "travelmate": "TravelMate",
    "katana": "Katana", "msi modern": "Modern", "prestige": "Prestige",
    "raider": "Raider", "stealth": "Stealth", "creator": "Creator",
    "macbook air": "MacBook Air", "macbook pro": "MacBook Pro",
    "macbook": "MacBook", "galaxy book": "Galaxy Book",
    "matebook": "MateBook", "magicbook": "MagicBook",
}

_GEN_WORD_RE = re.compile(r"\bgen\s*[- ]?(\d{1,2})\b", re.IGNORECASE)
_G_SUFFIX_RE = re.compile(r"\bg(\d{1,2})\b", re.IGNORECASE)
_M_CHIP_RE = re.compile(r"\bm([1-4])\b(?:\s*(pro|max))?", re.IGNORECASE)

# токены, которые не являются моделью ноутбука
_BAD_TOK_PREFIX = ("mx", "gtx", "rtx", "arc", "uhd", "iris", "ddr", "usb",
                   "hdmi", "wifi", "ssd", "hdd", "win", "lte", "nvme", "type")


def _valid_model_token(tok: str) -> bool:
    if not tok:
        return False
    low = tok.lower()
    if low.startswith(_BAD_TOK_PREFIX):
        return False
    if re.match(r"^i[3579]", low):  # процессор i5/i7...
        return False
    return True


def _pretty_token(tok: str) -> str:
    """t480s -> T480s, gf63 -> GF63, x220 -> X220."""
    return re.sub(r"^([a-z]+)", lambda m: m.group(1).upper(), tok)


def _model_display_from(text: str) -> str:
    """Название модели из одного текста (заголовок или описание)."""
    if not text:
        return ""
    text = smart_latinize(text)
    low = text.lower()

    # Apple: MacBook Air/Pro + чип/размер
    if "macbook" in low:
        if "macbook air" in low:
            name = "MacBook Air"
        elif "macbook pro" in low:
            name = "MacBook Pro"
        else:
            name = "MacBook"
        m = _M_CHIP_RE.search(text)
        if m:
            chip = f"M{m.group(1)}"
            if m.group(2):
                chip += " " + m.group(2).capitalize()
            size_m = re.search(r"\b(1[1-7])\b", text)
            mid = ""
            if size_m and name == "MacBook Pro":
                mid = f" {size_m.group(1)}"
            return f"{name}{mid} {chip}".strip()
        return name

    # X1 Carbon: «carbon gen 10» / «X1 Carbon»
    if "carbon" in low:
        g = _GEN_WORD_RE.search(text)
        return f"Carbon Gen {g.group(1)}" if g else "X1 Carbon"

    s = find_series(text)
    tok = ""
    if s:
        # номер модели сразу после серии: «EliteBook 840», «Legion 5»
        m = re.search(r"\b" + re.escape(s) + r"\s*[- ]?\s*(\d{1,4})\b",
                      text, re.IGNORECASE)
        if m:
            tok = m.group(1)
    if not tok:
        tok = find_model_token(text)
        if not _valid_model_token(tok):
            tok = ""
    if not s and not tok:
        return ""

    parts: list[str] = []
    if s:
        parts.append(_SERIES_DISPLAY.get(s, s.capitalize()))
    if tok:
        parts.append(_pretty_token(tok))
    g = _GEN_WORD_RE.search(text)
    if g:
        parts.append(f"Gen {g.group(1)}")
    else:
        gs = _G_SUFFIX_RE.search(text)
        if gs and (tok.lower() != f"g{gs.group(1)}"):
            parts.append(f"G{gs.group(1)}")
    return " ".join(parts)


def extract_model_display(title: str, description: str = "") -> str:
    """Красивое название модели ноутбука для таблицы.

    Сначала ищем в заголовке; если там модели нет (или только серия без
    номера) — ищем в описании объявления. Примеры: «Carbon Gen 10», «T480s».
    """
    t_name = _model_display_from(title)
    d_name = _model_display_from(description)

    def has_digit(name: str) -> bool:
        return bool(re.search(r"\d", name or ""))

    if t_name and has_digit(t_name):
        return t_name
    if d_name and has_digit(d_name):
        return d_name
    return t_name or d_name or "—"


def analyze_market(listings: list[Listing]) -> dict:
    """Считает рыночные цены и % выгоды для каждого объявления.

    Возвращает статистику: количество групп, медианы и т.п.
    """
    groups: dict[str, list[int]] = {}
    for l in listings:
        groups.setdefault(l.model_key, []).append(l.price)

    # Медианы по группам
    group_medians = {}
    for key, prices in groups.items():
        group_medians[key] = int(median(prices))

    all_prices = [l.price for l in listings]
    global_median = int(median(all_prices)) if all_prices else 0

    # Медианы по бренду (запасной ориентир)
    brand_groups: dict[str, list[int]] = {}
    for l in listings:
        b = (l.model_key or "").split(" ")[0] or "прочие"
        brand_groups.setdefault(b, []).append(l.price)
    brand_medians = {k: int(median(v)) for k, v in brand_groups.items()}

    for l in listings:
        prices = groups.get(l.model_key, [])
        l.group_count = len(prices)
        if len(prices) >= MIN_GROUP:
            market = group_medians[l.model_key]
        else:
            # мало данных по модели — ориентируемся на бренд/весь рынок
            b = (l.model_key or "").split(" ")[0] or "прочие"
            market = brand_medians.get(b, global_median)
        l.market_price = market if market else None
        if l.market_price and l.market_price > 0:
            l.deviation = round((l.market_price - l.price) / l.market_price * 100, 1)
        else:
            l.deviation = 0.0

    return {
        "total": len(listings),
        "groups": sum(1 for p in groups.values() if len(p) >= MIN_GROUP),
        "global_median": global_median,
        "avg_price": int(sum(all_prices) / len(all_prices)) if all_prices else 0,
        "min_price": min(all_prices) if all_prices else 0,
        "max_price": max(all_prices) if all_prices else 0,
    }


def top_deals(listings: list[Listing], min_benefit: float = 3.0) -> list[Listing]:
    """Самые выгодные объявления: дешевле рынка на min_benefit % и более."""
    out = [l for l in listings if l.deviation >= min_benefit]
    out.sort(key=lambda x: (-x.deviation, x.price))
    return out
