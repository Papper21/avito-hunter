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

# уточнения линии внутри серии: Legion 5 Pro, IdeaPad Slim 3, EliteBook 840 Aero…
_SERIES_MODIFIERS = {
    "legion": ("pro", "slim"),
    "ideapad": ("pro", "slim", "gaming", "flex", "duet"),
    "thinkpad": ("carbon", "yoga", "nano", "extreme"),
    "thinkbook": ("plus", "p"),
    "elitebook": ("aero", "x360"),
    "probook": ("x360",),
    "pavilion": ("gaming", "aero", "plus", "x360"),
    "spectre": ("x360",),
    "envy": ("x360",),
    "zbook": ("studio", "firefly", "power"),
    "inspiron": ("plus",),
    "rog": ("strix", "zephyrus", "flow", "scar"),
    "vivobook": ("pro", "gaming", "flip", "oled", "s"),
    "zenbook": ("pro", "duo", "flip", "s"),
    "expertbook": ("flip", "pro"),
    "yoga": ("pro", "slim"),
    "redmibook": ("pro",),
    "magicbook": ("pro", "x"),
    "galaxy book": ("pro", "360", "flex", "odyssey"),
    "matebook": ("pro", "x"),
    "xps": ("plus",),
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
    model_tok = find_model_token(title)
    tok = model_tok

    # номер модели сразу после названия серии: «EliteBook 840», «Legion 5»,
    # «IdeaPad 3», «Legion Pro 5», «IdeaPad Slim 3»...
    if s:
        mods = _SERIES_MODIFIERS.get(s, ())
        if mods:
            mod_pat = "|".join(re.escape(x) for x in mods)
            rx = (r"\b" + re.escape(s) + r"\s*(?:(?:" + mod_pat +
                  r")\s+){0,2}(\d{1,4})\b")
        else:
            rx = r"\b" + re.escape(s) + r"\s*[- ]?\s*(\d{1,4})\b"
        m = re.search(rx, title, re.IGNORECASE)
        if m:
            num = m.group(1)
            # не принимаем год выпуска за номер модели
            if not (len(num) == 4 and 2010 <= int(num) <= 2035):
                tok = num

    parts = []
    if s:
        parts.append(s)
    if tok:
        parts.append(tok)
        if s:
            # сохраняем код модели, если номер после серии — это размер
            # или линейка (VivoBook 15 X515EA, Nitro 5 AN515, Aspire 5 A515)
            if (tok.isdigit() and model_tok and model_tok != tok
                    and not re.fullmatch(r"g\d{1,2}", model_tok)
                    and model_tok not in _SERIES_MODIFIERS.get(s, ())
                    and re.search(r"[a-z]", model_tok)
                    and re.search(r"\d", model_tok)):
                parts.append(model_tok)
            low_title = title.lower()
            for mod in _SERIES_MODIFIERS.get(s, ()):
                if re.search(r"(?<![a-z0-9])" + re.escape(mod) +
                             r"(?![a-z0-9])", low_title):
                    parts.append(mod)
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


# ---------------------------------------------------------------- рыночная цена

_INTEL_TIER_RE = re.compile(r"\bi([3579])[\s-]*\d{3,5}", re.IGNORECASE)
_INTEL_BARE_RE = re.compile(r"\bi([3579])\b", re.IGNORECASE)
_RYZEN_TIER_RE = re.compile(r"\bryzen\s*([3579])\b", re.IGNORECASE)
_ULTRA_TIER_RE = re.compile(r"\bultra\s*([579])\b", re.IGNORECASE)
_APPLE_TIER_RE = re.compile(r"\b(?:apple\s+)?m([1-4])\b", re.IGNORECASE)


def _norm_gpu_class(specs: dict) -> str:
    """Класс видеокарты для сравнения цен: rtx 3060, gtx 1650, igpu…"""
    gpu = ((specs or {}).get("gpu") or "").strip().lower()
    if not gpu:
        return ""
    gpu = re.sub(r"^(?:nvidia\s+)?(?:geforce\s+)?", "", gpu)
    gpu = re.sub(r"^(?:amd|intel)\s+", "", gpu)
    gpu = re.sub(r"\s+", " ", gpu).strip()
    if gpu.startswith(("rtx", "gtx", "mx", "arc")) or gpu.startswith("radeon rx"):
        return gpu
    if any(k in gpu for k in ("iris", "uhd", "hd graphics", "radeon graphics",
                              "radeon vega", "vega", "graphics")):
        return "igpu"
    return gpu


def _cpu_class(specs: dict) -> str:
    """Класс процессора: i5, i7, r5, r7, ultra7, m1…"""
    cpu = ((specs or {}).get("cpu") or "").lower()
    if not cpu:
        return ""
    m = _APPLE_TIER_RE.search(cpu)
    if m:
        return f"m{m.group(1)}"
    m = _ULTRA_TIER_RE.search(cpu)
    if m:
        return f"ultra{m.group(1)}"
    m = _RYZEN_TIER_RE.search(cpu)
    if m:
        return f"r{m.group(1)}"
    m = _INTEL_TIER_RE.search(cpu) or _INTEL_BARE_RE.search(cpu)
    if m:
        return f"i{m.group(1)}"
    for name in ("pentium", "celeron", "atom"):
        if name in cpu:
            return name
    return ""


def _ram_bucket(specs: dict) -> str:
    val = (specs or {}).get("ram")
    if not isinstance(val, (int, float)) or val <= 0:
        return ""
    if val <= 4:
        return "4"
    if val <= 8:
        return "8"
    if val <= 16:
        return "16"
    if val <= 32:
        return "32"
    return "64"


def _storage_bucket(specs: dict) -> str:
    val = (specs or {}).get("storage")
    if not isinstance(val, (int, float)) or val <= 0:
        return ""
    if val <= 128:
        return "128"
    if val <= 256:
        return "256"
    if val <= 512:
        return "512"
    if val <= 1024:
        return "1024"
    return "2048"


def _diag_bucket(specs: dict) -> str:
    val = (specs or {}).get("diagonal")
    if not isinstance(val, (int, float)) or val <= 0:
        return ""
    if val < 13:
        return "small"
    if val < 14.5:
        return "14"
    if val < 16:
        return "15"
    if val < 17.5:
        return "17"
    return "18+"


def _group_market(prices: list[int]):
    """Медиана группы с защитой от одиночных выбросов.

    Возвращает (рыночная_цена, сколько_цен_учтено) или (None, 0).
    """
    vals = [int(p) for p in prices if isinstance(p, (int, float)) and p > 0]
    if len(vals) < MIN_GROUP:
        return None, 0
    med = median(vals)
    if len(vals) >= 4:
        devs = [abs(p - med) for p in vals]
        mad = median(devs)
        limit = 3.5 * 1.4826 * mad if mad > 0 else med * 0.5
        if limit > 0:
            kept = [p for p in vals if abs(p - med) <= limit]
            if len(kept) >= MIN_GROUP:
                vals = kept
                med = median(vals)
    return int(med), len(vals)


def analyze_market(listings: list[Listing]) -> dict:
    """Считает рыночные цены и % выгоды для каждого объявления.

    Сравниваем только похожие ноутбуки: та же модель (серия + линия),
    тот же класс видеокарты и, по возможности, процессора / памяти /
    накопителя / диагонали. Если похожих объявлений мало — рыночная
    цена не выдумывается по всей серии, а остаётся пустой («—»).
    """
    attrs: list[tuple] = []
    level_maps: list[dict[tuple, list[int]]] = [{} for _ in range(6)]
    base_gpu_classes: dict[str, set[str]] = {}
    base_has_unknown_gpu: set[str] = set()

    for l in listings:
        specs = getattr(l, "specs", None) or {}
        base = (l.model_key or "").strip()
        gpu = _norm_gpu_class(specs)
        cpu = _cpu_class(specs)
        ram = _ram_bucket(specs)
        storage = _storage_bucket(specs)
        diag = _diag_bucket(specs)
        attrs.append((base, gpu, cpu, ram, storage, diag))
        if gpu:
            base_gpu_classes.setdefault(base, set()).add(gpu)
        else:
            base_has_unknown_gpu.add(base)
        keys = (
            (base, gpu, cpu, ram, storage, diag),
            (base, gpu, cpu, ram, diag),
            (base, gpu, cpu, ram),
            (base, gpu, cpu),
            (base, gpu),
            (base,),
        )
        for lvl, key in zip(level_maps, keys):
            lvl.setdefault(key, []).append(l.price)

    all_prices = [l.price for l in listings]
    global_median = int(median(all_prices)) if all_prices else 0

    group_cache: dict[tuple, tuple] = {}
    for l, (base, gpu, cpu, ram, storage, diag) in zip(listings, attrs):
        known_gpus = base_gpu_classes.get(base, set())
        multi_gpu = len(known_gpus) > 1
        has_discrete = any(c != "igpu" for c in known_gpus)
        keys = (
            (base, gpu, cpu, ram, storage, diag),
            (base, gpu, cpu, ram, diag),
            (base, gpu, cpu, ram),
            (base, gpu, cpu),
            (base, gpu),
            (base,),
        )
        result = None
        # если у модели бывают разные или дискретные видеокарты, объявление
        # без указания видеокарты нельзя сравнивать со всей серией — «—»
        unknown_gpu_risky = (gpu == "" and (multi_gpu or has_discrete))
        base_merge_unsafe = (multi_gpu or
                             (has_discrete and base in base_has_unknown_gpu))
        if not unknown_gpu_risky:
            for idx, key in enumerate(keys):
                if idx == 5 and base_merge_unsafe:
                    continue
                prices = level_maps[idx].get(key)
                if not prices or len(prices) < MIN_GROUP:
                    continue
                cache_key = (idx, key)
                if cache_key not in group_cache:
                    group_cache[cache_key] = _group_market(prices)
                market, count = group_cache[cache_key]
                if market:
                    result = (market, count)
                    break
        if result:
            l.market_price, l.group_count = result
        else:
            l.market_price, l.group_count = None, 0
        if l.market_price and l.market_price > 0:
            l.deviation = round(
                (l.market_price - l.price) / l.market_price * 100, 1)
        else:
            l.deviation = 0.0

    priced_bases = {a[0] for l, a in zip(listings, attrs) if l.market_price}
    return {
        "total": len(listings),
        "groups": len(priced_bases),
        "global_median": global_median,
        "avg_price": int(sum(all_prices) / len(all_prices)) if all_prices else 0,
        "min_price": min(all_prices) if all_prices else 0,
        "max_price": max(all_prices) if all_prices else 0,
    }


def top_deals(listings: list[Listing], min_benefit: float = 3.0) -> list[Listing]:
    """Самые выгодные объявления: дешевле рынка на min_benefit % и более."""
    out = [l for l in listings
           if l.market_price and l.deviation >= min_benefit]
    out.sort(key=lambda x: (-x.deviation, x.price))
    return out
