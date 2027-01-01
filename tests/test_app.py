#!/usr/bin/env python3
"""Автотесты Avito Hunter (запуск: .venv/bin/python tests/test_app.py).

Секции: specs, rank, deals, suggest, cities, avito (парсинг),
cpudb/power, модели. Более 280 проверок.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.avito import (AvitoBlockedError, AvitoCaptchaError, AvitoClient,
                       AvitoError, AvitoIpBlockError, HEADERS,
                       browser_mode_no_browser_message,
                       launch_playwright_chromium)
from app import browsers as browser_registry
from app.browsers import BrowserInfo
from app.parts import filter_laptop_listings, is_part_listing, part_reason
from app.cities import resolve_slug
from app.deals import (analyze_market, find_model_token, model_key,
                       top_deals)
from app.models import Listing
from app.rank import cpu_score, gpu_score, screen_score
from app.specs import (apply_item_details, extract_gpu_from, extract_specs,
                       latinize)
from app.suggest import alternatives

PASS = 0
FAIL = 0
FAILED = []


def check(name, got, expected):
    global PASS, FAIL
    if got == expected:
        PASS += 1
    else:
        FAIL += 1
        FAILED.append(name)
        print(f"  FAIL {name}: got={got!r}, ожидалось={expected!r}")


def check_true(name, cond):
    check(name, cond, True)


def mk(title, price, desc=""):
    l = Listing(id=1, title=title, url="u", price=price, old_price=None,
                discount_percent=None, description=desc, images=["x"],
                location="М", address="", date_text="", seller_name="s",
                seller_rating=None, seller_reviews=None, is_company=False)
    l.specs = extract_specs(title, desc)
    l.model_key = model_key(title)
    return l


# ================================================================ SPECS

print("== SPECS: диагональ ==")
check("14 дюймов", extract_specs("T480", "экран 14 дюймов")["diagonal"], 14.0)
check('14.1"', extract_specs("T480", '14.1"')["diagonal"], 14.1)
check("голая 15.6", extract_specs("Ноут", "продам 15.6")["diagonal"], 15.6)
check("13.3", extract_specs("X390", "13.3 fhd")["diagonal"], 13.3)
check("17.3", extract_specs("Legion", "экран 17.3")["diagonal"], 17.3)
check("запятая 15,6", extract_specs("Ноут", "15,6 дюйма")["diagonal"], 15.6)
check("12.5", extract_specs("X220", '12.5"')["diagonal"], 12.5)
check("нет диагонали", extract_specs("Ноут", "продам").get("diagonal"), None)
check("не путать с ценой", extract_specs("Ноут", "цена 15.6 тыс").get("diagonal"), None)
check("не путать с весом", extract_specs("Ноут", "вес 15.6 кг").get("diagonal"), None)
check("не путать с ГБ", extract_specs("Ноут", "15.6 gb").get("diagonal"), None)
check("14'' два апострофа", extract_specs("Ноут", "14''")["diagonal"], 14.0)
check("16-дюймовый экран",
      extract_specs("Ноут", "16-дюймовый экран")["diagonal"], 16.0)
check("16.0-дюймовый дисплей",
      extract_specs("Ноут", "16.0-дюймовый дисплей")["diagonal"], 16.0)
check("16 дюймовый экран",
      extract_specs("Ноут", "16 дюймовый экран")["diagonal"], 16.0)
check("16-ти дюймовый ноутбук",
      extract_specs("Ноут", "16-ти дюймовый ноутбук")["diagonal"], 16.0)
check("16 — дюймовый", extract_specs("Ноут", "16 — дюймовый")["diagonal"], 16.0)
check("16 д.", extract_specs("Ноут", "экран 16 д.")["diagonal"], 16.0)
check("16-inch", extract_specs("Laptop", "16-inch display")["diagonal"], 16.0)
check("16 inches", extract_specs("Laptop", "16 inches")["diagonal"], 16.0)
check("16 in", extract_specs("Laptop", "display 16 in")["diagonal"], 16.0)
check("16.0″", extract_specs("Ноут", "16.0″")["diagonal"], 16.0)
check("16’", extract_specs("Ноут", "экран 16’")["diagonal"], 16.0)
check("диагональ экрана: 16",
      extract_specs("Ноут", "Диагональ экрана: 16")["diagonal"], 16.0)
check("размер экрана 16.0\"",
      extract_specs("Ноут", "Размер экрана: 16.0\"")["diagonal"], 16.0)
check("шестнадцатидюймовый",
      extract_specs("Ноут", "Шестнадцатидюймовый экран")["diagonal"], 16.0)
check("экран 16:10 не диагональ",
      extract_specs("Ноут", "экран 16:10").get("diagonal"), None)
check("экран 16:9 FHD не диагональ",
      extract_specs("Ноут", "экран 16:9 FHD IPS").get("diagonal"), None)
check("экран 16:10 IPS не диагональ",
      extract_specs("Ноут", "экран 16:10 IPS 120 Гц").get("diagonal"), None)
check("экран 16x10 IPS не диагональ",
      extract_specs("Ноут", "экран 16x10 IPS").get("diagonal"), None)
check("экран 16.0\" в заголовке",
      extract_specs('Ноутбук 16.0" IPS i5', "").get("diagonal"), 16.0)
check("первое неверное 6, потом 16",
      extract_specs("Ноут", "динамик 6 дюймов, экран 16 дюймов")["diagonal"],
      16.0)
check("html &quot;", extract_specs("Ноут", "экран 16&quot;").get("diagonal"), 16.0)
check("html &nbsp;", extract_specs("Ноут", "16&nbsp;дюймов").get("diagonal"), 16.0)
check("полноширинная кавычка ＂",
      extract_specs("Ноут", "16＂").get("diagonal"), 16.0)
check("кавычка ״", extract_specs("Ноут", "16״").get("diagonal"), 16.0)
check("два штриха ′′", extract_specs("Ноут", "16′′").get("diagonal"), 16.0)
check("кавычки в скобках", extract_specs("Ноут", 'экран (16")').get("diagonal"),
      16.0)
check("16 (дюймов)", extract_specs("Ноут", "экран 16 (дюймов)").get("diagonal"),
      16.0)
check("16in", extract_specs("Laptop", "display 16in").get("diagonal"), 16.0)
check("16 дюйм.", extract_specs("Ноут", "16 дюйм.").get("diagonal"), 16.0)
check("sixteen-inch", extract_specs("Laptop", "sixteen-inch display").get("diagonal"),
      16.0)
check("16дюймовый", extract_specs("Ноут", "16дюймовый экран").get("diagonal"),
      16.0)
# все популярные диагонали во всех вариантах записи
for _raw, _expected in (
        ("10.1", 10.1), ("11.6", 11.6), ("12.0", 12.0), ("12.5", 12.5),
        ("13.3", 13.3), ("13.4", 13.4), ("13.5", 13.5), ("14", 14.0),
        ("14.1", 14.1), ("14.2", 14.2), ("14.5", 14.5), ("15.4", 15.4),
        ("15.6", 15.6), ("16", 16.0), ("16.0", 16.0), ("16.1", 16.1),
        ("16.2", 16.2), ("17.3", 17.3), ("18.0", 18.0)):
    for _fmt in ('{}"', "{}″", "{}”", "{} дюймов", "{} дюймовый экран",
                 "{}-дюймовый экран", "экран {}", "дисплей: {}", "{} inch",
                 "{} д."):
        check(f"диагональ {_raw} [{_fmt}]",
              extract_specs("Ноут", _fmt.format(_raw)).get("diagonal"),
              _expected)

print("== SPECS: RAM/SSD ==")
check("8/256", extract_specs("T480", "8/256")["ram"], 8)
check("8/256 ssd", extract_specs("T480", "8/256")["storage"], 256)
check("16gb", extract_specs("T480", "16gb")["ram"], 16)
check("озу 8", extract_specs("T480", "озу 8")["ram"], 8)
check("оперативка 16", extract_specs("Ноут", "оперативка 16")["ram"], 16)
check("8 гб озу", extract_specs("Ноут", "8 гб озу")["ram"], 8)
check("RAM 32gb", extract_specs("Ноут", "RAM 32gb")["ram"], 32)
check("ssd 512 без гб", extract_specs("Ноут", "ssd 512")["storage"], 512)
check("256 ssd", extract_specs("Ноут", "256 ssd")["storage"], 256)
check("1 tb", extract_specs("Ноут", "ssd 1tb")["storage"], 1024)
check("64gb emmc — не RAM", extract_specs("Ноут", "64gb emmc").get("ram"), None)
check("64gb emmc — SSD", extract_specs("Ноут", "64gb emmc")["storage"], 64)
check("6gb vram — не RAM", extract_specs("Ноут", "rtx 3060 6gb").get("ram"), None)
check("8/256 gb", extract_specs("Ноут", "8gb/256gb")["ram"], 8)
check("16/512 gb ssd", extract_specs("Ноут", "16gb/512gb")["storage"], 512)
check("озу 16гб", extract_specs("Ноут", "озу 16гб")["ram"], 16)
check("128 гб ssd", extract_specs("Ноут", "128 гб ssd")["storage"], 128)
check("2 tb", extract_specs("Ноут", "2tb")["storage"], 2048)

print("== SPECS: CPU ==")
check("i5-8250U", extract_specs("T480", "i5-8250U")["cpu"], "i5-8250U")
check("i7-1165G7", extract_specs("Ноут", "i7-1165g7")["cpu"], "i7-1165g7")
check("i5-1135G7", extract_specs("Ноут", "core i5-1135g7")["cpu"], "core i5-1135g7")
check("ryzen 7 5800h", extract_specs("Ноут", "ryzen 7 5800h")["cpu"], "ryzen 7 5800h")
check("ryzen обрезка", extract_specs("Ноут", "Ryzen 5 Pro — 4.40ггц")["cpu"], "Ryzen 5 Pro")
check("ultra 7 155h", extract_specs("Ноут", "ultra 7 155h")["cpu"], "ultra 7 155h")
check("m1", extract_specs("MacBook Air", "m1")["cpu"], "m1")
check("m3 pro", extract_specs("MacBook", "m3 pro")["cpu"], "m3 pro")
check("apple m1", extract_specs("MacBook", "apple m1")["cpu"], "apple m1")
check("m4 max", extract_specs("MacBook", "m4 max")["cpu"], "m4 max")
check("pentium", extract_specs("Ноут", "pentium n5000")["cpu"], "pentium n5000")
check("celeron", extract_specs("Ноут", "celeron n4020")["cpu"], "celeron n4020")
check("core i7 без номера", extract_specs("Ноут", "core i7")["cpu"], "core i7")
check("i3-1215U", extract_specs("Ноут", "i3-1215U")["cpu"], "i3-1215U")
check("нет CPU", extract_specs("Ноут", "продам").get("cpu"), None)

print("== SPECS: матрица и яркость ==")
check("ips", extract_specs("Ноут", "экран ips")["matrix"], "ips")
check("IPS верхний", extract_specs("Ноут", "IPS панель")["matrix"], "ips")
check("oled", extract_specs("Ноут", "oled 2.8k")["matrix"], "oled")
check("amoled", extract_specs("Ноут", "amoled")["matrix"], "amoled")
check("mini-led", extract_specs("Ноут", "mini-led экран")["matrix"], "miniled")
check("mini led через пробел", extract_specs("Ноут", "mini led")["matrix"], "miniled")
check("tn", extract_specs("Ноут", "матрица tn")["matrix"], "tn")
check("va", extract_specs("Ноут", "va панель")["matrix"], "va")
check("300 нит", extract_specs("Ноут", "яркость 300 нит")["brightness"], 300)
check("400nit слитно", extract_specs("Ноут", "400nit")["brightness"], 400)
check("500 nits", extract_specs("Ноут", "500 nits")["brightness"], 500)
check("кд/м2", extract_specs("Ноут", "350 кд/м2")["brightness"], 350)
check("нет яркости", extract_specs("Ноут", "продам").get("brightness"), None)
check("не 100 нит", extract_specs("Ноут", "60 нит").get("brightness"), None)

print("== SPECS: прочее ==")
check("разрешение", extract_specs("Ноут", "1920x1080")["resolution"], "1920x1080")
check("разрешение кириллицей", extract_specs("Ноут", "1920х1080")["resolution"], "1920x1080")
check("gpu rtx", extract_specs("Ноут", "rtx 3050")["gpu"], "rtx 3050")
check("gpu gtx", extract_specs("Ноут", "gtx 1650")["gpu"], "gtx 1650")
check("gen 2", extract_specs("T14", "gen 2")["gen"], 2)
check("gen6", extract_specs("X1", "gen6")["gen"], 6)
check("пустые specs", extract_specs("Ноут", ""), {})

# ================================================================ RANK

print("== RANK: cpu_score ==")
check("i5-8250U", cpu_score({"cpu": "i5-8250U"}), 850)
check("i7-8650U", cpu_score({"cpu": "i7-8650U"}), 870)
check("i7-1165G7", cpu_score({"cpu": "i7-1165G7"}), 1170)
check("i5-12500H", cpu_score({"cpu": "i5-12500H"}), 1250)
check("i3-1215U", cpu_score({"cpu": "i3-1215U"}), 1230)
check("i5-6200U", cpu_score({"cpu": "i5-6200U"}), 650)
check("i5-4300U", cpu_score({"cpu": "i5-4300U"}), 450)
check("ryzen 7 5800h", cpu_score({"cpu": "ryzen 7 5800h"}), 1170)
check("ryzen 5 4500u", cpu_score({"cpu": "ryzen 5 4500u"}), 1050)
check("ryzen 3 3200u", cpu_score({"cpu": "ryzen 3 3200u"}), 930)
check("ultra 7 155h", cpu_score({"cpu": "ultra 7 155h"}), 1270)
check("m1", cpu_score({"cpu": "m1"}), 1150)
check("m2 pro", cpu_score({"cpu": "m2 pro"}), 1400)
check("m3 pro", cpu_score({"cpu": "m3 pro"}), 1550)
check("m4 max", cpu_score({"cpu": "m4 max"}), 1750)
check("apple m1", cpu_score({"cpu": "apple m1"}), 1150)
check("pentium", cpu_score({"cpu": "pentium n5000"}), 250)
check("celeron", cpu_score({"cpu": "celeron n4020"}), 180)
check("atom", cpu_score({"cpu": "atom x5"}), 120)
check("core i7 без номера", cpu_score({"cpu": "core i7"}), 770)
check("не распознан", cpu_score({"cpu": None}), None)
check("пустой", cpu_score({}), None)
check_true("i7 8gen > i5 8gen", cpu_score({"cpu": "i7-8650U"}) > cpu_score({"cpu": "i5-8250U"}))
check_true("11gen > 8gen", cpu_score({"cpu": "i7-1165G7"}) > cpu_score({"cpu": "i7-8650U"}))
check_true("m3 pro > m1", cpu_score({"cpu": "m3 pro"}) > cpu_score({"cpu": "m1"}))
check_true("ultra > i7 11", cpu_score({"cpu": "ultra 7 155h"}) > cpu_score({"cpu": "i7-1165G7"}))
check_true("pentium < i3", cpu_score({"cpu": "pentium"}) < cpu_score({"cpu": "i3-1215U"}))
check_true("celeron < pentium", cpu_score({"cpu": "celeron"}) < cpu_score({"cpu": "pentium"}))

print("== RANK: screen_score ==")
check("ips 400 > ips 250",
      screen_score({"matrix": "ips", "brightness": 400})
      > screen_score({"matrix": "ips", "brightness": 250}), True)
check_true("oled > ips", screen_score({"matrix": "oled", "brightness": 250})
           > screen_score({"matrix": "ips", "brightness": 400}))
check_true("ips > tn", screen_score({"matrix": "ips"}) > screen_score({"matrix": "tn"}))
check_true("miniled > ips", screen_score({"matrix": "miniled"}) > screen_score({"matrix": "ips"}))
check_true("va > tn", screen_score({"matrix": "va"}) > screen_score({"matrix": "tn"}))
check("без данных", screen_score({}), None)
check("только tn", screen_score({"matrix": "tn"}), 0)
check("только яркость", screen_score({"brightness": 300}), 30)
check("яркость кап 600", screen_score({"brightness": 1000}), 60)

# ================================================================ DEALS

print("== DEALS: model_key ==")
check("thinkpad t480", model_key("Lenovo ThinkPad T480 i5"), "thinkpad t480")
check("thinkpad t14 gen2", model_key("ThinkPad T14 Gen 2 Ryzen 5"), "thinkpad t14 gen2")
check("thinkpad x1 carbon", model_key("ThinkPad X1 Carbon Gen 9"),
      "thinkpad x1 carbon gen9")
check("thinkpad x1 yoga", model_key("ThinkPad X1 Yoga Gen 6"),
      "thinkpad x1 yoga gen6")
check("vivobook 15 код", model_key("ASUS VivoBook 15 X515EA i5-1135G7"),
      "vivobook 15 x515ea")
check("nitro 5 код", model_key("Acer Nitro 5 AN515-55 i5-10300H"),
      "nitro 5 an515")
check("pavilion gaming 15", model_key("HP Pavilion Gaming 15-cs3000"),
      "pavilion 15 cs3000 gaming")
check("galaxy book 3 pro 360",
      model_key("Samsung Galaxy Book3 Pro 360"),
      "galaxy book 3 pro 360")
check("ideapad 3", model_key("Lenovo IdeaPad 3 15IAU7"), "ideapad 3")
check("ideapad slim 3", model_key("Lenovo IdeaPad Slim 3 15ABR8"),
      "ideapad 3 slim")
check("ideapad 5 отдельно", model_key("Lenovo IdeaPad 5 15ALC05"),
      "ideapad 5")
check("elitebook g10", model_key("HP EliteBook 840 G10 i5"), "elitebook 840 gen10")
check("elitebook aero", model_key("HP EliteBook 840 Aero G8"),
      "elitebook 840 aero gen8")
check("probook g8", model_key("HP ProBook 450 G8"), "probook 450 gen8")
check("latitude 7490", model_key("Dell Latitude 7490 i7"), "latitude 7490")
check("macbook air m1", model_key("MacBook Air M1 2020"), "macbook air m1 2020")
check("macbook pro m3", model_key("MacBook Pro 14 M3"), "macbook pro 14 m3")
check("legion 5", model_key("Lenovo Legion 5 15ACH6H"), "legion 5")
check("legion 5 pro", model_key("Lenovo Legion 5 Pro 16ACH6H"),
      "legion 5 pro")
check("legion pro 5", model_key("Lenovo Legion Pro 5 16ARX8"),
      "legion 5 pro")
check("legion slim 5", model_key("Lenovo Legion Slim 5 16AHP9"),
      "legion 5 slim")
check("legion 7 отдельно", model_key("Lenovo Legion 7 16ACHg6"), "legion 7")
check("rog strix g15", model_key("ASUS ROG Strix G15"), "rog g15 strix")
check("rog zephyrus g15", model_key("ASUS ROG Zephyrus G15"),
      "rog g15 zephyrus")
check("gf63", model_key("MSI GF63 Thin i5"), "gf63")
check("без модели", model_key("Ноутбук Lenovo в отличном состоянии"),
     "ноутбук lenovo в отличном состоянии")
check("не rtx", find_model_token("Ноутбук RTX 3050"), "")
check("gpu bare 1650", extract_gpu_from("Legion 5 16/512 1650"),
      "gtx 1650")
check("gpu bare 3060", extract_gpu_from("Nitro 5 3060 ti"), "rtx 3060 ti")
check("gpu bare не из кода модели",
      extract_gpu_from("HP Pavilion 15-eg2050"), None)
check("не 8gb", find_model_token("Ноутбук 8GB RAM"), "")
check("x220", find_model_token("Thinkpad X220"), "x220")
check("t14s", find_model_token("ThinkPad T14s Gen 3"), "t14s")
check("x390", find_model_token("ThinkPad X390 13.3"), "x390")
check("l540", find_model_token("ThinkPad L540"), "l540")
check("e14", find_model_token("ThinkPad E14 Gen 2"), "e14")

print("== DEALS: анализ рынка ==")
items = [mk("ThinkPad T480 i5", 20000), mk("ThinkPad T480 i7", 21000),
         mk("ThinkPad T480 i5", 22000), mk("ThinkPad T480 i5", 19000)]
stats = analyze_market(items)
check("группа найдена", stats["groups"], 1)
check_true("медиана группы", items[0].market_price == 20500)
check_true("дешевле рынка", items[3].deviation > 0)
check_true("дороже рынка", items[2].deviation < 0)
check("топ содержит дешёвый", top_deals(items)[0], items[3])
check("топ не включает объявления без рынка",
      top_deals([mk("ThinkPad T480", 15000)], 0.0), [])
check("пусто не падает", analyze_market([])["total"], 0)

# малая группа не получает выдуманную цену по всей серии
solo = [mk("ThinkPad T480 i5", 20000), mk("ThinkPad X220 i5", 10000),
        mk("ThinkPad X220 i5", 12000), mk("ThinkPad X220 i5", 11000)]
analyze_market(solo)
check("одиночное объявление без рынка", solo[0].market_price, None)
check("одиночное объявление без выгоды", solo[0].deviation, 0.0)
check_true("медиана группы X220", solo[1].market_price == 11000)
check("групп с >=3 объявлениями", analyze_market(solo)["groups"], 1)

print("== DEALS: рыночная цена — Legion и разные конфигурации ==")
def mk_full(title, price, **specs):
    l = mk(title, price)
    l.model_key = model_key(title)
    l.specs.update(specs)
    return l

leg = [
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 GTX 1650", 33000,
            cpu="Intel Core i5-10300H", gpu="gtx 1650", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 GTX 1650", 35000,
            cpu="Intel Core i5-10300H", gpu="gtx 1650", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 GTX 1650", 37000,
            cpu="Intel Core i5-10300H", gpu="gtx 1650", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 RTX 3060", 80000,
            cpu="Intel Core i5-10300H", gpu="rtx 3060", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 RTX 3060", 85000,
            cpu="Intel Core i5-10300H", gpu="rtx 3060", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 RTX 3060", 90000,
            cpu="Intel Core i5-10300H", gpu="rtx 3060", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 7 16ACHg6 i7-11800H 32/1TB RTX 4080", 175000,
            cpu="Intel Core i7-11800H", gpu="rtx 4080", ram=32,
            storage=1024, diagonal=16),
    mk_full("Lenovo Legion 7 16ACHg6 i7-11800H 32/1TB RTX 4080", 179000,
            cpu="Intel Core i7-11800H", gpu="rtx 4080", ram=32,
            storage=1024, diagonal=16),
    mk_full("Lenovo Legion 7 16ACHg6 i7-11800H 32/1TB RTX 4080", 185000,
            cpu="Intel Core i7-11800H", gpu="rtx 4080", ram=32,
            storage=1024, diagonal=16),
]
st = analyze_market(leg)
check("Legion 5 GTX 1650: рынок своей группы", leg[0].market_price, 35000)
check_true("Legion 5 GTX 1650 за 33к — выгодный", leg[0].deviation > 0)
check("Legion 5 RTX 3060: рынок своей группы", leg[3].market_price, 85000)
check("Legion 7 RTX 4080: рынок своей группы", leg[6].market_price, 179000)
check_true("RTX 3060 не влияет на цену GTX 1650",
           leg[0].market_price != 179000)
check("групп моделей", st["groups"], 2)
# объявление без видеокарты не сравниваем со смешанной серией Legion
unk = mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512", 60000,
              cpu="Intel Core i5-10300H", ram=16, storage=512,
              diagonal=15.6)
leg2 = leg + [unk]
analyze_market(leg2)
check("Legion без GPU не получает ложный рынок", unk.market_price, None)
# объявление без GPU не сравниваем и с моделью, где известна только
# дискретная карта (оно может быть другой конфигурацией)
mixed_unknown = [
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 GTX 1650", 33000,
            cpu="Intel Core i5-10300H", gpu="gtx 1650", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 GTX 1650", 35000,
            cpu="Intel Core i5-10300H", gpu="gtx 1650", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 GTX 1650", 37000,
            cpu="Intel Core i5-10300H", gpu="gtx 1650", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512", 90000,
            cpu="Intel Core i5-10300H", ram=16, storage=512,
            diagonal=15.6),
]
analyze_market(mixed_unknown)
check("Legion без GPU при известной дискретной — без рынка",
      mixed_unknown[3].market_price, None)
check("известные GTX 1650 по-прежнему со своей ценой",
      mixed_unknown[0].market_price, 35000)
# одиночный необычный ноут не получает цену по серии/бренду
lonely = [mk_full("Lenovo Legion 5 15ACH6H i5-10300H 8/256 GTX 1650",
                  33000, cpu="Intel Core i5-10300H", gpu="gtx 1650",
                  ram=8, storage=256)]
analyze_market(lonely)
check("одиночный Legion без рынка", lonely[0].market_price, None)
# одна и та же модель, но разные объёмы памяти: при малом числе
# строгих совпадений берём группу «модель + GPU + CPU»
ramgrp = [
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 RTX 3060", 80000,
            cpu="Intel Core i5-10300H", gpu="rtx 3060", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 16/512 RTX 3060", 84000,
            cpu="Intel Core i5-10300H", gpu="rtx 3060", ram=16,
            storage=512, diagonal=15.6),
    mk_full("Lenovo Legion 5 15ACH6H i5-10300H 32/1TB RTX 3060", 90000,
            cpu="Intel Core i5-10300H", gpu="rtx 3060", ram=32,
            storage=1024, diagonal=15.6),
]
analyze_market(ramgrp)
check_true("фолбэк по модели+GPU+CPU работает",
           all(x.market_price is not None for x in ramgrp))
# один дорогой выброс не ломает медиану
outl = [mk("ThinkPad T480 i5", 20000), mk("ThinkPad T480 i5", 21000),
        mk("ThinkPad T480 i5", 22000), mk("ThinkPad T480 i5", 19000),
        mk("ThinkPad T480 i5", 180000)]
analyze_market(outl)
check("выброс 180к не сдвигает рынок T480", outl[0].market_price, 20500)

# ================================================================ SUGGEST

print("== SUGGEST: альтернативы поколений ==")
check("gen 10", alternatives("carbon gen 10"),
      ["carbon gen 9", "carbon gen 8", "carbon gen 7"])
check("G10", alternatives("EliteBook 840 G10"),
      ["EliteBook 840 G9", "EliteBook 840 G8", "EliteBook 840 G7"])
check("m3", alternatives("macbook pro 14 m3"),
      ["macbook pro 14 m2", "macbook pro 14 m1"])
check("m2", alternatives("macbook air m2"), ["macbook air m1"])
check("m1 пусто", alternatives("macbook air m1"), [])
check("год", alternatives("matebook 14 2021"),
      ["matebook 14 2020", "matebook 14 2019", "matebook 14 2018"])
check("r2", alternatives("alienware m16 r2"), ["alienware m16 r1"])
check("gen 1 пусто", alternatives("carbon gen 1"), [])
check("нет поколения", alternatives("t480"), [])
check("пусто", alternatives(""), [])
check("gen в середине", alternatives("thinkpad t14 gen 3"),
      ["thinkpad t14 gen 2", "thinkpad t14 gen 1"])

# ================================================================ CITIES

print("== CITIES ==")
check("москва", resolve_slug("Москва"), "moskva")
check("казань", resolve_slug("казань"), "kazan")
check("спб", resolve_slug("Санкт-Петербург"), "sankt-peterburg")
check("спб кратко", resolve_slug("спб"), "sankt-peterburg")
check("нижний", resolve_slug("Нижний Новгород"), "nizhniy_novgorod")
check("ростов", resolve_slug("Ростов-на-Дону"), "rostov-na-donu")
check("челны", resolve_slug("Набережные Челны"), "naberezhnye_chelny")
check("чебоксары", resolve_slug("Чебоксары"), "cheboksary")
check("транслит сочи", resolve_slug("Сочи"), "sochi")
check("транслит тюмень", resolve_slug("Тюмень"), "tyumen")
check("транслит произвольный", resolve_slug("Верхняя Пышма"), "verhnyaya_pyshma")
check("ё -> e", resolve_slug("Орёл"), "orel")
check("й -> y", resolve_slug("Йошкар-Ола"), "yoshkar-ola")
check("пробелы", resolve_slug("  Казань  "), "kazan")
check("камчатка", resolve_slug("Петропавловск-Камчатский"),
      "petropavlovsk-kamchatskiy")

# ================================================================ AVITO

print("== AVITO: распознавание блокировки ==")
check("страница блокировки",
      AvitoClient.html_looks_blocked(
          "<html><head><title>Доступ ограничен: проблема с IP</title></head>"
          "<body>x</body></html>"), True)
check("captcha в заголовке",
      AvitoClient.html_looks_blocked(
          "<title>CAPTCHA</title><body></body>"), True)
check("маркер в теле",
      AvitoClient.html_looks_blocked("<body>антиробот проверка</body>"), True)
check("обычная страница",
      AvitoClient.html_looks_blocked("<title>Ноутбуки</title><body>товары</body>"),
      False)
check("пустая строка", AvitoClient.html_looks_blocked(""), False)

print("== AVITO: редиректы ==")
redirect_html = ('<script type="mime/invalid" data-mfe-state="true">'
                 '{"loaderData":{"data":{"redirected":true,'
                 '"url":"/moskva/noutbuki/category-hp-omen-16"}}}'
                 '</script>')
check("редирект найден",
      AvitoClient._redirect_url(redirect_html),
      "/moskva/noutbuki/category-hp-omen-16")
check("без редиректа",
      AvitoClient._redirect_url("<html><body>x</body></html>"), None)

print("== AVITO: HTML-карточки (синтетика) ==")
card_html = """
<div id="bx_serp-item-list" data-marker="catalog-serp">
 <div data-marker="item" data-item-id="111">
   <a data-marker="item-title" title="Lenovo ThinkPad T480 в Москве" href="/x/111">
     <span class="text">Lenovo ThinkPad T480</span></a>
   <p data-marker="item-price" itemprop="offers"><meta itemprop="price" content="19999"></p>
   <span data-marker="old-price-value">24&nbsp;999&nbsp;₽</span>
   <span data-marker="discount-value">−20%</span>
   <li data-marker="slider-image/image-https://1.img.avito.st/a.jpg"></li>
   <li data-marker="slider-image/image-https://2.img.avito.st/b.jpg"></li>
   <p style="--module-max-lines-size:4">Продаю отличный ноутбук, состояние идеальное.</p>
   <p style="--module-max-lines-size:1">Москва, до 5 мин.</p>
   <p data-marker="item-date">3 дня назад</p>
   <a href="/brands/shop_msk"><span>ТехноМагазин</span></a>
 </div>
 <div data-marker="item" data-item-id="222">
   <a data-marker="item-title" href="/x/222"><span>Ноутбук</span></a>
   <p data-marker="item-price"><meta itemprop="price" content="9999"></p>
   <a href="/brands/fbed872526667a53cdcdcd83b1f1d2f2"><span>Иван</span></a>
 </div>
