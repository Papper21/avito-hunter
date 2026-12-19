"""Поиск года выпуска ноутбука на внешних сайтах.

Используется только когда год не удалось определить по заголовку/описанию,
полным характеристикам Авито и процессору. Результаты кэшируются в
laptop_years.json (один запрос на модель, а не на каждое объявление).

Источники (проверены на доступность):
- LaptopMedia (WordPress API поиска) — даты статей/обзоров моделей;
- Wikipedia API — годы в таблицах/разделах линеек ноутбуков.

DNS/Citilink/Notebookcheck автоматически недоступны (антибот/JS-поиск),
поэтому в автоматический поиск не включены.
"""

import html
import json
import os
import re
import time

import requests

from .textnorm import smart_latinize

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(APP_DIR, "laptop_years.json")

_CACHE: dict | None = None
_MISSES: set[str] = set()

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

_GENERIC_WORDS = {
    "ноутбук", "ноутбуки", "ноут", "игровой", "игровая", "игровое",
    "laptop", "notebook", "ultrabook", "new", "бу", "продам", "продаю",
}

# токены-характеристики, которые не являются моделью
_SPEC_TOKEN_RE = re.compile(
    r"^(?:i[3579]|rtx|gtx|mx|rx|ddr|ssd|hdd|nvme|emmc|fhd|uhd|qhd|ips|"
    r"oled|wifi|usb|hdmi|type|thunderbolt|intel|amd|ryzen|core|ultra)"
)

_BRANDS = [
    ("Lenovo", (r"lenovo", r"леново")),
    ("ASUS", (r"asus", r"асус", r"эсус")),
    ("HP", (r"hp", r"hewlett", r"хьюлетт")),
    ("Dell", (r"dell", r"делл")),
    ("MSI", (r"msi", r"мси")),
    ("Gigabyte", (r"gigabyte", r"гигабайт")),
    ("Acer", (r"acer", r"асер", r"эйсер")),
    ("Aorus", (r"aorus", r"аорус")),
    ("Alienware", (r"alienware", r"элиенваре")),
    ("Honor", (r"honor", r"хонор")),
    ("Huawei", (r"huawei", r"хуавей", r"хуавэй")),
    ("Apple", (r"apple", r"macbook", r"макбук", r"эппл")),
    ("Samsung", (r"samsung", r"самсунг")),
]


def _norm(text: str) -> str:
    return smart_latinize(text or "").replace("ё", "е").lower()


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", _norm(text))


def _detect_brand(text: str) -> str:
    low = _norm(text)
    for brand, pats in _BRANDS:
        for p in pats:
            if len(p) <= 3:
                if re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])",
                             low):
                    return brand
            elif p in low:
                return brand
    return ""


def _extra_model_codes(title: str, phrase_tokens: list[str]) -> list[str]:
    """Дополнительные коды модели из заголовка (X515, AN515-55, 9SC...)."""
    t = _norm(title)
    # убираем процессор/видеокарту/память/экран/годы, чтобы не принять их за модель
    t = re.sub(r"\b(?:intel\s+)?(?:core\s*)?i[3579][\s-]*\d{3,5}[a-z0-9]*\b",
               " ", t)
    t = re.sub(r"\bryzen\s*[3579]?\s*\d{4}[a-z0-9]*\b", " ", t)
    t = re.sub(r"\bultra\s*[579][\s-]*\d{3}[a-z0-9]*\b", " ", t)
    t = re.sub(r"\b(?:rtx|gtx)\s*\d{3,4}(?:\s*(?:ti|super))?\b", " ", t)
    t = re.sub(r"\bmx\s*\d{3}\b", " ", t)
    t = re.sub(r"\bradeon\s+[a-z0-9]+\b", " ", t)
    t = re.sub(r"\b\d{1,3}\s*(?:gb|гб|tb|тб)\b", " ", t)
    t = re.sub(r"\b\d{1,3}\s*/\s*\d{3,4}\b", " ", t)
    t = re.sub(r"\b(?:ddr\d|ssd|hdd|nvme|emmc|fhd|uhd|qhd|oled|ips|tn|"
               r"wifi|wi-fi|bluetooth|usb[-\s]?\w*|hdmi|type-c|"
               r"thunderbolt)\b", " ", t)
    t = re.sub(r"\b20[12]\d\b", " ", t)
    out: list[str] = []
    seen = set(phrase_tokens)
    for tok in _tokens(t):
        if len(tok) < 3:
            continue
        if not re.search(r"[a-z]", tok) or not re.search(r"\d", tok):
            continue
        if _SPEC_TOKEN_RE.match(tok) or tok.isdigit():
            continue
        if tok in seen:
            continue
        seen.add(tok)
        out.append(tok)
        if len(out) >= 2:
            break
    return out


