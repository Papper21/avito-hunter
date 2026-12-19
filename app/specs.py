"""Извлечение характеристик ноутбука из заголовка и описания объявления.

Авито не отдаёт характеристики в поисковой выдаче, поэтому распознаём их
регулярками по тексту: диагональ, RAM, объём накопителя, процессор, разрешение,
видеокарта, поколение.
"""

import html as _html
import re

from .textnorm import latinize, smart_latinize
from .years import extract_year

# Кавычки и штрихи, которыми пишут дюймы: " ” “ „ ″ ′ ’ ‘ ´ ＂ и т.п.
_DIAG_QUOTES = (
    r"''|′′|[\"“”„‟″′’‘´˝ʺʹ＂＇〃〝〞״«»]|'(?!\d)"
)
_DIAG_UNITS = (
    r"(?:" + _DIAG_QUOTES + r"|"
    r"дюйм[а-яё]*|"
    r"inch(?:es)?(?![a-zа-яё0-9])|"
    r"in(?![a-zа-яё0-9])|"
    r"д\.)"
)

# Число + единица диагонали: «16 дюймов», «16-дюймовый», «16.0"»,
# «16-ти дюймовый», «16 д.», «16 (дюймов)», «16 inch», «16in», «(16")»…
_DIAGONAL_RE = re.compile(
    r"(?<![\d.,])(\d{1,2}(?:[.,]\d+)?)"
    r"\s*(?:\(\s*)?"
    r"(?:[-–—‒‑−]\s*)?(?:ти\s+)?"
    + _DIAG_UNITS +
    r"(?:\s*\))?",
    re.IGNORECASE,
)

# «голая» диагональ: 15.6, 13.3 без слова «дюйм»
_BARE_DIAGONAL_RE = re.compile(
    r"(?<![\d.,руб₽$])(\d{1,2}[.,]\d)\b"
    r"(?!\s*(?:гб|gb|тб|tb|кг|kg|ггц|ghz|гц|hz|вт|w|втч|wh|"
    r"мм|mm|см|cm|тыс|руб|₽|%|процент))",
    re.IGNORECASE,
)

# «14 FHD», «15.6 IPS», «13.3 OLED» — число перед словом про экран
_DIAG_AFTER_RE = re.compile(
    r"(?<![\d.,:xх×/])(\d{1,2}(?:[.,]\d+)?)\s*"
    r"(?:full[\s-]?hd|fhd\+?|ips(?:[\s-]?level)?|oled|amoled|"
    r"mini[\s-]?led|qhd\+?|uhd|wuxga|wqxga|retina|2k|4k)"
    r"(?![a-zа-яё0-9])",
    re.IGNORECASE,
)

# «экран 14», «дисплей: 15.6», «диагональ 14.0» — число после слова про экран
_DIAG_BEFORE_RE = re.compile(
    r"(?:экран[а-яё]*|диспле[йяюе][а-яё]*|матриц[а-яё]*|"
    r"диагонал[а-яё]*|screen(?:\s+size)?|display(?:\s+size)?)"
    r"[^\d\n]{0,28}?"
    r"(\d{1,2}(?:[.,]\d+)?)"
    r"(?![\d])(?!\s*[xх×:/]\s*\d)"
    r"(?!\s*(?:гб|gb|тб|tb|кг|kg|ггц|ghz|гц|hz|вт|w|втч|wh|"
    r"мм|mm|см|cm)\b)",
    re.IGNORECASE,
)