</div>
<div data-marker="recommendations">
 <div data-marker="item" data-item-id="333">
   <a data-marker="item-title" href="/x/333"><span>Похожий ноут</span></a>
 </div>
</div>
"""
cards, total = AvitoClient._parse_items_html(card_html)
check("карточек из выдачи", len(cards), 2)
check_true("рекомендации не попадают", all(c.id != 333 for c in cards))
first = cards[0]
check("title из span", first.title, "Lenovo ThinkPad T480")
check("price", first.price, 19999)
check("old price", first.old_price, 24999)
check("discount", first.discount_percent, 20)
check("фото из маркеров", len(first.images), 2)
check("фото url", first.images[0], "https://1.img.avito.st/a.jpg")
check("описание — самый длинный абзац", first.description,
      "Продаю отличный ноутбук, состояние идеальное.")
check("дата", first.date_text, "3 дня назад")
check("продавец", first.seller_name, "ТехноМагазин")
check("магазин по слагу", first.is_company, True)
check("частник по хешу", cards[1].is_company, False)

print("== AVITO: относительная дата ==")
import time as _time
check("только что", AvitoClient._relative_date(int(_time.time() * 1000)),
      "только что")
check("минуты", AvitoClient._relative_date(int((_time.time() - 300) * 1000)),
      "5 мин назад")
check("часы", AvitoClient._relative_date(int((_time.time() - 7200) * 1000)),
      "2 ч назад")
check("дни", AvitoClient._relative_date(int((_time.time() - 86400 * 3) * 1000)),
      "3 дн назад")
check("недели", AvitoClient._relative_date(int((_time.time() - 86400 * 20) * 1000)),
      "2 нед назад")

# ================================================================ CPUDB

print("== CPUDB: нормализация ==")
from app import cpudb
check("intel", cpudb.normalize_cpu_name("i5-8250U"), "Core-I5-8250U")
check("intel core", cpudb.normalize_cpu_name("core i7-1165G7"), "Core-I7-1165G7")
check("intel 10gen", cpudb.normalize_cpu_name("i5-1035G1"), "Core-I5-1035G1")
check("ryzen", cpudb.normalize_cpu_name("Ryzen 7 5800H"), "Ryzen-7-5800H")
check("ryzen u", cpudb.normalize_cpu_name("ryzen 5 4500u"), "Ryzen-5-4500U")
check("ultra", cpudb.normalize_cpu_name("ultra 7 155h"), "Core-Ultra-7-155H")
check("m1", cpudb.normalize_cpu_name("m1"), "Apple-M1")
check("m3 pro", cpudb.normalize_cpu_name("apple m3 pro"), "Apple-M3-Pro")
check("m4 max", cpudb.normalize_cpu_name("m4 max"), "Apple-M4-Max")
check("pentium не поддерживается", cpudb.normalize_cpu_name("pentium n5000"), None)
check("пусто", cpudb.normalize_cpu_name(""), None)
check("none", cpudb.normalize_cpu_name(None), None)

print("== CPUDB: конвертация ==")
check("3.6% -> 849", cpudb.pct_to_local(3.6), 849)
check("15.48%", cpudb.pct_to_local(15.48), 1370)
check("монотонность",
      cpudb.pct_to_local(15) > cpudb.pct_to_local(3.6), True)
check("минимум не ноль", cpudb.pct_to_local(0.01) > 0, True)

print("== CPUDB: фолбэк при недоступном сайте ==")
db = cpudb.CpuDb()
db.cache = {}
orig_fetch = db.fetch_pct
db.fetch_pct = lambda slug: None  # сайт «лежит»
check("фолбэк None", db.lookup("i5-8250U"), None)
db.fetch_pct = orig_fetch
db.cache["Core-I5-8250U"] = 3.6
check("из кэша без сети", db.lookup("i5-8250U"), 849)

print("== POWER: единая оценка ==")
from app import power
import app.power as power_mod
orig_lookup = cpudb._cpu_db.lookup
cpudb._cpu_db.lookup = lambda cpu: 999 if cpu == "i5-8250U" else None
check("cpudb приоритет", power.cpu_power({"cpu": "i5-8250U"}), 999)
check("локальный фолбэк", power.cpu_power({"cpu": "pentium n5000"}), 250)
check("нет данных", power.cpu_power({}), 0)
cpudb._cpu_db.lookup = orig_lookup

# ================================================================ MODELS

print("== MODELS: текст характеристик ==")
l = mk("Ноут", 1000)
l.specs = {"diagonal": 14.0, "ram": 16, "storage": 512, "cpu": "i5-8250U",
           "matrix": "ips", "brightness": 300}
check("полный текст", l.specs_text(),
      'экран 14.0", RAM 16 ГБ, 512 ГБ, i5-8250U, матрица IPS, 300 нит')
l2 = mk("Ноут", 1000)
l2.specs = {}
check("пустые характеристики", l2.specs_text(), "характеристики не распознаны")
l3 = mk("Ноут", 1000, "9 999")
l3.deviation = 15.0
l3.market_price = 12000
check("текст выгоды", l3.benefit_text(), "+15%")

# ======================================================== ДОП. ПРОВЕРКИ

print("== AVITO: _parse_item из JSON ==")
base_item = {
    "id": 999, "title": "Test Laptop", "urlPath": "/x/999",
    "priceDetailed": {"value": 30000},
    "priceWithoutDiscount": None, "images": [],
    "addressDetailed": {"locationName": "Москва"},
    "location": {"name": "Москва"}, "sortTimeStamp": None,
}
it = dict(base_item)
it["iva"] = {"PriceStep": [{"payload": {"priceDetailed": {"value": 25000}}}]}
it["priceDetailed"] = {"value": 30000}
p = AvitoClient._parse_item(it)
check("цена со скидкой из PriceStep", p.price, 25000)
check("старая цена", p.old_price, 30000)
check("скидка %", p.discount_percent, 17)
check("url", p.url, "https://www.avito.ru/x/999")

it = dict(base_item)
it["iva"] = {
    "DescriptionStep": [{"payload": {"description": "Отличный ноут"}}],
    "DateInfoStep": [{"payload": {"relative": "вчера"}}],
    "UserInfoStep": [{"payload": {
        "profile": {"title": "Магазин", "link": "/brands/shop"},
        "rating": {"score": 4.9, "summary": "120 отзывов"},
        "badges": [{"title": "Компания"}]}}],
}
p = AvitoClient._parse_item(it)
check("описание", p.description, "Отличный ноут")
check("дата", p.date_text, "вчера")
check("продавец", p.seller_name, "Магазин")
check("рейтинг", p.seller_rating, 4.9)
check("отзывы", p.seller_reviews, 120)
check("компания по бейджу", p.is_company, True)

it = dict(base_item)
it["iva"] = {"SecondLineStep": [{"payload": {"value": "Компания"}}]}
check("компания по подписи", AvitoClient._parse_item(it).is_company, True)

it = dict(base_item)
it["iva"] = {}
it["sortTimeStamp"] = int((__import__("time").time() - 3600) * 1000)
check("дата из timestamp", AvitoClient._parse_item(it).date_text, "1 ч назад")

it = dict(base_item)
it["images"] = [{"318x318": "https://1.img.avito.st/a.jpg"},
                {"236x236": "https://2.img.avito.st/b.jpg"}]
check("фото из JSON", len(AvitoClient._parse_item(it).images), 2)

print("== AVITO: HTML-карточки — крайние случаи ==")
edge_html = """
<div data-marker="catalog-serp">
 <div data-marker="item" data-item-id="1">
   <a data-marker="item-title" href="/x/1"><span>Без цены</span></a>
 </div>
 <div data-marker="item" data-item-id="2">
   <a data-marker="item-title" href="/x/2"><span>С ценой текстом</span></a>
   <p data-marker="item-price"><span data-marker="item-price-value">45 000 ₽</span></p>
 </div>
 <div data-marker="item" data-item-id="3">
   <a data-marker="item-title" title="Только атрибут в Москве" href="/x/3"></a>
 </div>