def _model_phrase(model_name: str, title: str) -> str:
    mn = re.sub(r"\s+", " ", _norm(model_name)).strip(" -—–,.")
    if not mn or mn in ("—", "-"):
        return ""
    # X1 Carbon: extract_model_display может вернуть «Carbon Gen 10» без X1
    if "carbon" in mn and "x1" not in _tokens(mn):
        if "x1" in set(_tokens(title)):
            mn = "x1 " + mn
    mn = re.sub(r"\bgen\s*(\d+)\b", r"gen \1", mn)
    return mn


def _build_lookup_key(model_name: str, title: str, brand: str = ""):
    phrase = _model_phrase(model_name, title)
    if not phrase:
        return None, [], "", ""
    phrase_tokens = _tokens(phrase)
    # слишком общая модель из одного слова без цифр/кодов — не ищем
    if not phrase_tokens:
        return None, [], "", ""
    # если в заголовке между словами модели есть уточнение (например,
    # «EliteBook 840 Aero G8» при модели «EliteBook 840 G8») — не рискуем
    title_tokens = _tokens(title)
    if title_tokens:
        n = len(phrase_tokens)
        contiguous = any(title_tokens[i:i + n] == phrase_tokens
                         for i in range(max(0, len(title_tokens) - n + 1)))
        if not contiguous:
            idx = 0
            for tok in title_tokens:
                if idx < n and tok == phrase_tokens[idx]:
                    idx += 1
            if idx == n:
                return None, [], "", ""
    extra = _extra_model_codes(title, phrase_tokens)
    if len(phrase_tokens) < 2 and not extra:
        # например, «GF63» без поколения — слишком неоднозначно
        return None, [], "", ""
    br = brand or _detect_brand(f"{title} {model_name}")
    query_parts = []
    if br:
        query_parts.append(br)
    query_parts.append(phrase)
    query_parts.extend(extra)
    query = " ".join(query_parts).strip()
    key = phrase + ("|" + ",".join(sorted(extra)) if extra else "")
    return key, phrase_tokens, extra, query


def _title_matches(title_html: str, phrase_tokens: list[str],
                   extra_codes: list[str]) -> bool:
    plain = html.unescape(re.sub(r"<[^>]+>", " ", title_html or ""))
    toks = _tokens(plain)
    if not toks:
        return False
    low = " ".join(toks)
    # сравнительные статьи и подборки часто выходят позже релиза
    if re.search(r"\b(?:vs|versus|comparison)\b", low):
        return False
    if "amazon." in low or "best-selling" in low or "top 10" in low:
        return False
    n = len(phrase_tokens)
    contiguous = any(toks[i:i + n] == phrase_tokens
                     for i in range(max(0, len(toks) - n + 1)))
    if not contiguous:
        return False
    for code in extra_codes:
        matched = False
        for tok in toks:
            if tok == code:
                matched = True
                break
            if len(code) >= 4 and len(tok) >= 4 and (
                    tok.startswith(code) or code.startswith(tok)):
                matched = True
                break
        if not matched:
            return False
    return True