# Числительные прописью: «шестнадцатидюймовый экран»
_DIAG_WORD_PATTERNS = [
    (re.compile(r"\bдесятидюймов\w*", re.IGNORECASE), 10.0),
    (re.compile(r"\bодиннадцатидюймов\w*", re.IGNORECASE), 11.0),
    (re.compile(r"\bдвенадцатидюймов\w*", re.IGNORECASE), 12.0),
    (re.compile(r"\bтринадцатидюймов\w*", re.IGNORECASE), 13.0),
    (re.compile(r"\bчетырнадцатидюймов\w*", re.IGNORECASE), 14.0),
    (re.compile(r"\bпятнадцатидюймов\w*", re.IGNORECASE), 15.0),
    (re.compile(r"\bшестнадцатидюймов\w*", re.IGNORECASE), 16.0),
    (re.compile(r"\bсемнадцатидюймов\w*", re.IGNORECASE), 17.0),
    (re.compile(r"\bвосемнадцатидюймов\w*", re.IGNORECASE), 18.0),
]
_DIAG_EN_WORDS = {
    "ten": 10.0, "eleven": 11.0, "twelve": 12.0, "thirteen": 13.0,
    "fourteen": 14.0, "fifteen": 15.0, "sixteen": 16.0,
    "seventeen": 17.0, "eighteen": 18.0,
}
_DIAG_EN_WORD_RE = re.compile(
    r"\b(ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen)[\s-]?inch(?:es)?\b",
    re.IGNORECASE,
)


def _extract_diagonal(text: str) -> float | None:
    """Найти диагональ экрана в тексте в разных формулировках."""
    if not text:
        return None
    for rx, value in _DIAG_WORD_PATTERNS:
        if rx.search(text):
            return value
    m = _DIAG_EN_WORD_RE.search(text)
    if m:
        return _DIAG_EN_WORDS.get(m.group(1).lower())
    for m in _DIAGONAL_RE.finditer(text):
        val = _clean_number(m.group(1))
        if val is not None and 8 <= val <= 22:
            return round(val, 1)
    for rx in (_DIAG_AFTER_RE, _DIAG_BEFORE_RE, _BARE_DIAGONAL_RE):
        for m in rx.finditer(text):
            val = _clean_number(m.group(1))
            if val is not None and 8 <= val <= 22:
                return round(val, 1)
    return None


def _parse_diag_param(value: str) -> float | None:
    """Диагональ из значения параметра Авито: «16», «16.0"», «16 дюймов»."""
    s = str(value or "").strip()
    if not s or re.search(r"\d{3,4}\s*[xх×]\s*\d{3,4}", s):
        return None
    m = re.search(r"(\d{1,2}(?:[.,]\d+)?)", s)
    if not m:
        return None
    try:
        val = float(m.group(1).replace(",", "."))
    except ValueError:
        return None
    if 8 <= val <= 22:
        return round(val, 1)
    return None

# RAM: «8 гб озу», «оперативной памяти 16 ГБ», «RAM 8gb», «16/512»
_RAM_RE = [
    re.compile(r"(\d{1,3})\s*(?:gb|гб|гиг|gig)\s*(?:озу|оператив|ram|о?зу)", re.IGNORECASE),
    re.compile(r"(?:озу|оперативн\w*|оперативк\w*|ram)\s*:?[^\d]{0,30}?(\d{1,3})\s*(?:gb|гб|гиг)", re.IGNORECASE),
    re.compile(r"(?:озу|оперативн\w*|оперативк\w*)\s*:?\s*(\d{1,3})(?!\d)", re.IGNORECASE),
    re.compile(r"(\d{1,3})\s*(?:озу|оперативн)", re.IGNORECASE),
    re.compile(r"\bram\s*:?\s*(\d{1,3})\b", re.IGNORECASE),
    re.compile(r"\b(\d{1,3})\s*гб\s*(?:озу|оператив|ram)", re.IGNORECASE),
    re.compile(r"\b(\d{1,3})\s*(?:gb|гб)\s*ram\b", re.IGNORECASE),
]

# Пары «RAM/SSD»: «16/512», «8/256 gb», «16gb/512gb»
_PAIR_RE = [
    re.compile(r"\b(\d{1,3})\s*/\s*(\d{3,4})\b"),
    re.compile(r"\b(\d{1,3})\s*(?:gb|гб)\s*/\s*(\d{3,4})\s*(?:gb|гб)\b", re.IGNORECASE),
]

