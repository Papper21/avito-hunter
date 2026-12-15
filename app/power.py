"""Единая точка оценки мощности железа (CPU и GPU).

Сначала пробуем базы technical.city (app.cpudb, app.gpudb), при
недоступности сайта автоматически используются локальные алгоритмы
(app.rank.cpu_score, app.rank.gpu_score).
"""

from . import cpudb
from . import gpudb
from . import rank


def cpu_power(specs: dict) -> int:
    """Баллы мощности CPU. Всегда возвращает число (0 — нет данных)."""
    cpu = (specs or {}).get("cpu") or ""
    value = cpudb.lookup(cpu)
    if value is not None:
        return value
    return rank.cpu_score(specs) or 0


def gpu_power(specs: dict) -> int:
    """Баллы мощности видеокарты. 0 — нет данных."""
    gpu = (specs or {}).get("gpu") or ""
    value = gpudb.lookup(gpu)
    if value is not None:
        return value
    return rank.gpu_score(specs) or 0


def prefetch_for_listings(listings) -> None:
    """Прогреть кэш CPU- и GPU-баллов по объявлениям (в фоне поиска)."""
    cpus = []
    gpus = []
    for l in listings:
        specs = l.specs or {}
        if specs.get("cpu"):
            cpus.append(specs["cpu"])
        if specs.get("gpu"):
            gpus.append(specs["gpu"])
    cpudb.prefetch(cpus)
    gpudb.prefetch(gpus)