def _http_json(url: str, params: dict, timeout: float = 5.0):
    r = requests.get(url, params=params, headers=_HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _laptopmedia_year(query: str, phrase_tokens: list[str],
                      extra: list[str]) -> int | None:
    try:
        data = _http_json(
            "https://laptopmedia.com/wp-json/wp/v2/posts",
            {"search": query, "per_page": 20, "_fields": "date,title,link"},
            timeout=6.0)
    except Exception:
        return None
    if not isinstance(data, list):
        return None
    years: list[int] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        t = item.get("title") or {}
        title_html = t.get("rendered", "") if isinstance(t, dict) else str(t)
        if not _title_matches(title_html, phrase_tokens, extra):
            continue
        m = re.match(r"(20[12]\d)", str(item.get("date") or ""))
        if m:
            years.append(int(m.group(1)))
    if not years:
        return None
    return min(years)


def _wiki_extract_year(token: str, phrase_tokens: list[str],
                       query: str) -> int | None:
    try:
        sr = _http_json(
            "https://en.wikipedia.org/w/api.php",
            {"action": "query", "list": "search", "srsearch": query,
             "format": "json", "srlimit": 3},
            timeout=5.0)
        results = (sr.get("query") or {}).get("search") or []
    except Exception:
        return None
    candidates: set[int] = set()
    for res in results[:2]:
        page_title = res.get("title") if isinstance(res, dict) else None
        if not page_title:
            continue
        try:
            ex = _http_json(
                "https://en.wikipedia.org/w/api.php",
                {"action": "query", "prop": "extracts", "explaintext": 1,
                 "titles": page_title, "format": "json", "redirects": 1},
                timeout=5.0)
            pages = (ex.get("query") or {}).get("pages") or {}
            text = ""
            for p in pages.values():
                if isinstance(p, dict):
                    text = p.get("extract") or ""
                    break
        except Exception:
            continue
        if not text:
            continue
        low = _norm(text)
        for m in re.finditer(r"(?<![a-z0-9])" + re.escape(token) +
                             r"(?![a-z0-9])", low):
            before = low[max(0, m.start() - 160):m.start()]
            after = low[m.end():m.end() + 90]
            # сначала ищем ближайший заголовок-год раздела (== 2018 ==)
            headings = re.findall(r"={2,}\s*(20[12]\d)\s*={2,}", before)
            if headings:
                candidates.add(int(headings[-1]))
                continue
            years = set(int(y) for y in
                        re.findall(r"\b(20[12]\d)\b", before[-80:] + " " + after))
            if len(years) == 1:
                candidates.add(next(iter(years)))
    if len(candidates) == 1:
        return next(iter(candidates))
    return None


def _load_cache() -> dict:
    global _CACHE
    if _CACHE is None:
        try:
            with open(CACHE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            _CACHE = {str(k): int(v) for k, v in data.items()}
        except Exception:
            _CACHE = {}
    return _CACHE


def _save_cache():
    if _CACHE is None:
        return
    try:
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_CACHE, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, CACHE_PATH)
    except Exception:
        pass


def lookup_year(model_name: str, title: str = "", description: str = "",
                cpu: str = "", brand: str = "") -> int | None:
    """Найти год выпуска модели на внешних сайтах (с кэшем)."""
    key, phrase_tokens, extra, query = _build_lookup_key(
        model_name, title, brand)
    if not key or not query:
        return None
    cache = _load_cache()
    if key in cache:
        return cache[key]
    if key in _MISSES:
        return None
    year = _laptopmedia_year(query, phrase_tokens, extra)
    if not year:
        # для Wikipedia ищем по самому «сильному» коду модели (с цифрами)
        cand = phrase_tokens + extra
        strong = max(
            cand,
            key=lambda t: (bool(re.search(r"[a-z]", t) and re.search(r"\d", t)),
                           bool(re.search(r"\d", t)), len(t)))
        year = _wiki_extract_year(strong, phrase_tokens, query)
    if year and 2010 <= year <= 2026:
        cache[key] = int(year)
        _save_cache()
        return int(year)
    _MISSES.add(key)
    return None


def clear_memory_cache():
    """Сбросить кэш в памяти (для тестов)."""
    global _CACHE
    _CACHE = None
    _MISSES.clear()