# Накопитель: «ssd 256», «256 gb ssd», «512гб накопитель», «1 tb», «256 ssd»
_STORAGE_RE = [
    re.compile(r"(\d{3,4}|\d[.,]\d)\s*(?:gb|гб)\s*(?:ssd|hdd|nvme|накопит|диск)", re.IGNORECASE),
    re.compile(r"(?:ssd|hdd|nvme|накопит\w*|диск)\s*:?[^\d]{0,15}?(\d{3,4}|\d[.,]\d)\s*(?:gb|гб|tb|тб)", re.IGNORECASE),
    re.compile(r"(\d{3,4})\s*(?:ssd|hdd|nvme)\b", re.IGNORECASE),
    re.compile(r"(?:ssd|hdd|nvme)\s*:?\s*(\d{3,4})\b", re.IGNORECASE),
    re.compile(r"\b(\d+)\s*(?:tb|тб)\b", re.IGNORECASE),
]

_CPU_RE = re.compile(
    r"((?:intel\s+)?(?:core\s*)?i[3579][\s-]*\d{4,5}[a-z]{0,2}\d?"
    r"|(?:amd\s+)?ryzen\s*[3579][^,.;\n]{0,25}"
    r"|(?:intel\s+)?core\s*[iи][3579][^,.;\n]{0,15}"
    r"|ultra\s*[579][^,.;\n]{0,20}"
    r"|pentium[^,.;\n]{0,15}"
    r"|celeron[^,.;\n]{0,15}"
    r"|apple\s*m[1-4](?:\s*(?:pro|max))?"
    r"|\bm[1-4]\b(?:\s*(?:pro|max))?"
    r"|atom[^,.;\n]{0,10})",
    re.IGNORECASE,
)

_RESOLUTION_RE = re.compile(r"\b(\d{3,4})\s*[xх×]\s*(\d{3,4})\b", re.IGNORECASE)


def extract_gpu_from(text: str) -> str | None:
    """Аккуратное извлечение названия видеокарты из текста."""
    if not text:
        return None
    text = latinize(text)
    # NVIDIA GeForce RTX/GTX
    m = re.search(r"\b(rtx|gtx)\s*(\d{3,4})(?:\s*(ti|super))?\b",
                  text, re.IGNORECASE)
    if m:
        g = f"{m.group(1).lower()} {m.group(2)}"
        if m.group(3):
            g += " " + m.group(3).lower()
        return g
    # «голый» номер видеокарты в заголовке: «Legion 5 16/512 1650»
    m = re.search(
        r"(?<![a-z0-9])(1050|1650|1660|2050|2060|2070|2080|"
        r"3050|3060|3070|3080|4050|4060|4070|4080|4090|"
        r"5050|5060|5070|5080|5090)(?:\s*(ti|super))?(?![a-z0-9])",
        text, re.IGNORECASE)
    if m:
        num = int(m.group(1))
        prefix = "gtx" if num in (1050, 1650, 1660) else "rtx"
        g = f"{prefix} {num}"
        if m.group(2):
            g += " " + m.group(2).lower()
        return g
    # NVIDIA MX
    m = re.search(r"\bmx\s*(\d{3})\b", text, re.IGNORECASE)
    if m:
        return f"mx{m.group(1)}"
    # AMD Radeon (дискретные RX / встроенные xxxM)
    m = re.search(r"\bradeon\s+(rx\s*)?(\d{3,4}m?)\b", text, re.IGNORECASE)
    if m:
        prefix = "radeon rx " if m.group(1) else "radeon "
        return prefix + m.group(2).lower()
    if re.search(r"\bradeon\s+vega", text, re.IGNORECASE):
        return "radeon vega"
    if re.search(r"\bradeon\s+graphics", text, re.IGNORECASE):
        return "radeon graphics"
    # Intel
    m = re.search(r"\biris\s*(xe|plus)\b", text, re.IGNORECASE)
    if m:
        return f"iris {m.group(1).lower()}"
    m = re.search(r"\buhd(?:\s+graphics)?\s*(\d{3})\b", text, re.IGNORECASE)
    if m:
        return f"uhd {m.group(1)}"
    if re.search(r"\buhd\s+graphics\b", text, re.IGNORECASE):
        return "uhd graphics"
    m = re.search(r"\bhd\s*(?:graphics\s*)?(\d{3})\b", text, re.IGNORECASE)
    if m:
        return f"hd {m.group(1)}"
    if re.search(r"\bhd\s+graphics\b", text, re.IGNORECASE):
        return "hd graphics"
    m = re.search(r"\barc\s*([a-z]?\d{3})m?\b", text, re.IGNORECASE)
    if m:
        return f"arc {m.group(1).lower()}"
    return None

