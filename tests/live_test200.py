#!/usr/bin/env python3
"""Расширенный живой прогон: 200 запросов к Авито (разные бренды/серии/города).

Каждый запрос — 1 страница. Между запросами паузы, при разовой блокировке
клиент сам ждёт и повторяет. Результаты пишутся в лог.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.avito import AvitoClient, AvitoError
from app.deals import analyze_market, model_key
from app.specs import extract_specs

BASE_QUERIES = [
    # Lenovo
    "lenovo thinkpad t480", "lenovo thinkpad t14", "lenovo thinkpad x1 carbon",
    "lenovo thinkpad x220", "lenovo thinkpad l14", "lenovo thinkpad e14",
    "lenovo thinkpad p14s", "lenovo thinkpad t490", "lenovo thinkpad x280",
    "lenovo thinkpad t460", "lenovo ideapad 3", "lenovo ideapad 5",
    "lenovo legion 5", "lenovo yoga 7", "lenovo thinkbook 14",
    "lenovo thinkpad x13",
    # HP
    "hp elitebook 840 g5", "hp elitebook 840 g8", "hp probook 450 g8",
    "hp probook 440 g7", "hp pavilion 15", "hp victus 16", "hp omen 16",
    "hp zbook", "hp envy x360", "hp elitebook 850",
    # Dell
    "dell latitude 7490", "dell latitude 5490", "dell xps 13",
    "dell inspiron 15", "dell precision 5540", "dell vostro 3500",
    "dell latitude 5520",
    # ASUS
    "asus vivobook 15", "asus vivobook 16x", "asus zenbook 14",
    "asus rog strix g15", "asus tuf gaming f15", "asus expertbook",
    # MSI
    "msi gf63 thin", "msi katana gf66", "msi modern 14", "msi prestige 14",
    # Acer
    "acer nitro 5", "acer aspire 5", "acer swift 3", "acer predator helios",
    "acer extensa 15",
    # Gigabyte / Aorus / Alienware
    "gigabyte g5", "aorus 15", "alienware m16", "alienware x14",
    # Apple
    "macbook air m1", "macbook air m2", "macbook pro 13",
    "macbook pro 14 m3", "macbook pro 16",
    # Honor / Huawei / Samsung
    "honor magicbook x14", "honor magicbook 15",
    "huawei matebook d14", "huawei matebook 14",
    "samsung galaxy book", "samsung galaxy book3",
]

CITIES = ["Москва", "Санкт-Петербург", "Казань", "Екатеринбург", "Новосибирск"]


def build_queries(total: int = 200):
    """Разворачивает базовые запросы по городам до нужного числа."""
    out = []
    for city in CITIES:
        for q in BASE_QUERIES:
            out.append((q, city))
    # добиваем до ровно total, циклируя по первым запросам
    i = 0
    while len(out) < total:
        out.append((BASE_QUERIES[i % len(BASE_QUERIES)], "Москва"))
        i += 1
    return out[:total]


def main():
    queries = build_queries(200)
    client = AvitoClient(min_delay=2.0, max_delay=3.5)
    cookies_path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "session_cookies.json")
    if os.path.exists(cookies_path):
        client.load_cookies(cookies_path)

    ok, empty, errs = 0, 0, []
    t_start = time.time()
    for i, (query, city) in enumerate(queries, 1):
        t0 = time.time()
        try:
            items = client.search(query=query, city=city, pages=1)
            if not items:
                empty += 1
                print(f"[{i}/{len(queries)}] {query[:34]:36} {city:18} -> ПУСТО "
                      f"({time.time()-t0:.0f}с)", flush=True)
                continue
            for l in items:
                l.specs = extract_specs(l.title, l.description)
                l.model_key = model_key(l.title)
            analyze_market(items)
            with_cpu = sum(1 for l in items if l.specs.get("cpu"))
            print(f"[{i}/{len(queries)}] {query[:34]:36} {city:18} -> "
                  f"{len(items):3} об., CPU у {with_cpu} "
                  f"({time.time()-t0:.0f}с)", flush=True)
            ok += 1
        except AvitoError as exc:
            errs.append((query, city, str(exc)[:60]))
            print(f"[{i}/{len(queries)}] {query[:34]:36} {city:18} -> ОШИБКА: "
                  f"{str(exc)[:60]}", flush=True)
        except Exception as exc:  # noqa: BLE001
            errs.append((query, city, f"КРАХ: {exc}"))
            print(f"[{i}/{len(queries)}] {query[:34]:36} {city:18} -> КРАХ: {exc}",
                  flush=True)
        time.sleep(2.0)

    print()
    print(f"ИТОГ: успешно {ok}, пусто {empty}, ошибок {len(errs)} "
          f"из {len(queries)} за {(time.time()-t_start)/60:.0f} мин")
    for q, c, e in errs[:20]:
        print(f"  • {q} ({c}): {e}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
