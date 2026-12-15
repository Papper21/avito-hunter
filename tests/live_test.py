#!/usr/bin/env python3
"""Живой прогон программы: много разных запросов к Авито (1 страница на запрос)."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.avito import AvitoClient, AvitoError
from app.deals import analyze_market, model_key
from app.specs import extract_specs

QUERIES = [
    # Lenovo
    ("lenovo thinkpad t480", "Москва"),
    ("lenovo thinkpad t14", "Москва"),
    ("lenovo thinkpad x1 carbon gen 9", "Москва"),
    ("lenovo thinkpad x220", "Москва"),
    ("lenovo thinkpad l14", "Казань"),
    ("lenovo thinkpad e14", "Москва"),
    ("lenovo thinkpad p14s", "Москва"),
    ("lenovo ideapad 3", "Москва"),
    ("lenovo legion 5", "Москва"),
    ("lenovo yoga 7", "Москва"),
    ("lenovo thinkbook 14", "Москва"),
    # HP
    ("hp elitebook 840 g5", "Москва"),
    ("hp probook 450 g8", "Москва"),
    ("hp pavilion 15", "Москва"),
    ("hp victus 16", "Москва"),
    ("hp omen 16", "Москва"),
    ("hp zbook", "Москва"),
    ("hp envy x360", "Москва"),
    # Dell
    ("dell latitude 7490", "Москва"),
    ("dell xps 13", "Москва"),
    ("dell inspiron 15", "Москва"),
    ("dell precision 5540", "Москва"),
    ("dell vostro 3500", "Москва"),
    # ASUS
    ("asus vivobook 15", "Москва"),
    ("asus zenbook 14", "Москва"),
    ("asus rog strix g15", "Москва"),
    ("asus tuf gaming f15", "Москва"),
    # MSI / Acer / Gigabyte / Aorus / Alienware
    ("msi gf63 thin", "Москва"),
    ("msi katana gf66", "Москва"),
    ("msi modern 14", "Москва"),
    ("acer nitro 5", "Москва"),
    ("acer aspire 5", "Москва"),
    ("acer swift 3", "Москва"),
    ("acer predator helios", "Москва"),
    ("gigabyte g5", "Москва"),
    ("aorus 15", "Москва"),
    ("alienware m16", "Москва"),
    ("alienware x14", "Москва"),
    # Apple / Honor / Huawei / Samsung
    ("macbook air m1", "Москва"),
    ("macbook pro 14 m3", "Москва"),
    ("honor magicbook x14", "Москва"),
    ("huawei matebook d14", "Москва"),
    ("samsung galaxy book", "Москва"),
    # прочие города и поколения
    ("lenovo thinkpad t480", "Санкт-Петербург"),
    ("lenovo thinkpad t480", "Екатеринбург"),
    ("hp elitebook 840 g6", "Москва"),
    ("hp elitebook 840 g7", "Москва"),
    ("asus vivobook 16x", "Москва"),
]

def main():
    client = AvitoClient(min_delay=2.0, max_delay=3.5)
    cookies_path = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "session_cookies.json")
    if os.path.exists(cookies_path):
        client.load_cookies(cookies_path)

    ok, errs = 0, []
    for i, (query, city) in enumerate(QUERIES, 1):
        t0 = time.time()
        try:
            items = client.search(query=query, city=city, pages=1)
            if not items:
                errs.append((query, city, "0 объявлений"))
                print(f"[{i}/{len(QUERIES)}] {query:35} {city:18} -> ПУСТО")
                continue
            for l in items:
                l.specs = extract_specs(l.title, l.description)
                l.model_key = model_key(l.title)
            stats = analyze_market(items)
            with_specs = sum(1 for l in items if l.specs)
            with_cpu = sum(1 for l in items if l.specs.get("cpu"))
            print(f"[{i}/{len(QUERIES)}] {query:35} {city:18} -> "
                  f"{len(items):3} об., характеристики у {with_specs}, "
                  f"CPU у {with_cpu}, медиана {stats['global_median']} ₽, "
                  f"{time.time()-t0:.0f}с")
            ok += 1
        except AvitoError as exc:
            errs.append((query, city, str(exc)[:80]))
            print(f"[{i}/{len(QUERIES)}] {query:35} {city:18} -> ОШИБКА: {str(exc)[:70]}")
        except Exception as exc:  # noqa: BLE001
            errs.append((query, city, f"ИСКЛЮЧЕНИЕ: {exc}"))
            print(f"[{i}/{len(QUERIES)}] {query:35} {city:18} -> КРАХ: {exc}")
        time.sleep(2.5)

    print()
    print(f"УСПЕШНО: {ok} из {len(QUERIES)}")
    if errs:
        print("ПРОБЛЕМЫ:")
        for q, c, e in errs:
            print(f"  • {q} ({c}): {e}")
    return 1 if errs else 0

if __name__ == "__main__":
    sys.exit(main())