_GEN_RE = re.compile(r"\bgen\s*[- ]?(\d{1,2})\b", re.IGNORECASE)

_BARE_GB_RE = re.compile(r"\b(\d{1,4})\s*(?:gb|гб|гиг|gig)\b", re.IGNORECASE)

# тип матрицы: ips, oled, tn, va...
_MATRIX_RE = re.compile(
    r"\b(oled|amoled|mini[ -]?led|ips|pls|igzo|va|tn)\b", re.IGNORECASE
)

# яркость: «300 нит», «400 nits», «500 кд/м2»
_BRIGHTNESS_RE = re.compile(
    r"(\d{3,4})\s*(?:нит|nit|nits|кд/м|cd/m)", re.IGNORECASE
)

# Чистка «лишних» совпадений CPU
_BAD_CPU = re.compile(
    r"(яд|поток|generation|ген|ghz|ггц|процессор\s*$)", re.IGNORECASE
)


def _clean_number(value: str) -> float | None:
    """'15,6' -> 15.6, '256' -> 256.0."""
    try:
        return float(value.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def _first_match(re_list, text):
    for rx in re_list:
        m = rx.search(text)
        if m:
            return m
    return None


def extract_specs(title: str, description: str = "") -> dict:
    """Распознать характеристики из текста объявления.

    Возвращает словарь: diagonal, ram, storage, cpu, gpu, resolution, gen.
    """
    # раскодируем HTML-сущности (&quot; -> ", &nbsp; -> пробел) и
    # буквы-двойники в смешанных словах («Intеl», «8 GВ», «IРS»)
    text = smart_latinize(_html.unescape(f"{title}\n{description}"))
    specs: dict = {}

    # --- диагональ ---
    diag = _extract_diagonal(text)
    if diag is not None:
        specs["diagonal"] = diag

    # --- RAM ---
    m = _first_match(_RAM_RE, text)
    if m:
        val = int(float(m.group(1)))
        if 1 <= val <= 128:
            specs["ram"] = val

    # --- пары RAM/SSD ---
    if "ram" not in specs or "storage" not in specs:
        m = _first_match(_PAIR_RE, text)
        if m:
            ram_val, ssd_val = int(m.group(1)), int(m.group(2))
            if 1 <= ram_val <= 128 and specs.get("ram") is None:
                specs["ram"] = ram_val
            if 32 <= ssd_val <= 4096 and specs.get("storage") is None:
                specs["storage"] = ssd_val

    # --- «голые» значения ГБ: 8gb -> RAM, 256gb -> SSD ---
    if "ram" not in specs or "storage" not in specs:
        for m in _BARE_GB_RE.finditer(text):
            val = int(m.group(1))
            after = text[m.end():m.end() + 12].lower()
            is_emmc = "emmc" in after
            if "ram" not in specs and not is_emmc and val in (4, 8, 16, 32, 64, 128):
                specs["ram"] = val
            elif "storage" not in specs and (is_emmc or val >= 120):
                specs["storage"] = val

    # --- накопитель ---
    if "storage" not in specs:
        m = _first_match(_STORAGE_RE, text)
        if m:
            val = _clean_number(m.group(1))
            if val is not None:
                if val < 30:  # терабайты
                    val = int(val * 1024)
                else:
                    val = int(val)
                if 32 <= val <= 8192:
                    specs["storage"] = val

    # --- CPU ---
    m = _CPU_RE.search(text) or _CPU_RE.search(latinize(text))
    if m:
        cpu = re.sub(r"\s+", " ", m.group(1)).strip()
        # обрезаем хвост: «Ryzen 5 Pro — 4.40ггц» -> «Ryzen 5 Pro»
        cpu = re.split(r"[—–/(|,;]", cpu)[0].strip()
        # «i5 8-го поколения» -> «i5 8»
        cpu = re.split(r"поколени|генерац", cpu, flags=re.IGNORECASE)[0]
        cpu = re.sub(r"[-\s]*го\s*$", "", cpu).strip()
        cpu = re.sub(r"\s+", " ", cpu)
        if len(cpu) >= 2 and not _BAD_CPU.search(cpu):
            specs["cpu"] = cpu

    # --- разрешение экрана ---
    m = _RESOLUTION_RE.search(text)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        if 800 <= w <= 5000 and 400 <= h <= 5000 and w > h:
            specs["resolution"] = f"{w}x{h}"

    # --- видеокарта ---
    gpu = extract_gpu_from(text)
    if gpu:
        specs["gpu"] = gpu

    # --- поколение ---
    m = _GEN_RE.search(text)
    if m:
        specs["gen"] = int(m.group(1))

    # --- тип матрицы ---
    m = _MATRIX_RE.search(text)
    if m:
        raw = m.group(1).lower().replace(" ", "")
        raw = raw.replace("-", "")
        specs["matrix"] = "miniled" if "mini" in raw else raw

    # --- яркость экрана ---
    m = _BRIGHTNESS_RE.search(text)
    if m:
        val = int(m.group(1))
        if 100 <= val <= 1600:
            specs["brightness"] = val

    return specs


def apply_item_details(listing, details: dict) -> None:
    """Обновить объявление полными данными со страницы товара.

    details = {"description": полный текст, "params": {характеристика: значение}}
    """
    if not details:
        return
    desc = details.get("description") or ""
    params = details.get("params") or {}
    if desc:
        listing.description = desc
    combined = desc + "\n" + "\n".join(f"{k}: {v}" for k, v in params.items())
    extracted = extract_specs(listing.title, combined)
    merged = dict(getattr(listing, "specs", None) or {})
    merged.update(extracted)  # полное описание точнее, чем обрезанное в поиске
    # точечно из параметров Авито (там значения точные)
    year_from_params = None
    for k, v in params.items():
        kl = str(k).lower()
        sv = str(v)
        if "год" in kl:
            m = re.search(r"\b(20[12]\d)\b", sv)
            if m:
                year_from_params = int(m.group(1))
        if ("диагонал" in kl or "размер экрана" in kl
                or "диагональ дисплея" in kl
                or (kl.strip() in ("экран", "дисплей")
                    and re.search(r"дюйм|inch|[\"“”„″′’']", sv, re.I))):
            diag_val = _parse_diag_param(sv)
            if diag_val is not None:
                merged["diagonal"] = diag_val
        elif "оперативн" in kl or ("озу" in kl and "объем" not in kl):
            m = re.search(r"(\d{1,3})", sv)
            if m and 1 <= int(m.group(1)) <= 128:
                merged["ram"] = int(m.group(1))
        elif "накопит" in kl or "ssd" in kl:
            m = re.search(r"(\d{2,4})", sv)
            if m:
                val = int(m.group(1))
                if 32 <= val <= 8192:
                    merged["storage"] = val
    if year_from_params:
        merged["year"] = year_from_params
    else:
        try:
            # используем полное описание ВМЕСТЕ с параметрами Авито
            year = extract_year(listing.title, combined, merged,
                                getattr(listing, "model_name", "") or "")
            if year:
                merged["year"] = year
        except Exception:
            pass
    listing.specs = merged
