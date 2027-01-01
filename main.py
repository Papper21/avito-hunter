#!/usr/bin/env python3
"""Avito Hunter — поиск выгодных ноутбуков на Авито.

Запуск графического интерфейса:
    python main.py

Режим командной строки (для отладки/серверов):
    python main.py --cli "lenovo thinkpad" --city Москва --pages 3 --pmin 5000 --pmax 60000
"""

import argparse
import os
import sys

from app.avito import AvitoClient, AvitoError
from app.deals import analyze_market, model_key, top_deals
from app.specs import extract_specs


def _fmt(p) -> str:
    return f"{p:,}".replace(",", " ")


def run_cli(args) -> int:
    client = AvitoClient(min_delay=1.0, max_delay=2.0)

    # куки сессии Авито (обход блокировки) — если файл есть
    cookies_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "session_cookies.json")
    if os.path.exists(cookies_path):
        n = client.load_cookies(cookies_path)
        if n:
            print(f"Куки сессии Авито загружены ({n} шт.)")

    def progress(msg, done, total):
        print(f"\r[{done or 0}/{total or '?'}] {msg:<60}", end="", flush=True)

    print(f"Город: {args.city} | Запрос: {args.cli or '(все ноутбуки)'}")
    try:
        listings = client.search(
            query=args.cli or "",
            city=args.city,
            price_min=args.pmin,
            price_max=args.pmax,
            pages=args.pages,
            private_only=args.private,
            progress=progress,
        )
    except AvitoError as exc:
        print(f"\nОШИБКА: {exc}")
        return 1
    print()

    for l in listings:
        l.specs = extract_specs(l.title, l.description)
        l.model_key = model_key(l.title)
    stats = analyze_market(listings)

    print(f"Найдено объявлений: {stats['total']}")
    print(f"Медианная цена: {_fmt(stats['global_median'])} ₽ | "
          f"Средняя: {_fmt(stats['avg_price'])} ₽ | "
          f"Разброс: {_fmt(stats['min_price'])}–{_fmt(stats['max_price'])} ₽")
    print()

    deals = top_deals(listings)
    print(f"=== ТОП ВЫГОДНЫХ ({len(deals)}) ===")
    for l in deals[:args.top]:
        print(f"  {l.deviation:+.1f}% | {_fmt(l.price)} ₽ (рынок {_fmt(l.market_price)} ₽, "
              f"{l.group_count} об.) | {l.title[:65]}")
        print(f"       {l.url}")
    print()

    print("=== ВСЕ ОБЪЯВЛЕНИЯ (по цене) ===")
    for l in sorted(listings, key=lambda x: x.price)[:args.show]:
        print(f"  {_fmt(l.price):>9} ₽ | {l.deviation:+5.1f}% | "
              f"{l.specs_text():<45} | {l.title[:55]}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Avito Hunter")
    parser.add_argument("--cli", metavar="ЗАПРОС",
                        help="режим командной строки, запрос например "
                             "'lenovo thinkpad t480'")
    parser.add_argument("--city", default="Москва",
                        help="город или несколько через запятую "
                             "(по умолчанию Москва)")
    parser.add_argument("--pages", type=int, default=3, help="страниц поиска (1-30)")
    parser.add_argument("--pmin", type=int, default=None, help="минимальная цена")
    parser.add_argument("--pmax", type=int, default=None, help="максимальная цена")
    parser.add_argument("--private", action="store_true", help="только частные продавцы")
    parser.add_argument("--top", type=int, default=10, help="сколько выгодных показать")
    parser.add_argument("--show", type=int, default=20, help="сколько всего показать")
    args = parser.parse_args()

    if args.cli:
        sys.exit(run_cli(args))

    from app.gui import run
    run()


if __name__ == "__main__":
    main()
