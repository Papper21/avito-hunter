"""База мощностей видеокарт с technical.city + автофолбэк.

Аналогично app.cpudb: тянем «Aggregate performance score» со страницы
technical.city/en/gpu/<Название>, кэшируем в gpu_scores.json.
Если сайт недоступен — возвращаем None, и используется локальный
алгоритм app.rank.gpu_score.
"""

import json
import os
import re
import time

import requests

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_PATH = os.path.join(APP_DIR, "gpu_scores.json")
BASE_URL = "https://technical.city/en/gpu/"
TIMEOUT = 6

# та же калибровка шкалы, что и для процессоров
_PCT_A = 558.0
_PCT_B = 0.328

_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/131.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
}

_SCORE_SPAN_RE = re.compile(
    r"color:\s*#a42bc6[^>]*>\s*([\d.]+)\s*</div>", re.IGNORECASE)
_DATA_GPU_RE = re.compile(
    r"data_gpu\[[^\]]*\]\s*=\s*\[\{x:([\d.]+)", re.IGNORECASE)

_NV_RE = re.compile(r"\b(rtx|gtx)\s*(\d{4})\b(?:\s*(ti|super))?", re.IGNORECASE)
_MX_RE = re.compile(r"\bmx\s*(\d{3})\b", re.IGNORECASE)
_RADEON_M_RE = re.compile(r"\bradeon\s*(\d{3})\s*m\b", re.IGNORECASE)
_ARC_RE = re.compile(r"\barc\s*([a-z]?\d{3})\b", re.IGNORECASE)


def pct_to_local(pct: float) -> int:
    """Перевести % от лидера в баллы локальной шкалы."""
    return int(_PCT_A * (max(pct, 0.05) ** _PCT_B))


def normalize_gpu_name(gpu: str) -> str | None:
    """Название GPU -> слаг страницы technical.city (ноутбучные версии)."""
    gpu = (gpu or "").strip()
    if not gpu:
        return None
    m = _NV_RE.search(gpu)
    if m:
        kind = m.group(1).upper()
        num = m.group(2)
        suffix = ""
        if m.group(3):
            suffix = "-" + m.group(3).capitalize()  # Ti / Super
        return f"GeForce-{kind}-{num}{suffix}-mobile"
    m = _MX_RE.search(gpu)
    if m:
        return f"GeForce-MX{m.group(1)}"
    m = _RADEON_M_RE.search(gpu)
    if m:
        return f"Radeon-{m.group(1)}M"
    m = _ARC_RE.search(gpu)
    if m:
        return f"Arc-{m.group(1).upper()}M"
    low = gpu.lower()
    if "iris xe" in low:
        return "Iris-Xe-Graphics-G7"
    if "uhd" in low:
        m = re.search(r"(\d{3})", low)
        if m:
            return f"UHD-Graphics-{m.group(1)}"
    return None


class GpuDb:
    """Кэширующая база баллов видеокарт."""

    def __init__(self):
        self.cache: dict[str, float] = {}
        self.site_down_until = 0.0
        self._load()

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

    def fetch_pct(self, slug: str) -> float | None:
        """Балл (% от лидера). None — нет на сайте или сайт недоступен."""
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
        m = _SCORE_SPAN_RE.search(resp.text) or _DATA_GPU_RE.search(resp.text)
        if not m:
            return None
        try:
            pct = float(m.group(1))
        except ValueError:
            return None
        return pct if pct > 0 else None

    def lookup(self, gpu: str) -> int | None:
        slug = normalize_gpu_name(gpu)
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

    def prefetch(self, gpus: list[str], max_fetch: int = 8):
        done = 0
        for gpu in gpus:
            slug = normalize_gpu_name(gpu or "")
            if not slug or slug in self.cache:
                continue
            if time.time() < self.site_down_until:
                break
            pct = self.fetch_pct(slug)
            if pct is None:
                if time.time() < self.site_down_until:
                    break  # сайт лёг — прекращаем
                continue   # такой страницы нет — пробуем следующий
            self.cache[slug] = pct
            done += 1
            if done >= max_fetch:
                break
        if done:
            self._save()


_gpu_db = GpuDb()


def lookup(gpu: str) -> int | None:
    return _gpu_db.lookup(gpu)


def prefetch(gpus: list[str], max_fetch: int = 8):
    _gpu_db.prefetch(gpus, max_fetch)