</div>
"""
edge, _ = AvitoClient._parse_items_html(edge_html)
check("карточек крайних", len(edge), 3)
check("цена 0", edge[0].price, 0)
check("цена из текста", edge[1].price, 45000)
check("title из атрибута без «в Москве»", edge[2].title, "Только атрибут")

print("== SPECS: дополнительные ==")
check("габариты не диагональ", extract_specs("Ноут", "ширина 35.6 см").get("diagonal"), None)
check("батарея не диагональ", extract_specs("Ноут", "батарея 45.6 втч").get("diagonal"), None)
check("диагональ в заголовке", extract_specs('Ноут 14" i5', "").get("diagonal"), 14.0)
check("ram 64", extract_specs("Ноут", "64gb озу")["ram"], 64)
check("ram 4", extract_specs("Ноут", "4gb ram")["ram"], 4)
check("ssd 2048 не tb", extract_specs("Ноут", "ssd 2048 gb")["storage"], 2048)
check("hdd 500", extract_specs("Ноут", "hdd 500 гб")["storage"], 500)
check("intel core i5 8 gen", extract_specs("Ноут", "intel core i5 8-го поколения")["cpu"],
      "intel core i5 8")
check("cpu с запятой", extract_specs("Ноут", "процессор ryzen 7 4800h,")["cpu"], "ryzen 7 4800h")
check("нет матрицы", extract_specs("Ноут", "продам").get("matrix"), None)
check("яркость 1000 нит", extract_specs("Ноут", "1000 нит")["brightness"], 1000)
check("яркость 2500 — вне диапазона", extract_specs("Ноут", "2500 нит").get("brightness"), None)

print("== DEALS: серии ==")
from app.deals import find_series
check("thinkpad", find_series("Lenovo ThinkPad T480"), "thinkpad")
check("ideapad", find_series("IdeaPad 3"), "ideapad")
check("legion", find_series("Lenovo Legion 5"), "legion")
check("elitebook", find_series("HP EliteBook 840"), "elitebook")
check("latitude", find_series("Dell Latitude 7490"), "latitude")
check("vivobook", find_series("ASUS VivoBook 15"), "vivobook")
check("zenbook", find_series("ZenBook 14"), "zenbook")
check("rog", find_series("ROG Strix G15"), "rog")
check("katana", find_series("MSI Katana GF66"), "katana")
check("macbook air", find_series("MacBook Air M1"), "macbook air")
check("macbook pro", find_series("MacBook Pro 14"), "macbook pro")
check("matebook", find_series("Huawei MateBook D14"), "matebook")
check("magicbook", find_series("Honor MagicBook X14"), "magicbook")
check("galaxy book", find_series("Samsung Galaxy Book2"), "galaxy book")
check("нет серии", find_series("Ноутбук б/у"), "")

print("== CITIES: ещё ==")
from app.cities import ALL_CITIES
check_true("городов больше 150", len(ALL_CITIES) > 150)
check_true("без дублей регистра", len(ALL_CITIES) == len({c.lower() for c in ALL_CITIES}))
check("москва первая", ALL_CITIES[0], "Москва")
check_true("поиск каз", "Казань" in [c for c in ALL_CITIES if "каз" in c.lower()])
check("уфа", resolve_slug("Уфа"), "ufa")
check("пермь", resolve_slug("Пермь"), "perm")
check("краснодар", resolve_slug("Краснодар"), "krasnodar")
check("сочи", resolve_slug("Сочи"), "sochi")
check("владивосток", resolve_slug("Владивосток"), "vladivostok")
check("иркутск", resolve_slug("Иркутск"), "irkutsk")
check("томск", resolve_slug("Томск"), "tomsk")
check("сургут", resolve_slug("Сургут"), "surgut")
check("симферополь", resolve_slug("Симферополь"), "simferopol")
check("севастополь", resolve_slug("Севастополь"), "sevastopol")

print("== RANK: ещё порядки ==")
check_true("ryzen 5000 > ryzen 3000",
           cpu_score({"cpu": "ryzen 7 5800h"}) > cpu_score({"cpu": "ryzen 5 3500u"}))
check_true("i7 > i5 одного поколения",
           cpu_score({"cpu": "i7-8550U"}) > cpu_score({"cpu": "i5-8250U"}))
check_true("m4 > m3 > m2 > m1",
           cpu_score({"cpu": "m4"}) > cpu_score({"cpu": "m3"})
           > cpu_score({"cpu": "m2"}) > cpu_score({"cpu": "m1"}))
check_true("celeron < i3 4gen", cpu_score({"cpu": "celeron"}) < cpu_score({"cpu": "i3-4005U"}))
check_true("неизвестный = хуже известного", (cpu_score({"cpu": "xyz"}) or 0) == 0)

print("== SUGGEST: ещё ==")
check("G5", alternatives("pavilion 15 g5"), ["pavilion 15 g4", "pavilion 15 g3", "pavilion 15 g2"])
check("gen 5", alternatives("latitude 7420 gen 5"), ["latitude 7420 gen 4", "latitude 7420 gen 3", "latitude 7420 gen 2"])
check("год 2020", alternatives("magicbook 14 2020"), ["magicbook 14 2019", "magicbook 14 2018", "magicbook 14 2017"])
check("r1 пусто", alternatives("alienware m16 r1"), [])
check("второй gen в строке", alternatives("t14 gen 2 i5"), ["t14 gen 1 i5"])
check("g10 в конце", alternatives("840 g10"), ["840 g9", "840 g8", "840 g7"])
check("модель без поколения", alternatives("vivobook 15"), [])
check("пробелы вокруг", alternatives("  carbon gen 10  "),
      ["carbon gen 9", "carbon gen 8", "carbon gen 7"])

print("== DEALS: статистика ==")
many = [mk(f"ThinkPad T480 #{i}", 20000 + i * 500) for i in range(5)]
st = analyze_market(many)
check("всего", st["total"], 5)
check("медиана", st["global_median"], 21000)
check("средняя", st["avg_price"], 21000)
check("мин", st["min_price"], 20000)
check("макс", st["max_price"], 22000)
check("групп", st["groups"], 1)

print("== CPUDB: ещё ==")
check("intel 12gen", cpudb.normalize_cpu_name("i5-12500H"), "Core-I5-12500H")
check("intel 10gen g1", cpudb.normalize_cpu_name("i7-1065G7"), "Core-I7-1065G7")
check("ryzen 9", cpudb.normalize_cpu_name("ryzen 9 5900hx"), "Ryzen-9-5900HX")
check("m2", cpudb.normalize_cpu_name("m2"), "Apple-M2")
check("core ultra 5", cpudb.normalize_cpu_name("core ultra 5 125h"), "Core-Ultra-5-125H")
check("не intel/amd/apple", cpudb.normalize_cpu_name("celeron n4020"), None)
check("pct 0.5", cpudb.pct_to_local(0.5), 444)
check("pct 100", cpudb.pct_to_local(100), 2527)

# ================================================================ CATALOG

print("== CATALOG: модели по бренду и серии ==")
from app.catalog import SERIES_BY_BRAND, MODELS_BY_SERIES, models_for
tp = models_for("Lenovo", "ThinkPad")
check_true("thinkpad: t480", "T480" in tp)
check_true("thinkpad: t14", "T14" in tp)
check_true("thinkpad: x1 carbon", "X1 Carbon" in tp)
check_true("elitebook: 840", "840" in models_for("HP", "EliteBook"))
check_true("latitude: 7490", "7490" in models_for("Dell", "Latitude"))
check_true("macbook air: m1", "M1" in models_for("Apple", "MacBook Air"))
check_true("legion: 5", "5" in models_for("Lenovo", "Legion"))
check_true("gf: gf63", "GF63" in models_for("MSI", "GF"))
check_true("galaxy book", len(models_for("Samsung", "Galaxy Book")) > 5)
check_true("matebook d14", "D14" in models_for("Huawei", "MateBook"))
any_lenovo = models_for("Lenovo", "Любая")
check_true("серия «Любая» собирает всё", "T480" in any_lenovo and "5" in any_lenovo)
check("неизвестная серия", models_for("Lenovo", "Неизвестно"), [])
check("неизвестный бренд Любая", models_for("Неизвестно", "Любая"), [])
missing = []
for brand, series_list in SERIES_BY_BRAND.items():
    for s in series_list:
        if s != "Любая" and not MODELS_BY_SERIES.get(s):
            missing.append(f"{brand}/{s}")
check("у всех серий есть модели", missing, [])
check_true("все бренды — из списка 13",
           {b for b in SERIES_BY_BRAND} == {
               "Lenovo", "HP", "Dell", "ASUS", "Acer", "MSI", "Gigabyte",
               "Aorus", "Alienware", "Apple", "Huawei", "Honor", "Samsung"})

# ================================================================ GPU

print("== GPUDB: нормализация ==")
from app import gpudb
check("rtx 3050", gpudb.normalize_gpu_name("rtx 3050"), "GeForce-RTX-3050-mobile")
check("rtx 4060 8gb", gpudb.normalize_gpu_name("rtx 4060 8gb"), "GeForce-RTX-4060-mobile")
check("gtx 1650", gpudb.normalize_gpu_name("gtx 1650"), "GeForce-GTX-1650-mobile")
check("gtx 1660 ti", gpudb.normalize_gpu_name("gtx 1660 ti"), "GeForce-GTX-1660-Ti-mobile")
check("rtx 4070 super", gpudb.normalize_gpu_name("rtx 4070 super"), "GeForce-RTX-4070-Super-mobile")
check("mx350", gpudb.normalize_gpu_name("mx350"), "GeForce-MX350")
check("mx 550", gpudb.normalize_gpu_name("mx 550"), "GeForce-MX550")
check("radeon 680m", gpudb.normalize_gpu_name("radeon 680m"), "Radeon-680M")
check("radeon 780m", gpudb.normalize_gpu_name("radeon 780m"), "Radeon-780M")
check("arc a370", gpudb.normalize_gpu_name("arc a370"), "Arc-A370M")
check("iris xe", gpudb.normalize_gpu_name("iris xe"), "Iris-Xe-Graphics-G7")
check("uhd 620", gpudb.normalize_gpu_name("uhd graphics 620"), "UHD-Graphics-620")
check("пусто", gpudb.normalize_gpu_name(""), None)
check("неизвестно", gpudb.normalize_gpu_name("intel graphics"), None)

print("== RANK: gpu_score (локальный фолбэк) ==")
from app.rank import gpu_score
check_true("4060 > 3050", gpu_score({"gpu": "rtx 4060"}) > gpu_score({"gpu": "rtx 3050"}))
check_true("3050 > 1650", gpu_score({"gpu": "rtx 3050"}) > gpu_score({"gpu": "gtx 1650"}))
check_true("1660 ti > 1650", gpu_score({"gpu": "gtx 1660 ti"}) > gpu_score({"gpu": "gtx 1650"}))
check_true("4070 > 4060", gpu_score({"gpu": "rtx 4070"}) > gpu_score({"gpu": "rtx 4060"}))
check_true("ti > без ti", gpu_score({"gpu": "rtx 3060 ti"}) > gpu_score({"gpu": "rtx 3060"}))
check_true("radeon 680m > iris xe", gpu_score({"gpu": "radeon 680m"}) > gpu_score({"gpu": "iris xe"}))
check_true("iris xe > uhd", gpu_score({"gpu": "iris xe"}) > gpu_score({"gpu": "uhd graphics 620"}))
check_true("mx550 > mx350", gpu_score({"gpu": "mx550"}) > gpu_score({"gpu": "mx350"}))
check_true("arc > iris xe", gpu_score({"gpu": "arc a370"}) > gpu_score({"gpu": "iris xe"}))
check("нет gpu", gpu_score({}), None)
check("неизвестно", gpu_score({"gpu": "intel graphics"}), None)

print("== GPUDB: фолбэк и кэш ==")
gdb = gpudb.GpuDb()
gdb.cache = {}
gdb.fetch_pct = lambda slug: None
check("фолбэк None", gdb.lookup("rtx 3050"), None)
gdb.cache["GeForce-RTX-3050-mobile"] = 21.7
check("из кэша", gdb.lookup("rtx 3050"), gpudb.pct_to_local(21.7))

print("== POWER: gpu_power ==")
from app import power
rec = gpu_score({"gpu": "gtx 1650"})
orig_gpu_lookup = gpudb._gpu_db.lookup
gpudb._gpu_db.lookup = lambda g: None  # как будто сайт недоступен
check("фолбэк на локальный", power.gpu_power({"gpu": "gtx 1650"}), rec)
check("нет данных", power.gpu_power({}), 0)
gpudb._gpu_db.lookup = lambda g: 1800 if "4070" in (g or "") else None
check("gpudb приоритет", power.gpu_power({"gpu": "rtx 4070"}), 1800)
gpudb._gpu_db.lookup = orig_gpu_lookup

print("== MODELS: видеокарта в карточке ==")
lv = mk("Ноут", 1000)
lv.specs = {"cpu": "i5-8250U", "gpu": "rtx 3050"}
check_true("gpu в specs_text", "rtx 3050" in lv.specs_text())

# ================================================================ TITLES

print("== TITLES: очистка заголовков ==")
from app.models import clean_display_title as cdt
check("ноутбук в начале", cdt("Ноутбук Lenovo ThinkPad T480"), "Lenovo ThinkPad T480")
check("игровой ноутбук", cdt("Игровой ноутбук ASUS TUF Gaming F15"), "ASUS TUF Gaming F15")
check("ноутбук игровой", cdt("Ноутбук игровой Lenovo Legion 5"), "Lenovo Legion 5")
check("с двоеточием", cdt("Ноутбук: HP ProBook 450"), "HP ProBook 450")
check("нижний регистр", cdt("ноутбук lenovo thinkpad"), "Lenovo thinkpad")
check("только слово ноутбук", cdt("Ноутбук"), "Ноутбук")
check("без воды", cdt("Lenovo IdeaPad 3"), "Lenovo IdeaPad 3")
check("ноутбуки мн.ч.", cdt("Ноутбуки Lenovo ThinkPad"), "Lenovo ThinkPad")
check("игровые ноутбуки", cdt("Игровые ноутбуки MSI"), "MSI")
check("слово в середине не трогаем", cdt("Lenovo ноутбук T480"), "Lenovo ноутбук T480")
check("пустая строка", cdt(""), "")

# ================================================================ COOKIES/HEADERS

print("== AVITO: куки и заголовки ==")
import tempfile as _tempfile
c1 = AvitoClient()
c1.session.cookies.set("avt", "testval", domain=".avito.ru", path="/")
c1.session.cookies.set("other", "x", domain=".example.com", path="/")
check("has_cookies True", c1.has_cookies(), True)
with _tempfile.TemporaryDirectory() as _td:
    _p = os.path.join(_td, "c.json")
    _n = c1.save_cookies(_p)
    check_true("save_cookies сохранил", _n >= 1)
    c2 = AvitoClient()
    check("has_cookies пусто", c2.has_cookies(), False)
    _n2 = c2.load_cookies(_p)
    check_true("load_cookies загрузил", _n2 >= 1)
    check("has_cookies после загрузки", c2.has_cookies(), True)
    _txt = open(_p, encoding="utf-8").read()
    check("чужие куки не сохранены", "example.com" in _txt, False)
check("Referer в заголовках", "avito.ru" in HEADERS.get("Referer", ""), True)
check_true("Sec-Fetch заголовки есть", "Sec-Fetch-Mode" in HEADERS)
check("лимитер: старт factor", c1.pace_factor, 1.0)
c1._note_block()
check_true("после блока factor растёт", c1.pace_factor > 1.0)

print("== AVITO: быстрая загрузка карточек ==")
class _ItemResp:
    status_code = 200
    headers = {"content-type": "text/html; charset=utf-8"}
    text = ('<div data-marker="item-view/item-description">'
            '<p>Ноутбук, экран 16&quot;, всё работает.</p></div>'
            '<div data-marker="item-view/item-params"><ul>'
            '<li><span>Диагональ экрана</span><span>: </span>16"</li>'
            '</ul></div>')

c_item = AvitoClient(min_delay=0.01, max_delay=0.02)
c_item.item_min_delay = 0.001
c_item.item_max_delay = 0.002
c_item.item_max_per_minute = 100
c_item.session.get = lambda url, timeout=30, headers=None: _ItemResp()
_det_item = c_item.fetch_item_details("https://www.avito.ru/x")
check("быстрая карточка: описание", _det_item["description"],
      "Ноутбук, экран 16\", всё работает.")
check("быстрая карточка: диагональ из параметров",
      _det_item["params"].get("Диагональ экрана"), '16"')
check_true("у карточек свой лимитер", len(c_item._item_req_times) >= 1)

class _ItemBlockResp:
    status_code = 403
    headers = {"content-type": "text/html"}
    text = ""

c_item.session.get = lambda url, timeout=30, headers=None: _ItemBlockResp()
check("карточка при блокировке -> None",
      c_item.fetch_item_details("https://www.avito.ru/x"), None)

# ================================================================ MODEL DISPLAY

print("== MODEL DISPLAY ==")
from app.deals import extract_model_display as emd
check("thinkpad t480s", emd("Lenovo ThinkPad T480s i5 16gb", ""), "ThinkPad T480s")
check("из описания", emd("Ноутбук в отличном состоянии", "Продам ThinkPad T480s, i5, 16гб"), "ThinkPad T480s")
check("carbon gen 10", emd("Lenovo ThinkPad X1 Carbon Gen 10 i7", ""), "Carbon Gen 10")
check("x1 carbon без gen", emd("Lenovo X1 Carbon", ""), "X1 Carbon")
check("elitebook", emd("HP EliteBook 840 G10 i5", ""), "EliteBook 840 G10")
check("probook", emd("HP ProBook 450 G8", ""), "ProBook 450 G8")
check("macbook air", emd("MacBook Air M1 2020", ""), "MacBook Air M1")
check("macbook pro", emd("MacBook Pro 14 M3", ""), "MacBook Pro 14 M3")
check("ideapad", emd("Lenovo IdeaPad 3 15IAU7", ""), "IdeaPad 3")
check("nitro", emd("Acer Nitro 5 AN515-55", ""), "Nitro 5")
check("gf63", emd("MSI GF63 Thin i5", ""), "GF63")
check("t14 gen2", emd("ThinkPad T14 Gen 2 Ryzen 5", ""), "ThinkPad T14 Gen 2")
check("только серия + описание", emd("Lenovo ThinkPad", "в описании t14 gen 2 i5"), "T14 Gen 2")
check("x220 из описания", emd("Ноутбук", "продам x220 в идеале"), "X220")
check("серия и модель из описания", emd("Ноутбук", "Lenovo ThinkPad T480s"), "ThinkPad T480s")
check("пусто", emd("Просто ноутбук", ""), "—")
check("mx150 не модель", emd("Ноутбук игровой", "видеокарта mx150 2gb"), "—")
check("i5 не модель", emd("Ноутбук", "процессор i5 8gb"), "—")

# ================================================================ DETAILS

print("== SPECS: диагональ из контекста ==")
check("14 FHD", extract_specs("ThinkPad T480 14 FHD", "")["diagonal"], 14.0)
check("15.6 IPS", extract_specs("VivoBook 15.6 IPS", "")["diagonal"], 15.6)
check("экран 14", extract_specs("Ноут", "экран 14")["diagonal"], 14.0)
check("дисплей: 15.6", extract_specs("Ноут", "дисплей: 15.6")["diagonal"], 15.6)
check("диагональ 17.3", extract_specs("Ноут", "диагональ 17.3")["diagonal"], 17.3)
check("экран 1920x1080 не диагональ",
      extract_specs("Ноут", "экран 1920x1080").get("diagonal"), None)
check("экран 144hz не диагональ",
      extract_specs("Ноут", "экран 144hz").get("diagonal"), None)
_lp = mk("Ноутбук", 30000)
_lp.specs = {}
apply_item_details(_lp, {"description": "16-дюймовый экран",
                         "params": {"Размер экрана": "16.0\""}})
check("диагональ из параметра Размер экрана", _lp.specs.get("diagonal"), 16.0)
_lp2 = mk("Ноутбук", 30000)
_lp2.specs = {}
apply_item_details(_lp2, {"description": "",
                          "params": {"Экран": "16\""}})
check("диагональ из параметра Экран", _lp2.specs.get("diagonal"), 16.0)
_lp3 = mk("Ноутбук", 30000)
_lp3.specs = {}
apply_item_details(_lp3, {"description": "",
                          "params": {"Разрешение экрана": "1920x1080"}})
check("разрешение не становится диагональю",
      _lp3.specs.get("diagonal"), None)
# карточка без двоеточия в параметрах
_nc = AvitoClient.parse_item_details(
    '<div data-marker="item-view/item-params"><ul>'
    '<li><span>Диагональ экрана</span><span>16.0"</span></li>'
    '<li><span>Оперативная память</span><span>16 ГБ</span></li>'
    '</ul></div>')
check("параметр без двоеточия: диагональ",
      _nc["params"].get("Диагональ экрана"), '16.0"')
_nb = AvitoClient.parse_item_details(
    '<div data-marker="item-view/item-params">'
    '<div>Диагональ экрана 16"</div><div>Процессор Intel Core i5</div>'
    '</div>')
check("диагональ из текста блока параметров без li",
      _nb["params"].get("Диагональ экрана"), "16")
_np = AvitoClient.parse_item_details(
    '<div class="layout"><span>Диагональ экрана</span>'
    '<span>16"</span><span>Процессор</span><span>Intel i5</span></div>')
check("диагональ по подписи вне блока item-params",
      _np["params"].get("Диагональ экрана"), "16")
_nd = AvitoClient.parse_item_details(
    '<div data-marker="item-view/item-description">'
    '<p>Отличный ноутбук, экран 16&quot;, батарея держит.</p></div>')
_ld = mk("Ноутбук в отличном состоянии", 30000, "")
_ld.specs = {}
apply_item_details(_ld, _nd)
check("16&quot; в описании карточки",
      _ld.specs.get("diagonal"), 16.0)
_lp4 = mk("Ноутбук", 30000)
_lp4.specs = {}
apply_item_details(_lp4, {"description": "",
                          "params": {"Диагональ экрана": '16.0"'}})
check("диагональ из параметра без двоеточия",
      _lp4.specs.get("diagonal"), 16.0)

print("== DETAILS: страница объявления ==")
from app.specs import apply_item_details
item_html = """
<div data-marker="item-view/item-params"><h2>О ноутбуке</h2><ul>
 <li><p><span>Диагональ экрана<span>: </span></span>14</p></li>
 <li><p><span>Процессор<span>: </span></span>Intel Core i5-8250U</p></li>
 <li><p><span>Объем оперативной памяти<span>: </span></span>16 ГБ</p></li>
 <li><p><span>Общий объем накопителей<span>: </span></span>512 ГБ</p></li>
 <li><p><span>Тип матрицы<span>: </span></span>IPS</p></li>
