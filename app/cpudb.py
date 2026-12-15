"""База мощностей процессоров с technical.city + автофолбэк.

Схема работы:
1. Имя процессора нормализуется в слаг страницы technical.city
   («i5-8250U» -> «Core-i5-8250U», «ryzen 7 5800h» -> «Ryzen-7-5800H»).
2. Балл «Aggregate performance score» берётся со страницы и кэшируется
   в cpu_scores.json (вместе с переводом в шкалу локального алгоритма).
3. Если сайт недоступен — возвращается None, и вызывающий код
   автоматически использует старый алгоритм (app.rank.cpu_score).

Кэш: оперативная память + файл, чтобы не ходить на сайт за каждым CPU.
"""

import json
import os
import re
import time

import requests

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(APP_DIR, "cpu_scores.json")
BASE_URL = "https://technical.city/en/cpu/"
TIMEOUT = 6

# перевод балла technical.city (% от лидера) в шкалу локального алгоритма:
# калибровка по трём точкам (i5-8250U=3.6%, Ryzen 5 7500F=15.48%,
# Ryzen 7 9800X3D=23.33%)
_PCT_A = 558.0
_PCT_B = 0.328

_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}

# «3.60» в фиолетовом блоке сводного балла
_SCORE_SPAN_RE = re.compile(
    r"color:\s*#a42bc6[^>]*>\s*([\d.]+)\s*</div>", re.IGNORECASE)
# запасной вариант: первая точка на графике data_cpu['...'] = [{x:3.6,...
_DATA_CPU_RE = re.compile(
    r"data_cpu\[[^\]]*\]\s*=\s*\[\{x:([\d.]+)", re.IGNORECASE)

_INTEL_RE = re.compile(r"\b(?:core\s*)?(i[3579])[-\s]*(\d{3,5}[a-z]{0,2}\d?)\b",
                       re.IGNORECASE)
_ULTRA_RE = re.compile(r"\b(?:core\s*)?ultra\s*([579])[-\s]*(\d{3}[a-z]{0,2})\b",
                       re.IGNORECASE)
_RYZEN_RE = re.compile(r"\bryzen\s*([3579])[-\s]*(\d{4}[a-z]{0,2})\b",
                       re.IGNORECASE)
_APPLE_RE = re.compile(r"\b(?:apple\s*)?m([1-4])\b(?:\s*(pro|max))?",
                       re.IGNORECASE)


def pct_to_local(pct: float) -> int:
    """Перевести % от лидера в баллы локального алгоритма."""
    return int(_PCT_A * (max(pct, 0.05) ** _PCT_B))


def normalize_cpu_name(cpu: str) -> str | None:
    """Имя CPU -> слаг страницы technical.city (None — не поддерживается)."""
    cpu = (cpu or "").strip()
    if not cpu:
        return None
    m = _INTEL_RE.search(cpu)
    if m:
        return f"Core-{m.group(1).upper()}-{m.group(2).upper()}"
    m = _ULTRA_RE.search(cpu)
    if m:
        return f"Core-Ultra-{m.group(1)}-{m.group(2).upper()}"
    m = _RYZEN_RE.search(cpu)
    if m:
        return f"Ryzen-{m.group(1)}-{m.group(2).upper()}"
    m = _APPLE_RE.search(cpu)
    if m:
        slug = f"Apple-M{m.group(1)}"
        if m.group(2):
            slug += f"-{m.group(2).capitalize()}"
        return slug
    return None  # Pentium/Celeron/Atom и прочее — локальный алгоритм


class CpuDb:
    """Кэширующая база баллов процессоров."""

    def __init__(self):
        self.cache: dict[str, float] = {}
        self.site_down_until = 0.0
        self._load()

    # ------------------------------------------------------------------ кэш

    def _load(self):
        try:
            with open(CACHE_PATH, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self.cache = {k: float(v) for k, v in data.items()
                              if isinstance(v, (int, float))}
        except (OSError, json.JSONDecodeError, ValueError):
            self.cache = {}

    def _save(self):
        try:
            with open(CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=1)
            os.chmod(CACHE_PATH, 0o600)
        except OSError:
            pass

    # ------------------------------------------------------------- запросы

    def fetch_pct(self, slug: str) -> float | None:
        """Балл (% от лидера) со страницы technical.city."""
        if time.time() < self.site_down_until:
            return None
        try:
            resp = requests.get(BASE_URL + slug, headers=_HEADERS,
                                timeout=TIMEOUT)
        except requests.RequestException:
            self.site_down_until = time.time() + 600
            return None
        if resp.status_code == 404:
            return None  # такой модели нет на сайте — не считаем «сайт лёг»
        if resp.status_code != 200:
            self.site_down_until = time.time() + 600
            return None
        m = _SCORE_SPAN_RE.search(resp.text) or _DATA_CPU_RE.search(resp.text)
        if not m:
            return None
        try:
            pct = float(m.group(1))
        except ValueError:
            return None
        if pct <= 0:
            return None
        return pct

    def lookup(self, cpu: str) -> int | None:
        """Балл в локальной шкале. None — сайт недоступен/CPU не найден."""
        slug = normalize_cpu_name(cpu)
        if not slug:
            return None
        pct = self.cache.get(slug)
        if pct is None:
            pct = self.fetch_pct(slug)
            if pct is None:
                return None
            self.cache[slug] = pct
            self._save()
        return pct_to_local(pct)

    def prefetch(self, cpus: list[str], max_fetch: int = 12):
        """Заранее заполнить кэш для списка CPU (не больше max_fetch)."""
        done = 0
        for cpu in cpus:
            slug = normalize_cpu_name(cpu or "")
            if not slug or slug in self.cache:
                continue
            if time.time() < self.site_down_until:
                return
            pct = self.fetch_pct(slug)
            if pct is None:
                if time.time() < self.site_down_until:
                    return  # сайт недоступен — не долбим дальше
                continue   # такой страницы нет — пробуем следующий
            self.cache[slug] = pct
            done += 1
            if done >= max_fetch:
                break
        if done:
            self._save()


_cpu_db = CpuDb()


def lookup(cpu: str) -> int | None:
    """Быстрый доступ к общей базе."""
    return _cpu_db.lookup(cpu)


def prefetch(cpus: list[str], max_fetch: int = 12):
    """Прогреть кэш для списка CPU."""
    _cpu_db.prefetch(cpus, max_fetch)
