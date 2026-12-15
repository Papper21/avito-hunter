"""Оценка «мощности» ноутбука для умной сортировки.

cpu_score:   примерная производительность процессора (условные баллы).
screen_score: качество матрицы (IPS/OLED/TN) + яркость в нитах.

Используется как дополнительный критерий при равной выгоде:
выше ставится ноут с процессором мощнее, затем — с лучшим экраном.
"""

import re

_INTEL = re.compile(r"\bi([3579])[-\s]*(\d{3,5})", re.IGNORECASE)   # i7-1165G7
_AMD = re.compile(r"\bryzen\s*([3579])[-\s]*(\d{4})", re.IGNORECASE)  # Ryzen 5 4500U
_ULTRA = re.compile(r"\bultra\s*([579])[-\s]*(\d{3})", re.IGNORECASE)  # Ultra 7-155H
_APPLE = re.compile(r"\bm([1-4])\b\s*(pro|max)?", re.IGNORECASE)      # M1 Pro
_BARE_INTEL = re.compile(r"\b(?:core\s*)?i([3579])\b(?!-?\s*\d)", re.IGNORECASE)
_PENTIUM = re.compile(r"\bpentium\b", re.IGNORECASE)
_CELERON = re.compile(r"\bceleron\b", re.IGNORECASE)
_ATOM = re.compile(r"\batom\b", re.IGNORECASE)

_TIER = {"3": 30, "5": 50, "7": 70, "9": 90}
_APPLE_BASE = {1: 1150, 2: 1300, 3: 1450, 4: 1600}

_MATRIX_SCORE = {
    "oled": 300, "amoled": 300, "miniled": 250,
    "ips": 150, "pls": 120, "igzo": 120,
    "va": 40, "tn": 0,
}


def cpu_score(specs: dict) -> int | None:
    """Примерные баллы процессора. None — процессор не распознан."""
    cpu = (specs or {}).get("cpu") or ""
    if not cpu:
        return None

    m = _APPLE.search(cpu)
    if m:
        chip = int(m.group(1))
        mod = (m.group(2) or "").lower()
        score = _APPLE_BASE[chip]
        if mod == "max":
            score += 150
        elif mod == "pro":
            score += 100
        return score

    m = _INTEL.search(cpu)
    if m:
        tier, num = m.group(1), m.group(2)
        # i5-8250U -> 8, i5-1035G1 -> 10, i7-1165G7 -> 11, i5-12500H -> 12
        gen = int(num[:2]) if num[0] == "1" else int(num[0])
        return gen * 100 + _TIER.get(tier, 50)

    m = _AMD.search(cpu)
    if m:
        tier, num = m.group(1), m.group(2)
        # Ryzen 5000 ~ Intel 11-го поколения -> (серия + 6) * 100
        series = int(num) // 1000
        return (series + 6) * 100 + _TIER.get(tier, 50)

    m = _ULTRA.search(cpu)
    if m:
        tier, num = m.group(1), m.group(2)
        gen = 1 if num.startswith("1") else 2  # 155H -> gen1, 255H -> gen2
        return (11 + gen) * 100 + _TIER.get(tier, 50)

    m = _BARE_INTEL.search(cpu)
    if m:
        return 700 + _TIER.get(m.group(1), 50)  # «core i7» без поколения

    if _PENTIUM.search(cpu):
        return 250
    if _CELERON.search(cpu):
        return 180
    if _ATOM.search(cpu):
        return 120
    return None


def screen_score(specs: dict) -> int | None:
    """Качество экрана: матрица + яркость. None — данных нет."""
    s = specs or {}
    matrix = s.get("matrix")
    brightness = s.get("brightness")
    if not matrix and not isinstance(brightness, (int, float)):
        return None
    score = 0
    if matrix:
        score += _MATRIX_SCORE.get(str(matrix).lower(), 100)
    if isinstance(brightness, (int, float)):
        score += min(int(brightness), 600) / 10  # 400 нит -> +40
    return int(score)


# ---------------------------------------------------------------- GPU (фолбэк)

_NV_GPU_RE = re.compile(r"\b(rtx|gtx)\s*(\d{4})\b(?:\s*(ti|super))?", re.IGNORECASE)
_MX_GPU_RE = re.compile(r"\bmx\s*(\d{3})\b", re.IGNORECASE)
_RADEON_M_RE = re.compile(r"\bradeon\s*(\d{3})\s*m\b", re.IGNORECASE)
_RADEON_RX_RE = re.compile(r"\bradeon\s*rx\s*(\d{4})", re.IGNORECASE)
_ARC_GPU_RE = re.compile(r"\barc\s*([a-z]?\d{3})\b", re.IGNORECASE)

# базовые баллы семейств NVIDIA (по серии номера: 50xx, 40xx, 30xx...)
_NV_SERIES_BASE = {50: 1900, 40: 1740, 30: 1500, 20: 1380, 16: 1390, 10: 1050}


def gpu_score(specs: dict) -> int | None:
    """Локальная оценка видеокарты (фолбэк, если technical.city недоступен)."""
    g = (specs or {}).get("gpu") or ""
    if not g:
        return None
    low = g.lower()
    m = _NV_GPU_RE.search(g)
    if m:
        num = int(m.group(2))
        series = num // 100
        base = _NV_SERIES_BASE.get(series, 1200)
        offset = (num % 100 - 50) * 14  # 50->0, 60->+140, 70->+280...
        score = base + max(-100, offset)
        if (m.group(3) or "").lower() in ("ti", "super"):
            score += 60
        return score
    m = _MX_GPU_RE.search(g)
    if m:
        return 950 + (int(m.group(1)) - 350) * 14 // 10
    m = _RADEON_M_RE.search(g)
    if m:
        return 1100 + (int(m.group(1)) - 600) * 4 // 5
    m = _RADEON_RX_RE.search(g)
    if m:
        n = int(m.group(1))
        return 1000 + (n // 1000 - 5) * 200 + (n % 1000 // 100) * 40
    if _ARC_GPU_RE.search(g):
        return 1270
    if "iris xe" in low:
        return 1150
    if "iris" in low:
        return 900
    if "uhd" in low:
        return 500
    if "hd graphics" in low:
        return 350
    if "radeon" in low or "vega" in low:
        return 800
    return None