</ul></div>
<div data-marker="item-view/item-description">
 <p>Отличный ноутбук, экран 14 дюймов, батарея держит.</p></div>
"""
det = AvitoClient.parse_item_details(item_html)
check("описание извлечено", "экран 14 дюймов" in det["description"], True)
check("параметр диагональ", det["params"].get("Диагональ экрана"), "14")
check("параметр процессор", det["params"].get("Процессор"), "Intel Core i5-8250U")
ld = mk("Ноутбук в отличном состоянии", 30000, "короткое описание")
ld.specs = extract_specs(ld.title, ld.description)
apply_item_details(ld, det)
check("диагональ из параметров", ld.specs.get("diagonal"), 14.0)
check("ram из параметров", ld.specs.get("ram"), 16)
check("ssd из параметров", ld.specs.get("storage"), 512)
check("матрица из параметров", ld.specs.get("matrix"), "ips")
check("cpu из параметров", "i5-8250U" in (ld.specs.get("cpu") or ""), True)
check("полное описание заменено", "батарея держит" in ld.description, True)
check("пустые details безопасны", apply_item_details(ld, {}), None)

print("== SPECS: видеокарта (точный экстрактор) ==")
check("geforce rtx 3050 4gb",
      extract_specs("Ноут", "Видеокарта: NVIDIA GeForce RTX 3050 4GB")["gpu"], "rtx 3050")
check("gtx 1660 ti", extract_specs("Ноут", "GTX 1660 Ti 6gb")["gpu"], "gtx 1660 ti")
check("iris xe graphics", extract_specs("Ноут", "Intel Iris Xe Graphics")["gpu"], "iris xe")
check("uhd 620", extract_specs("Ноут", "Intel UHD Graphics 620")["gpu"], "uhd 620")
check("radeon rx 6600m", extract_specs("Ноут", "AMD Radeon RX 6600M")["gpu"], "radeon rx 6600m")
check("radeon 680m", extract_specs("Ноут", "Radeon 680M")["gpu"], "radeon 680m")
check("mx350", extract_specs("Ноут", "GeForce MX350")["gpu"], "mx350")
check("arc a370m", extract_specs("Ноут", "Intel Arc A370M")["gpu"], "arc a370")
check("radeon graphics", extract_specs("Ноут", "AMD Radeon Graphics")["gpu"], "radeon graphics")
check("нет gpu", extract_specs("Ноут", "просто ноутбук").get("gpu"), None)

print("== DETAILS: видеокарта из параметров страницы ==")
details_gpu = {"description": "Ноутбук в идеале",
               "params": {"Видеокарта": "NVIDIA GeForce RTX 3050 4GB",
                          "Диагональ экрана": "15.6"}}
lg = mk("Ноутбук в отличном состоянии", 40000, "короткое")
lg.specs = extract_specs(lg.title, lg.description)
apply_item_details(lg, details_gpu)
check("gpu из параметров", lg.specs.get("gpu"), "rtx 3050")
check("диагональ из параметров (2)", lg.specs.get("diagonal"), 15.6)

print("== SPECS: GPU с буквами-двойниками ==")
example = ("Видеокарта: NVIDIA® GеFоrce GТX 1050 Ti 4GB GDDR5 + "
           "Intеl® HD Graрhics 630")
check("пример с авито (кириллица-двойник)", extract_specs("Ноутбук", example)["gpu"], "gtx 1050 ti")
check("пример без слова Видеокарта", extract_specs("Ноутбук", "GТX 1050 Ti + Intel HD")["gpu"], "gtx 1050 ti")
check("hd graphics 620", extract_specs("Ноут", "Intel HD Graphics 620")["gpu"], "hd 620")
check("intel hd graphics 630", extract_specs("Ноут", "Intel® HD Graphics 630")["gpu"], "hd 630")
check("hd graphics без номера", extract_specs("Ноут", "Intel HD Graphics")["gpu"], "hd graphics")
check("rtx 4060 + intel uhd", extract_specs("Ноут", "NVIDIA GeForce RTX 4060 + Intel UHD Graphics")["gpu"], "rtx 4060")
check("uhd 620 не путается с hd", extract_specs("Ноут", "Intel UHD Graphics 620")["gpu"], "uhd 620")
check("латинизация текста", latinize("GТX 1050"), "GTX 1050")
check("локальный балл gtx 1050 ti есть", gpu_score({"gpu": "gtx 1050 ti"}) is not None, True)
check_true("gtx 1650 > gtx 1050 ti",
           gpu_score({"gpu": "gtx 1650"}) > gpu_score({"gpu": "gtx 1050 ti"}))
check("нормализация 1050 ti", gpudb.normalize_gpu_name("gtx 1050 ti"),
      "GeForce-GTX-1050-Ti-mobile")

print("== DETAILS: GPU-двойники из параметров ==")
lg2 = mk("Ноутбук в отличном состоянии", 30000, "короткое")
lg2.specs = extract_specs(lg2.title, lg2.description)
apply_item_details(lg2, {"description": "", "params": {"Видеокарта": example[len("Видеокарта: "):]}})
check("gpu из параметров с двойниками", lg2.specs.get("gpu"), "gtx 1050 ti")

# ================================================================ BROWSERS

print("== BROWSERS: выбор системного браузера ==")
from app import browsers as br
inst = br.detect_installed()
inst_keys = [b.key for b in inst]
check_true("chrome обнаружен", "chrome" in inst_keys)
check_true("firefox обнаружен", "firefox" in inst_keys)
check("get_browser chrome", br.get_browser("chrome").family, "chromium")
check("get_browser vivaldi", br.get_browser("vivaldi").family, "chromium")
check("get_browser firefox", br.get_browser("firefox").family, "firefox")
check("get_browser нет", br.get_browser("nope"), None)
ch_info = br.get_browser("chrome")
check_true("chrome binary найден", bool(ch_info.find_binary()))
check_true("chrome config найден", bool(ch_info.config_dir()))
check_true("vivaldi бинарник не найден (не установлен)", br.get_browser("vivaldi").find_binary() is None)

import tempfile as _tf2
import sqlite3 as _sq
with _tf2.TemporaryDirectory() as _td:
    _prof = os.path.join(_td, "abc.default")
    os.makedirs(_prof)
    _con = _sq.connect(os.path.join(_prof, "cookies.sqlite"))
    _con.execute("CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, "
                 "name TEXT, value TEXT, host TEXT, path TEXT)")
    _con.execute("INSERT INTO moz_cookies (name, value, host, path) "
                 "VALUES ('sessid','xyz','.avito.ru','/')")
    _con.execute("INSERT INTO moz_cookies (name, value, host, path) "
                 "VALUES ('other','1','.example.com','/')")
    _con.commit()
    _con.close()
    with open(os.path.join(_td, "profiles.ini"), "w") as _f:
        _f.write("[Profile0]\nName=default\nIsRelative=1\nPath=abc.default\n"
                 "Default=1\n\n[Install4F96]\nDefault=abc.default\nLocked=1\n")
    _dirs = br._profiles_from_ini(_td)
    check("профиль из profiles.ini", _dirs, [_prof])
    _ck = br.read_firefox_cookies(_prof)
    check("куки avito прочитаны", len(_ck), 1)
    check("имя куки", _ck[0]["name"], "sessid")
    check("значение куки", _ck[0]["value"], "xyz")
    check("домен куки", _ck[0]["domain"], ".avito.ru")
    check("пустой профиль безопасен",
          br.read_firefox_cookies(os.path.join(_td, "нет")), [])

# ================================================================ YEARS

print("== YEARS: год выпуска ==")
from app.years import available_years, extract_year, year_from_cpu
check("T480", extract_year("Lenovo ThinkPad T480 i5", ""), 2018)
check("T480s", extract_year("ThinkPad T480s i7", ""), 2018)
check("T490", extract_year("Lenovo ThinkPad T490", ""), 2019)
check("T460", extract_year("Lenovo ThinkPad T460 i5", ""), 2016)
check("T440", extract_year("Lenovo ThinkPad T440s", ""), 2013)
check("T14 gen2", extract_year("ThinkPad T14 Gen 2", ""), 2021)
check("T14 gen1", extract_year("ThinkPad T14 Gen 1 AMD", ""), 2020)
check("T14s gen3", extract_year("ThinkPad T14s Gen 3", ""), 2022)
check("X230", extract_year("ThinkPad X230 i5", ""), 2012)
check("X220", extract_year("Thinkpad X220", ""), 2011)
check("X280", extract_year("ThinkPad X280", ""), 2018)
check("X1 Carbon gen 6", extract_year("ThinkPad X1 Carbon Gen 6", ""), 2018)
check("X1 Carbon gen 10", extract_year("X1 Carbon Gen 10 i7", ""), 2022)
check("L480", extract_year("ThinkPad L480", ""), 2018)
check("E14 gen2", extract_year("ThinkPad E14 Gen 2", ""), 2021)
check("EliteBook 840 G8", extract_year("HP EliteBook 840 G8", ""), 2021)
check("EliteBook 840 G5", extract_year("HP EliteBook 840 G5", ""), 2018)
check("ProBook 450 G8", extract_year("HP ProBook 450 G8", ""), 2021)
check("Latitude 7490", extract_year("Dell Latitude 7490 i5", ""), 2018)
check("Latitude 5520", extract_year("Dell Latitude 5520", ""), 2021)
check("Latitude 5540", extract_year("Dell Latitude 5540", ""), 2023)
check("XPS 13 9310", extract_year("Dell XPS 13 9310", ""), 2021)
check("XPS 15 9500", extract_year("Dell XPS 15 9500", ""), 2020)
check("Precision 5540", extract_year("Dell Precision 5540", ""), 2019)
check("MacBook Air M1", extract_year("MacBook Air M1 2020", ""), 2020)
check("MacBook Air M2", extract_year("MacBook Air M2 2022", ""), 2022)
check("MacBook Air M3", extract_year("MacBook Air M3 13", ""), 2024)
check("MacBook Pro 14 M3", extract_year("MacBook Pro 14 M3", ""), 2023)
check("MacBook Pro 13 M1", extract_year("MacBook Pro 13 M1", ""), 2020)
check("MacBook Pro 16 M1", extract_year("MacBook Pro 16 M1", ""), 2021)
check("MacBook Pro 2019 Intel", extract_year("MacBook Pro 13 2019", ""), 2019)
check("Galaxy Book3", extract_year("Samsung Galaxy Book3", ""), 2023)
check("Legion 5", extract_year("Lenovo Legion 5 15ACH6H", ""), 2020)
check("Y540", extract_year("Lenovo Legion Y540", ""), 2019)
check("год из описания", extract_year("Ноутбук Samsung", "куплен в 2022 году"), 2022)
check("цена — не год", extract_year("Ноутбук", "цена 2021 руб"), None)
check("по CPU i5-8250U", extract_year("Ноутбук", "", {"cpu": "i5-8250U"}), 2017)
check("по CPU i7-1165G7", extract_year("Ноутбук", "", {"cpu": "i7-1165G7"}), 2020)
check("по CPU ryzen 5 4500u", extract_year("Ноутбук", "", {"cpu": "ryzen 5 4500u"}), 2020)
check("по CPU ryzen 7 5800h", extract_year("Ноутбук", "", {"cpu": "ryzen 7 5800h"}), 2021)
check("по CPU ultra 7 155h", extract_year("Ноутбук", "", {"cpu": "ultra 7 155h"}), 2024)
check("по CPU m2", extract_year("Ноутбук", "", {"cpu": "m2"}), 2022)
check("нет данных", extract_year("Ноутбук в отличном состоянии", ""), None)
check("year_from_cpu пусто", year_from_cpu(""), None)
check("year_from_cpu pentium", year_from_cpu("pentium n5000"), None)
check("в списке годов 2026", "2026" in available_years(), True)
check("любой первый", available_years()[0], "любой")

ly = mk("Ноутбук в отличном состоянии", 30000, "короткое")
ly.specs = {}
ly.model_name = "ThinkPad T480"
apply_item_details(ly, {"description": "", "params": {}})
check("год после apply_item_details", ly.specs.get("year"), 2018)
check_true("год в specs_text", "2018 г." in ly.specs_text())

# ================================================================ TEXTNORM

print("== TEXTNORM: смешанные буквы-двойники ==")
from app.textnorm import smart_latinize
check("Intеl", smart_latinize("Intеl"), "Intel")
check("8 GВ", smart_latinize("8 GВ"), "8 GB")
check("IРS", smart_latinize("IРS"), "IPS")
check("русские слова не тронуты", smart_latinize("память экран"), "память экран")
check("смешанное предложение", smart_latinize("Тип экрана: IРS, сенсорный"),
      "Тип экрана: IPS, сенсорный")

desc_full = ("Характеристики: — Процессор: Intеl Соrе i5-8250U, 8-е поколение, "
             "4 ядра / 8 потоков, до 3.4 ГГц — Оперативная память: 8 GВ — "
             "Накопитель: SSD 256 GВ — Экран: 14\" Full НD — "
             "Разрешение: 1920 × 1080 — Тип экрана: IРS, сенсорный — "
             "Видеокарта: встроенная Intеl UНD Grарhiсs 620")
sf = extract_specs("Ноутбук в отличном состоянии", desc_full)
check("full desc: cpu", sf.get("cpu"), "Intel Core i5-8250U")
check("full desc: ram", sf.get("ram"), 8)
check("full desc: storage", sf.get("storage"), 256)
check("full desc: diagonal", sf.get("diagonal"), 14.0)
check("full desc: matrix", sf.get("matrix"), "ips")
check("full desc: resolution", sf.get("resolution"), "1920x1080")
check("full desc: gpu", sf.get("gpu"), "uhd 620")
check("full desc: year по cpu", extract_year("Ноутбук", desc_full, sf), 2017)
check("X1 Yoga Gen 3", extract_year("Lenovo ThinkPad X1 Yoga Gen 3 i5", ""), 2018)

# ================================================================ RESUME

print("== RESUME: кнопка «Продолжить запросы» ==")
import threading as _thr
import time as _tm2
c_res = AvitoClient(min_delay=0.01, max_delay=0.02)
c_res.warmup = lambda: None
c_res.resolve_city = lambda city: ("moskva", "Москва")
_calls = {"n": 0}


class _FakeResp:
    text = "<html></html>"


def _fake_get(url, timeout=30, retries=3, referer=None):
    _calls["n"] += 1
    if _calls["n"] == 1:
        raise AvitoBlockedError("блок")
    return _FakeResp()


c_res._get = _fake_get
c_res.parse_search_html = lambda html: ([], None)
_ev = _thr.Event()
_ev.set()
_t0 = _tm2.time()
_items = c_res.search(query="x", city="Москва", pages=1, resume=_ev)
check_true("resume пропускает паузу", _tm2.time() - _t0 < 8)
check("две попытки (блок + повтор)", _calls["n"], 2)
check("пустой результат", _items, [])

print("== BLOCK TYPE: капча vs блокировка IP ==")
_ip_html = "<html><head><title>Доступ ограничен: проблема с IP</title></head><body>x</body></html>"
_cap_html = "<html><head><title>Подтвердите, что вы не робот</title></head><body>captcha</body></html>"
check("IP-страница -> ip", AvitoClient.classify_block(_ip_html, 200), "ip")
check("капча-страница -> captcha", AvitoClient.classify_block(_cap_html, 200), "captcha")
check("обычная -> other", AvitoClient.classify_block("<html><head><title>Ноутбуки</title></head><body>ok</body></html>"), "other")
check("пустой 429 -> ip", AvitoClient.classify_block("", 429), "ip")

class _R:
    def __init__(self, code, text):
        self.status_code = code
        self.text = text

c_bt = AvitoClient(min_delay=0.01, max_delay=0.02)
c_bt.session.get = lambda *a, **k: _R(200, _ip_html)
try:
    c_bt._get("https://www.avito.ru/x")
    check("ip: исключение", "нет", "AvitoIpBlockError")
except AvitoIpBlockError:
    check("ip: AvitoIpBlockError", "ok", "ok")
except Exception as e:
    check("ip: исключение", type(e).__name__, "AvitoIpBlockError")
c_bt.pace_factor = 1.0
c_bt.session.get = lambda *a, **k: _R(200, _cap_html)
try:
    c_bt._get("https://www.avito.ru/x")
    check("captcha: исключение", "нет", "AvitoCaptchaError")
except AvitoCaptchaError:
    check("captcha: AvitoCaptchaError", "ok", "ok")
except Exception as e:
    check("captcha: исключение", type(e).__name__, "AvitoCaptchaError")

# сценарий поиска: капча -> открывается браузер и поиск продолжается
c_cap2 = AvitoClient(min_delay=0.01, max_delay=0.02)
c_cap2.warmup = lambda: None
c_cap2.resolve_city = lambda city: ("moskva", "Москва")
_st2 = {"browser": 0}


def _get_cap(url, timeout=30, retries=3, referer=None):
    raise AvitoCaptchaError("капча")


def _browser_ok(url, progress=None):
    _st2["browser"] += 1
    return "<html></html>"


c_cap2._get = _get_cap
c_cap2._fetch_browser = _browser_ok
c_cap2.parse_search_html = lambda html: ([], None)
c_cap2.search(query="x", city="Москва", pages=1)
check("капча: открылось окно браузера", _st2["browser"], 1)

# IP-блок: браузер НЕ открывается, а срабатывает ожидание/повтор
c_ip2 = AvitoClient(min_delay=0.01, max_delay=0.02)
c_ip2.warmup = lambda: None
c_ip2.resolve_city = lambda city: ("moskva", "Москва")
_st3 = {"browser": 0, "get": 0}


def _get_ip(url, timeout=30, retries=3, referer=None):
    _st3["get"] += 1
    if _st3["get"] == 1:
        raise AvitoIpBlockError("ip")
    return _FakeResp()


def _browser_no(url, progress=None):
    _st3["browser"] += 1
    return "<html></html>"


c_ip2._get = _get_ip
c_ip2._fetch_browser = _browser_no
c_ip2.parse_search_html = lambda html: ([], None)
_ev2 = _thr.Event()
_ev2.set()
c_ip2.search(query="x", city="Москва", pages=1, resume=_ev2)
check("IP-блок: браузер не открывался", _st3["browser"], 0)
check("IP-блок: был повтор запроса", _st3["get"], 2)

# ================================================================ PARTS

print("== PARTS: отсев запчастей и аксессуаров ==")

PART_CASES = [
    ("Ноутбук Lenovo ThinkPad T480 на запчасти", ""),
    ("Lenovo ThinkPad T440p (на разбор)", ""),
    ("Ноутбук ASUS X540, продам на запчасти", ""),
    ("Матрица ноутбука Lenovo ThinkPad T480 14\" FHD IPS", ""),
    ("Экран для ноутбука 15.6 FHD IPS", ""),
    ("Дисплей Lenovo 14 40 pin", ""),
    ("Клавиатура ноутбука HP Pavilion", ""),
    ("Корпус Lenovo G510", ""),
    ("Верхняя крышка ноутбука Lenovo", ""),
    ("Материнская плата Dell Inspiron 15", ""),
    ("Материнка Lenovo B590", ""),
    ("Аккумулятор для ноутбука Lenovo L11S6Y01", ""),
    ("Батарея ноутбука ASUS", ""),
    ("Блок питания для ноутбука 65W", ""),
    ("Зарядное устройство Lenovo 20V", ""),
    ("Кулер для ноутбука Dell", ""),
    ("Вентилятор ноутбука Lenovo", ""),
    ("Петли ноутбука Lenovo", ""),
    ("Шлейф матрицы Lenovo", ""),
    ("Тачпад HP", ""),
    ("Крышка ноутбука Acer", ""),
    ("SSD 512Gb для ноутбука", ""),
    ("Оперативная память для ноутбука 8Gb DDR4", ""),
    ("Док-станция Lenovo ThinkPad", ""),
    ("Сумка для ноутбука", ""),
    ("Чехол для ноутбука 15.6", ""),
    ("Защитная пленка для ноутбука 15.6", ""),
    ("Термопаста для ноутбука", ""),
    ("Охлаждающая подставка для ноутбука", ""),
    ("Продам ноутбуки и запчасти", ""),
    ("Запчасти для ноутбуков Lenovo, HP, Asus", ""),
    ("Остатки от ноутбука Lenovo", ""),
    ("Части ноутбука HP", ""),
    ("Детали ноутбука Asus", ""),
    ("Разбор ноутбуков", ""),
    ("Плата питания ноутбука", ""),
    ("Камера для ноутбука", ""),
    ("Веб-камера ноутбука", ""),
    ("Динамики ноутбука", ""),
    ("Разъём питания ноутбука", ""),
    ("Кнопка включения ноутбука", ""),
    ("Рамка матрицы ноутбука", ""),
    ("Процессор для ноутбука i5-8250U", ""),
    ("Стекло матрицы 15.6", ""),
    ("Новая матрица для ноутбука Lenovo", ""),
    ("Продам новую клавиатуру HP", ""),
    ("Б/у аккумулятор Lenovo", ""),
    ("Только матрица Lenovo 14\"", ""),
    ("Lenovo ThinkPad T480 i5 8/256",
     "Продаю только матрицу от этого ноутбука, 14 FHD IPS"),
    ("Lenovo ThinkPad T480 i5 8/256", "На запчасти, не включается."),
    ("Lenovo ThinkPad T480 i5 8/256",
     "Ноутбук без матрицы, продаю как есть."),
    ("Lenovo ThinkPad T480 i5 8/256",
     "Продам клавиатуру для Lenovo T480."),
    ("Ноутбук Lenovo ThinkPad T480",
     "Ноутбук не рабочий, продаю на запчасти или донор."),
    ("Ноутбук Lenovo ThinkPad T480",
     "Матрица от ноутбука Lenovo в идеальном состоянии"),
    ("Lenovo ThinkPad T480", "Осталась только матрица"),
    ("Lenovo ThinkPad T480", "Продается только клавиатура"),
    ("Lenovo ThinkPad T480", "Матрица продается отдельно"),
    ("Ноутбук Lenovo T480", "Только матрица, всё остальное продано"),
    ("Ноутбук Lenovo T480", "Продаю запчасти от ноутбука"),
    ("Ноутбук Lenovo T480", "Продаю материнскую плату для ноутбука"),
    ("Ноутбук Lenovo T480", "Продам оперативную память 8 гб"),
    ("Ноутбук Lenovo T480", "Продам SSD 512 гб"),
    ("Ноутбук Lenovo T480", "В продаже только аккумулятор"),
    ("Ноутбук Lenovo T480", "продам зарядное устройство для ноутбука"),
    ("Ноутбук Lenovo T480", "Продам корпус от ноутбука"),
    ("Ноутбук Lenovo T480", "Lenovo T480 на донора"),
    ("Ноутбук Lenovo T480", "продаю на детали"),
    ("Ноутбук Lenovo T480", "продаю на комплектующие"),
    ("Ноутбук Lenovo T480", "продаются запчасти"),
    ("Ноутбук Lenovo T480", "у него нет экрана"),
    ("Ноутбук Lenovo T480", "снята матрица"),
    ("Ноутбук Lenovo T480", "снял матрицу"),
    ("Ноутбук Lenovo T480", "без клавиатуры"),
    ("Ноутбук Lenovo T480", "Продаю, только матрица осталась"),
    ("Ноутбук Lenovo T480", "Продается матрица 15.6"),
    ("Ноутбук Lenovo T480", "В продаже матрица от Lenovo"),
    ("Ноутбук Lenovo T480", "Матрица отсутствует"),
    ("Ноутбук Lenovo T480", "Клавиатура отсутствует"),
]
for i, (t, d) in enumerate(PART_CASES):
    check_true(f"запчасть #{i}: {t[:30]}", is_part_listing(t, d))
    check_true(f"причина запчасти #{i}", bool(part_reason(t, d)))

KEEP_CASES = [
    ("Ноутбук Lenovo ThinkPad T480 i5-8250U 16ГБ 256ГБ SSD 14\" IPS FHD",
     "Матрица IPS без битых пикселей, клавиатура в отличном состоянии, "
     "аккумулятор держит 5 часов, блок питания в комплекте."),
    ("Ноутбук Dell Latitude 5490 i5 8/256",
     "Продаю ноутбук, не на запчасти. На запчасти не предлагать. "
     "Запчасти не нужны."),
    ("Ноутбук ASUS VivoBook 15 R5-3500U 8/512",
     "Заменил матрицу на новую IPS, клавиатура с подсветкой, аккумулятор "
     "новый. В подарок сумка для ноутбука."),
    ("Ноутбук Lenovo Legion 5 Ryzen 5 16/512 RTX 3060",
     "Продаётся целиком, по запчастям не продаю."),
    ("Ноутбук HP Pavilion g6 i3 8/500, на запчасти не продаётся, всё работает",
     ""),
    ("Ноутбук Acer Aspire 5 i5 16GB SSD512",
     "Оригинальные запчасти, менял только термопасту."),
    ("Ноутбук Lenovo ThinkPad X220 i5 8/256, состояние б/у",
     "Есть родное зарядное устройство."),
    ("Ноутбук MacBook Air M1 2020 8/256",
     "Аккумулятор 89%, матрица без царапин, клавиатура как новая."),
    ("Lenovo IdeaPad 3 15 i3 8/256", ""),
    ("Ноутбук Samsung NP350 i3 8/500 (нет зарядки)", ""),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продаю без блока питания, всё работает."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Ноутбук без аккумулятора, работает от сети."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Петли целые, динамики работают, тачпад исправен, корпус без сколов."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "В комплекте мышь и сумка для ноутбука."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Не продаю на запчасти, только целиком."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Ни в коем случае не на запчасти."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "На запчасти не сдаю, не разбираю."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Не рассматриваю как запчасти."),
    ("Ноутбук Lenovo T480 i5 8/256", "Запчасти не нужны, не пишите."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Только не на запчасти, всё работает."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Ноутбук на запчасти не нужен, продаю целиком."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Матрица продаётся только вместе с ноутбуком."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Не продаю матрицу отдельно."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Матрица не продаётся отдельно."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "В комплекте есть только зарядное устройство."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Только матрица без царапин, всё остальное тоже в идеале."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Нет битых пикселей, матрица IPS, клавиатура родная."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Без матрицы не останетесь — экран отличный."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "На оригинальных запчастях, всё родное."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Запчасти для ноутбука оригинальные, всё работает."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Менял запчасти: клавиатуру и аккумулятор."),
    ("Ноутбук Lenovo T480 i5 8/256", "Не разбираю на запчасти."),
    ("Ноутбук Lenovo T480 i5 8/256", "Отдам только с сумкой."),
    ("Ноутбук + зарядка Lenovo T480 i5 8/256",
     "Продаю ноутбук, зарядное устройство в подарок."),
    ("Игровой ноутбук ASUS TUF F15 i5 16/512 RTX 3050",
     "Экран 144 Гц, клавиатура с подсветкой."),
    ("Новый ноутбук Lenovo IdeaPad 3 15 i3 8/256",
     "Чехол в комплекте."),
    ("Продам ноутбук Lenovo ThinkPad T480 i5 16/256",
     "Сумка для ноутбука в подарок."),
    ("Lenovo ThinkPad T480 i5-8350U 16GB 512GB SSD",
     "Аккумулятор новый, кулер чистый, петли целые."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продаю ноутбук, отдам зарядку в подарок."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Отдам зарядное устройство в подарок."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продаю срочно новый ноутбук с матрицей OLED."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Купил новую матрицу для ноутбука, всё отлично."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Установил новую клавиатуру для ноутбука."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Запчасти для ноутбука не нужны."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Ноутбук продается, матрица IPS, клавиатура с подсветкой."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продается срочно, торг возможен. Матрица в идеале."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продается вместе с сумкой для ноутбука."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Зарядное устройство продается отдельно."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Пленка на экране, защитная наклейка."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Верхняя крышка без царапин, нижняя как новая."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Термопаста заменена, кулер почищен."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Есть всё необходимое: зарядка, мышь, сумка."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Запчасти не продаю, только целиком."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Ноутбук не разбираю, запчасти не продаю."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продам ноутбук, в подарок мышь и сумка для ноутбука."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Продается только сам ноутбук, зарядка отдельно."),
    ("Ноутбук Lenovo T480 i5 8/256",
     "Без матрицы не оставит — экран новый."),
]
for i, (t, d) in enumerate(KEEP_CASES):
    check(f"не запчасть #{i}: {t[:30]}", part_reason(t, d), None)

# фильтрация списка объявлений целиком
_l1 = mk("Ноутбук Lenovo T480 i5 8/256", 30000)
_l2 = mk("Матрица Lenovo T480 14 FHD", 5000)
_l3 = mk("Ноутбук ASUS X540 i3 8/256", 15000, "не на запчасти")
_l4 = mk("Lenovo T480", 25000, "на запчасти, не включается")
_l1.id, _l2.id, _l3.id, _l4.id = 101, 102, 103, 104
_laptops, _parts = filter_laptop_listings([_l1, _l2, _l3, _l4])
check("filter: ноутбуков", [l.id for l in _laptops], [101, 103])
check("filter: запчастей", [l.id for l in _parts], [102, 104])

# ================================================================ БРАУЗЕРНЫЙ РЕЖИМ

print("== BROWSER MODE: запасной системный браузер ==")


class _FakePw:
    def __init__(self, handler):
        outer = self

        class _Chromium:
            def launch(self, **opts):
                return handler(opts)

        self.chromium = _Chromium()


_bcalls = []


def _pw_ok(opts):
    _bcalls.append(opts)
    return "bundled-browser"


_b, _name = launch_playwright_chromium(
    _FakePw(_pw_ok), {"headless": False}, fallbacks=[])
check("browser: встроенный Chromium", (_b, _name),
      ("bundled-browser", "Playwright Chromium"))
check("browser: headless=False передан", _bcalls[0].get("headless"), False)

_bcalls.clear()


def _pw_fallback(opts):
    _bcalls.append(opts)
    if "executable_path" in opts:
        return "system-browser"
    raise RuntimeError("Executable doesn't exist ... playwright install")


_b, _name = launch_playwright_chromium(
    _FakePw(_pw_fallback), {"headless": False},
    fallbacks=[("Google Chrome", "/fake/chrome")])
check("browser: запасной системный браузер", (_b, _name),
      ("system-browser", "Google Chrome"))
check("browser: путь к Chrome передан",
      _bcalls[-1].get("executable_path"), "/fake/chrome")

_bcalls.clear()


def _pw_channel(opts):
    _bcalls.append(opts)
    if opts.get("channel") == "msedge":
        return "edge-browser"
    raise RuntimeError("no browser")


_b, _name = launch_playwright_chromium(
    _FakePw(_pw_channel), {"headless": False}, fallbacks=[])
check("browser: канал msedge", (_b, _name), ("edge-browser", "msedge"))

_bcalls.clear()


def _pw_fail(opts):
    _bcalls.append(opts)
    raise RuntimeError("Executable doesn't exist ... playwright install")


try:
    launch_playwright_chromium(
        _FakePw(_pw_fail), {"headless": False},
        fallbacks=[("Microsoft Edge", "/fake/msedge")])
    check("browser: ошибка при отсутствии браузеров", "нет исключения", "AvitoError")
except AvitoError as exc:
    msg = str(exc)
    check_true("browser: понятная ошибка", "не смог открыть браузер" in msg)
    check_true("browser: подсказка про Chrome/Edge",
               "Chrome" in msg and "Edge" in msg)
    check_true("browser: подсказка playwright install chromium",
               "playwright install chromium" in msg)

check_true("browser: текст подсказки не пустой",
           len(browser_mode_no_browser_message()) > 50)

# chromium_browsers(): только chromium-семейство и только существующие файлы
_orig_browsers = browser_registry.BROWSERS
try:
    _tb = [
        BrowserInfo(key="t1", title="TestChrome", family="chromium",
                    binary_paths=(sys.executable,), config_candidates=(),
                    proc_names=()),
        BrowserInfo(key="t2", title="TestFirefox", family="firefox",
                    binary_paths=(sys.executable,), config_candidates=(),
                    proc_names=()),
        BrowserInfo(key="t3", title="MissingChromium", family="chromium",
                    binary_paths=("/nonexistent/no-such-browser",),
                    config_candidates=(), proc_names=()),
    ]
    browser_registry.BROWSERS = _tb
    _cr = browser_registry.chromium_browsers()
    check("chromium_browsers: найден только Chrome",
          [(t, os.path.basename(p)) for t, p in _cr],
          [("TestChrome", os.path.basename(sys.executable))])
finally:
    browser_registry.BROWSERS = _orig_browsers


# ================================================================ JSON SEARCH

print("== AVITO JSON: поиск через /web/1/js/items ==")
import json as _json
import urllib.parse as _urlparse

_loc = AvitoClient._parse_slocations(
    {"result": {"locations": [
        {"names": {"1": "Москва и МО"}, "id": 107620},
        {"names": {"1": "Москва"}, "id": 637640},
    ]}}, "Москва")
check("slocations: id Москвы", _loc.get("id"), 637640)
check("slocations: имя", _loc.get("name"), "Москва")

_ju = AvitoClient._json_url(637640, "thinkpad", 20000, 30000, True, 2)
_q = _urlparse.parse_qs(_urlparse.urlparse(_ju).query)
check("json url: путь", _urlparse.urlparse(_ju).path, "/web/1/js/items")
check("json url: locationId", _q.get("locationId"), ["637640"])
check("json url: categoryId", _q.get("categoryId"), ["98"])
check("json url: query", _q.get("query"), ["thinkpad"])
check("json url: priceMin", _q.get("priceMin"), ["20000"])
check("json url: priceMax", _q.get("priceMax"), ["30000"])
check("json url: частные user=1", _q.get("user"), ["1"])
check("json url: page", _q.get("page"), ["2"])

_json_item = {
    "id": 12345, "title": "Ноутбук Lenovo ThinkPad T480",
    "urlPath": "/moskva/noutbuki/12345", "priceDetailed": {"value": 30000},
    "description": "Отличный ноутбук", "images": [], "iva": {},
}
_jl, _jt = AvitoClient._parse_json_search(
    {"catalog": {"items": [_json_item]}, "totalCount": 1500})
check("json parse: объявлений", len(_jl), 1)
check("json parse: цена", _jl[0].price, 30000)
check("json parse: totalCount", _jt, 1500)


class _JsonResp:
    def __init__(self, payload):
        self.status_code = 200
        self.text = _json.dumps(payload, ensure_ascii=False)
        self.headers = {"content-type": "application/json; charset=utf-8"}

    def json(self):
        return _json.loads(self.text)


c_js = AvitoClient(min_delay=0.01, max_delay=0.02)
c_js.warmup = lambda: None


def _resolve_js(city):
    c_js._city_location_id = 637640
    return "moskva", "Москва"


c_js.resolve_city = _resolve_js
_js_urls = []


def _fake_json_get(url, timeout=30, retries=3, referer=None):
    _js_urls.append(url)
    pg = 2 if "page=2" in url else 1
    it = dict(_json_item)
    it["id"] = 1000 + pg
    it["urlPath"] = f"/moskva/noutbuki/{1000 + pg}"
    return _JsonResp({"catalog": {"items": [it]}, "totalCount": 1500})


c_js._get = _fake_json_get
_js_events = []
_js_res = c_js.search(
    query="thinkpad", city="Москва", pages=2,
    on_page=lambda items, page, last, total: _js_events.append(
        (page, last, len(items), items[0].id, total)))
check("json search: вернулось 2 объявления", len(_js_res), 2)
check("json search: 2 страницы запрошены", len(_js_urls), 2)
check_true("json search: URL JSON-эндпоинта",
           all("/web/1/js/items" in u for u in _js_urls))
check("json search: on_page вызван 2 раза", len(_js_events), 2)
check("json search: первая страница сразу", _js_events[0][:4], (1, 2, 1, 1001))
check("json search: вторая страница", _js_events[1][:4], (2, 2, 1, 1002))
check("json search: total передан", _js_events[0][4], 1500)

# ================================================================ YEARWEB

print("== YEARWEB: поиск года на внешних сайтах ==")
import app.yearweb as _yw
import tempfile as _tf3

_orig_http = _yw._http_json
_orig_cache_path = _yw.CACHE_PATH
_orig_cache = _yw._CACHE
_orig_misses = set(_yw._MISSES)
_td3 = _tf3.TemporaryDirectory()
_yw.CACHE_PATH = os.path.join(_td3.name, "laptop_years.json")
_yw._CACHE = None
_yw._MISSES.clear()

_http_log = []


def _fake_http(url, params, timeout=5.0):
    _http_log.append((url, dict(params)))
    if "laptopmedia.com" in url:
        q = (params.get("search") or "").lower()
        if "t480" in q:
            return [
                {"date": "2018-05-14",
                 "title": {"rendered": "The new Lenovo ThinkPad T480 business series – prices, specs"}},
                {"date": "2018-05-14",
                 "title": {"rendered": "The new Lenovo ThinkPad T480s business series – prices, specs"}},
            ]
        if "elitebook 840 g8" in q:
            return [
                {"date": "2021-08-09",
                 "title": {"rendered": "Inside HP EliteBook 840 G8 – disassembly and upgrade options"}},
                {"date": "2021-01-13",
                 "title": {"rendered": "[Specs, Info and Prices] HP’s lightest laptop ever is the EliteBook 840 Aero G8"}},
            ]
        if "vivobook 15" in q:
            return [
                {"date": "2022-07-07",
                 "title": {"rendered": "[Comparison] ASUS VivoBook 15 (F1500) vs VivoBook 15 F515 (X515)"}},
                {"date": "2020-09-10",
                 "title": {"rendered": "ASUS VivoBook 15 X515EA full review and specs"}},
            ]
        if "latitude 7490" in q:
            return []
        return []
    if "wikipedia.org" in url:
        if params.get("list") == "search":
            q = (params.get("srsearch") or "").lower()
            if "latitude" in q:
                return {"query": {"search": [{"title": "Dell Latitude"}]}}
            return {"query": {"search": []}}
        if params.get("prop") == "extracts":
            if params.get("titles") == "Dell Latitude":
                return {"query": {"pages": {"1": {"extract":
                    "==== 2017 ====   ==== 7480 ====   ==== 2018 ====   "
                    "==== 7490 ====   The Dell Latitude 7490 was released."}}}}
            return {"query": {"pages": {}}}
    return {}


_yw._http_json = _fake_http
check("yearweb: T480 -> 2018",
      _yw.lookup_year("ThinkPad T480", "Ноутбук Lenovo ThinkPad T480 i5 16/512"),
      2018)
check("yearweb: кэш сохранён", os.path.exists(_yw.CACHE_PATH), True)
_n_before = len(_http_log)
check("yearweb: повтор из кэша без запросов",
      _yw.lookup_year("ThinkPad T480", "Lenovo ThinkPad T480"), 2018)
check("yearweb: лишних запросов нет", len(_http_log), _n_before)
check("yearweb: EliteBook 840 G8 -> 2021",
      _yw.lookup_year("EliteBook 840 G8", "HP EliteBook 840 G8 i7 16/512"),
      2021)
check("yearweb: сравнительные статьи не берём",
      _yw.lookup_year("VivoBook 15", "ASUS VivoBook 15 X515EA i5 8/256"),
      2020)
check("yearweb: Wikipedia fallback Latitude 7490",
      _yw.lookup_year("Latitude 7490", "Dell Latitude 7490 i5 8/256"), 2018)
check("yearweb: пустая модель -> None", _yw.lookup_year("—", "Ноутбук"), None)
check("yearweb: Aero G8 не путается с 840 G8",
      _yw.lookup_year("EliteBook 840 G8", "HP EliteBook 840 Aero G8 i7"), None)

# apply_item_details: год из параметров Авито и из процессора в параметрах
lh1 = mk("Ноутбук в отличном состоянии", 30000, "")
apply_item_details(lh1, {"description": "",
                         "params": {"Год выпуска": "2021"}})
check("год из параметров Авито", lh1.specs.get("year"), 2021)
lh2 = mk("Ноутбук в отличном состоянии", 30000, "")
apply_item_details(lh2, {"description": "короткое",
                         "params": {"Процессор": "Intel Core i5-1135G7",
                                    "Диагональ экрана": "14"}})
check("год из процессора в параметрах", lh2.specs.get("year"), 2020)

_yw._http_json = _orig_http
_yw.CACHE_PATH = _orig_cache_path
_yw._CACHE = _orig_cache
_yw._MISSES = _orig_misses
_td3.cleanup()

# ================================================================ 1.4: риски
print("== RISKS: проверка объявлений ==")
from app import risks as _risks_mod

def _rl(i=1, **kw):
    l = Listing(id=i, title="Ноутбук Lenovo ThinkPad T480 i5 16/512",
                url=f"https://www.avito.ru/x/{i}", price=35000,
                old_price=None, discount_percent=None,
                description="Отличный ноутбук, всё работает, без царапин, "
                            "не на запчасти. Экран 14 IPS, батарея держит "
                            "5 часов, куплен в магазине, есть чек. " * 2,
                images=["a", "b", "c", "d", "e"], location="Москва",
                address="", date_text="1 день назад", seller_name="Иван",
                seller_rating=4.9, seller_reviews=15, is_company=False)
    l.specs = {"cpu": "i5-8250U", "gpu": "uhd 620", "ram": 16,
               "storage": 512, "diagonal": 14.0}
    l.model_key = "t480"; l.model_name = "T480"
    l.market_price = 38000; l.deviation = 8.0; l.group_count = 5
    for k, v in kw.items():
        setattr(l, k, v)
    return l

_rg = _rl()
_rr = _risks_mod.assess_listing_risk(_rg, _risks_mod.build_risk_context([_rg]))
check("risk: хорошее объявление чистое", _rr.level, "clean")
check("risk: чистое без флагов", len(_rr.flags), 0)

_rneg = _rl(description="Всё работает, царапин нет, трещин нет, "
                        "не на запчасти, ремонт не требуется. Без предоплаты, "
                        "оплата при получении. Экран IPS, батарея держит.")
_rr = _risks_mod.assess_listing_risk(_rneg)
check_true("risk: отрицания не дают дефектов",
           not any(f.code in ("defects", "cosmetic_defects", "prepay")
                   for f in _rr.flags))

_rbad = _rl(images=["a"], description="Срочно! Нужна предоплата на карту, "
            "пишите в телеграм t.me/x. Не включается, экран разбит. "
            "Китайская копия.", price=10000, market_price=40000,
            deviation=75.0)
_rr = _risks_mod.assess_listing_risk(_rbad)
_codes = {f.code for f in _rr.flags}
check("risk: высокий риск", _rr.level, "high")
check_true("risk: мало фото", any("Мало фото" in f.text for f in _rr.flags))
check_true("risk: предоплата", "prepay" in _codes)
check_true("risk: подделка", "fake" in _codes)
check_true("risk: дефекты", "defects" in _codes)
check_true("risk: слишком низкая цена", "too_cheap" in _codes)
check_true("risk: контакты вне Авито", "offsite" in _codes)

_ro = _rl()
_rr = _risks_mod.assess_listing_risk(_ro, _risks_mod.build_risk_context([_ro]))
check("risk: пустое описание", any(f.code == "no_description"
                                    for f in _risks_mod.assess_listing_risk(
                                        _rl(description="")) .flags), True)

_rs = [_rl(i, seller_name="ТехноМир", is_company=True,
           description="Ноутбуки в наличии, trade-in, оптом, под заказ, "
                       "менеджер поможет.")
       for i in (1, 2, 3, 4)]
_ctx = _risks_mod.build_risk_context(_rs)
_rr = _risks_mod.assess_listing_risk(_rs[0], _ctx)
check("risk: перекуп распознан", _rr.reseller, True)
check_true("risk: флаг перекупа есть",
           any(f.code == "reseller" and "перекупа" in f.text
               for f in _rr.flags))
check_true("risk: несколько объявлений продавца",
           "4 объявления" in next(f.text for f in _rr.flags
                                   if f.code == "reseller"))

# ================================================================ 1.4: мультигород
print("== SEARCH: несколько городов ==")
import json as _json14
class _JsonResp14:
    def __init__(self, payload):
        self.status_code = 200
        self._p = payload
        self.text = _json14.dumps(payload)
        self.headers = {"content-type": "application/json"}
    def json(self):
        return self._p
_cm = AvitoClient(min_delay=0.001, max_delay=0.002)
_cm.warmup = lambda: None
_locmap = {"Москва": (1, "moskva"), "Казань": (2, "kazan")}
def _resolve14(city):
    _cm._city_location_id, _slug = _locmap[city]
    return _slug, city
_cm.resolve_city = _resolve14
_cm_urls = []
_cm.progress = []
def _get14(url, timeout=30, retries=3, referer=None):
    _cm_urls.append(url)
    lid = 1 if "locationId=1" in url else 2
    pg = 1 if "page=1" in url else 2
    items = [{"id": 100 + lid, "title": f"Ноутбук {lid}",
              "urlPath": f"/x/{100 + lid}",
              "priceDetailed": {"value": 30000}, "description": "ок",
              "images": []}]
    if pg == 2:
        items = [{"id": 200 + lid, "title": f"Ноутбук {lid} 2",
                  "urlPath": f"/x/{200 + lid}",
                  "priceDetailed": {"value": 31000}, "description": "ок",
                  "images": []}]
    if lid == 2 and pg == 1:
        items.append({"id": 101, "title": "Общий дубль",
                      "urlPath": "/x/101",
                      "priceDetailed": {"value": 20000},
                      "description": "ок", "images": []})
    return _JsonResp14({"catalog": {"items": items}, "totalCount": 4})
_cm._get = _get14
_cm_events = []
_cm_res = _cm.search(query="x", city="Москва, Казань", pages=2,
                     progress=lambda *a: _cm.progress.append(a),
                     on_page=lambda *a: _cm_events.append(a))
check("multi: 4 запроса страниц", len(_cm_urls), 4)
check_true("multi: Москва запрошена",
           any("locationId=1" in u and "page=2" in u for u in _cm_urls))
check_true("multi: Казань запрошена",
           any("locationId=2" in u and "page=2" in u for u in _cm_urls))
check("multi: дубль убран, всего 4", sorted(l.id for l in _cm_res),
      [101, 102, 201, 202])
check("multi: город проставлен", all(l.location for l in _cm_res), True)
check_true("multi: в прогрессе названия городов",
           any("Москва (1/2)" in m for m, _, _ in _cm.progress)
           and any("Казань (2/2)" in m for m, _, _ in _cm.progress))
check("multi: on_page вызван 4 раза", len(_cm_events), 4)

# ================================================================ 1.4: экспорт
print("== EXPORT: CSV / XLSX / HTML ==")
import tempfile as _temp14, zipfile as _zip14
import xml.etree.ElementTree as _ET14
from app.export import export_csv as _exp_csv, export_html as _exp_html
from app.export import export_xlsx as _exp_xlsx
_td14 = _temp14.TemporaryDirectory()
_tpath = _td14.name
_eitems = [_rl(1), _rl(2, seller_name="ТехноМир", is_company=True,
                       description="Предоплата на карту, не включается, "
                                   "в наличии, trade-in, оптом.",
                       images=[], price=15000, market_price=40000,
                       deviation=62.5)]
_eitems[0].model_name = "T480"
_eitems[0].url = "https://www.avito.ru/x/1?a=1&b=2"
_eitems[0].description = "Описание с <тегами> & амперсандом"
_eitems[1].model_name = "Legion 5"
_ep_csv = os.path.join(_tpath, "r.csv")
_ep_html = os.path.join(_tpath, "r.html")
_ep_xlsx = os.path.join(_tpath, "r.xlsx")
check("export: csv строк", _exp_csv(_ep_csv, _eitems), 2)
check("export: html строк", _exp_html(_ep_html, _eitems,
                                      meta={"query": "t480 <x>",
                                            "city": "Москва, Казань"}), 2)
check("export: xlsx строк", _exp_xlsx(_ep_xlsx, _eitems), 2)
_ercsv = open(_ep_csv, encoding="utf-8-sig").read()
check_true("export: csv содержит риски",
           "Признаки риска" in _ercsv and "перекупа" in _ercsv
           and "Фото отсутствуют" in _ercsv)
_erhtml = open(_ep_html, encoding="utf-8").read()
check_true("export: html экранирует теги",
           "&lt;тегами&gt; &amp; амперсандом" in _erhtml)
check_true("export: html содержит риски",
           "🔴 Высокий" in _erhtml and "t480 &lt;x&gt;" in _erhtml)
with _zip14.ZipFile(_ep_xlsx) as _z14:
    _names = _z14.namelist()
    _okxml = True
    for _n in _names:
        try:
            _ET14.fromstring(_z14.read(_n))
        except Exception:
            _okxml = False
    _sheet = _z14.read("xl/worksheets/sheet1.xml").decode("utf-8")
    _rels = _z14.read("xl/worksheets/_rels/sheet1.xml.rels").decode("utf-8")
    check_true("export: xlsx XML корректен", _okxml)
    check_true("export: xlsx гиперссылки", "External" in _rels
               and "https://www.avito.ru/x/1?a=1&amp;b=2" in _rels)
    check_true("export: xlsx риски", "Высокий риск" in _sheet)
_td14.cleanup()

# ================================================================ 1.4: обновления
print("== UPDATES: проверка версий ==")
from app.updates import parse_version as _pv14, is_newer as _in14
from app.updates import check_latest_release as _clr14
check("updates: parse v1.4", _pv14("v1.4"), (1, 4))
check("updates: parse 1.4.2", _pv14("1.4.2"), (1, 4, 2))
check("updates: 1.3 не новее 1.4", _in14("v1.3", "1.4"), False)
check("updates: 1.5 новее 1.4", _in14("v1.5", "1.4"), True)
check("updates: 1.10 новее 1.9", _in14("1.10", "1.9"), True)
class _UR14:
    def __init__(self, code, data):
        self.status_code = code
        self._d = data
    def json(self):
        return self._d
_res14 = _clr14("1.4", http_get=lambda *a, **k: _UR14(
    200, {"tag_name": "v1.5", "html_url": "https://example/rel",
          "name": "Avito Hunter 1.5"}))
check("updates: новая версия найдена",
      _res14 and _res14.get("version"), "1.5")
check("updates: текущая версия игнорируется",
      _clr14("1.5", http_get=lambda *a, **k: _UR14(
          200, {"tag_name": "v1.5", "html_url": "x"})), None)
check("updates: ошибка сети игнорируется",
      _clr14("1.4", http_get=lambda *a, **k: _UR14(500, {})), None)

print()
print(f"ИТОГО: {PASS} прошло, {FAIL} упало")
if FAILED:
    print("Упавшие:", FAILED)
sys.exit(1 if FAIL else 0)
