"""Каталог: серии по брендам и основные модели по сериям.

Используется для выпадающих списков в интерфейсе: выбрал бренд -> серию ->
программа предлагает список популярных моделей этой серии.
"""

SERIES_BY_BRAND = {
    "Lenovo": ["Любая", "ThinkPad", "IdeaPad", "Legion", "Yoga", "ThinkBook", "LOQ"],
    "HP": ["Любая", "EliteBook", "ProBook", "Pavilion", "Victus", "Omen", "Spectre",
           "Envy", "ZBook"],
    "Dell": ["Любая", "Latitude", "XPS", "Inspiron", "Precision", "Vostro", "Alienware"],
    "ASUS": ["Любая", "VivoBook", "ZenBook", "ROG", "TUF", "ExpertBook", "ProArt"],
    "Acer": ["Любая", "Aspire", "Nitro", "Predator", "Swift", "Extensa", "TravelMate"],
    "MSI": ["Любая", "Katana", "GF", "Modern", "Prestige", "Raider", "Stealth", "Creator"],
    "Gigabyte": ["Любая", "Aorus", "G5", "G6", "G7"],
    "Aorus": ["Любая", "X3", "X5", "X7", "X9", "15G", "15P", "17G", "17X"],
    "Alienware": ["Любая", "m16", "m18", "x14", "x16", "Area-51"],
    "Apple": ["Любая", "MacBook Air", "MacBook Pro"],
    "Huawei": ["Любая", "MateBook"],
    "Honor": ["Любая", "MagicBook"],
    "Samsung": ["Любая", "Galaxy Book"],
}

# серия -> основные модели (строки-подсказки для поля «Модель»)
MODELS_BY_SERIES = {
    # --- Lenovo ---
    "ThinkPad": [
        "T480", "T480s", "T490", "T490s", "T495", "T14", "T14s", "T15", "T16",
        "T440", "T440s", "T450", "T460", "T460s", "T470", "T470s",
        "X1 Carbon", "X1 Yoga", "X1 Extreme", "X1 Nano",
        "X220", "X230", "X240", "X250", "X260", "X270", "X280", "X390", "X13",
        "L14", "L15", "L480", "L490", "L540", "L570",
        "E14", "E15", "E480", "E490", "E580", "E590",
        "P1", "P14s", "P15", "P15s", "P16", "P50", "P51", "P52", "P53", "W541",
    ],
    "IdeaPad": [
        "3", "5", "7", "100", "110", "320", "330", "520", "530", "330S",
        "Slim 3", "Slim 5", "Gaming 3", "L340", "Duet", "Flex 5", "C340",
    ],
    "Legion": ["5", "5 Pro", "5i", "7", "7i", "3", "Slim 5", "Slim 7", "Y520", "Y530", "Y540", "Y7000"],
    "Yoga": ["7", "9", "Slim 7", "Slim 6", "530", "C740", "C930", "260", "370", "6"],
    "ThinkBook": ["13", "14", "15", "14p", "16p", "Plus", "14 G2", "15 G2", "14 G4"],
    "LOQ": ["15", "16", "15IRH", "15IAX9", "16IRX9"],
    # --- HP ---
    "EliteBook": [
        "840", "850", "830", "820", "845", "855", "840 G3", "840 G4", "840 G5",
        "840 G6", "840 G7", "840 G8", "840 G9", "840 G10", "850 G5", "850 G6",
        "850 G7", "850 G8", "830 G5", "830 G6", "830 G7", "1040", "1030",
        "840 x360", "X360", "Folio",
    ],
    "ProBook": [
        "430", "440", "450", "445", "455", "470", "640", "650",
        "440 G5", "440 G6", "440 G7", "440 G8", "450 G5", "450 G6", "450 G7",
        "450 G8", "450 G9", "450 G10", "430 G7", "430 G8",
    ],
    "Pavilion": ["14", "15", "17", "Gaming 15", "Gaming 16", "Aero 13", "x360", "14 x360", "15 x360"],
    "Victus": ["15", "16", "15-fa0", "16-d0", "16-r0"],
    "Omen": ["15", "16", "17", "16-b0", "16-wf0", "15-en0", "17-ck0"],
    "Spectre": ["13", "14", "15", "x360 13", "x360 14", "x360 15"],
    "Envy": ["13", "14", "15", "17", "x360 13", "x360 15"],
    "ZBook": ["15", "17", "Firefly 14", "Firefly 15", "Studio 15", "Power 15", "Create 15"],
    # --- Dell ---
    "Latitude": [
        "7280", "7290", "7380", "7390", "7400", "7420", "7440", "7480", "7490",
        "5400", "5401", "5410", "5420", "5480", "5490", "5500", "5510", "5520",
        "5530", "5540", "5580", "3500", "3510", "3520", "E7470", "E7450", "E5440",
        "E6420", "E6430", "E7240", "E7250",
    ],
    "XPS": ["13", "15", "17", "9300", "9310", "9320", "9340", "9350", "9360",
            "9370", "9500", "9520", "9530", "9550", "13 Plus", "15 9500", "17 9700", "9720"],
    "Inspiron": ["13", "14", "15", "17", "3501", "3511", "3520", "3515",
                 "15 3000", "15 5000", "15 7000", "14 5000", "14 3000",
                 "16 7620", "16 Plus", "5410", "5510", "5570"],
    "Precision": ["3510", "3520", "3560", "5540", "5520", "5530", "5550",
                  "7510", "7520", "7540", "7730", "M4800", "M6800"],
    "Vostro": ["3400", "3500", "3510", "5410", "5510", "14 3000", "15 3000",
               "13 5310", "16 5620", "15 3510"],
    "Alienware": ["m15", "m16", "m17", "m18", "x14", "x15", "x16", "x17",
                  "Area-51", "15 R3", "17 R4", "15 R4"],
    # --- ASUS ---
    "VivoBook": ["14", "15", "16", "17", "16X", "S14", "S15", "Pro 15",
                 "X515", "X513", "X1502", "X1605", "Go 15", "Flip 14"],
    "ZenBook": ["13", "14", "15", "OLED", "UX3402", "UX3405", "UX425", "UM425",
                "14 OLED", "13 OLED", "Pro 14", "Duo 14", "Flip 13"],
    "ROG": ["Strix G15", "Strix G17", "Strix G16", "Strix SCAR 15", "Strix SCAR 17",
            "Zephyrus G14", "Zephyrus G15", "Zephyrus G16", "Zephyrus M16",
            "Flow X13", "Flow X16", "Strix G18", "Zephyrus Duo"],
    "TUF": ["Gaming F15", "Gaming F17", "Gaming A15", "Gaming A17",
            "Dash F15", "Dash F17", "Gaming A16", "Gaming F16"],
    "ExpertBook": ["B1", "B9", "B5", "P1", "P2", "B1400", "B1500", "B9400"],
    "ProArt": ["Studiobook 16", "Studiobook 14", "Studiobook Pro 16",
               "Studiobook Pro 14", "P16", "P14"],
    # --- Acer ---
    "Aspire": ["3", "5", "7", "A315", "A515", "A517", "Lite 5", "Vero 14",
               "Vero 15", "5 A515", "3 A315", "E5", "V15", "V17", "Nitro Lite"],
    "Nitro": ["5", "7", "V15", "V16", "5 Pro", "5 Lite", "5 AN515", "5 AN517", "Lite 16"],
    "Predator": ["Helios 300", "Helios 16", "Helios 16 Neo", "Helios 18",
                 "Triton 300", "Triton 500", "Helios Neo 16", "21X", "PH315", "PH317"],
    "Swift": ["3", "5", "7", "X", "Go 14", "Edge 14", "SF314", "SF315",
              "1", "3 SF314", "5 SF514", "X SF514"],
    "Extensa": ["15", "14", "215", "EX215", "EX254", "EX2519"],
    "TravelMate": ["P2", "P4", "B5", "B1", "P214", "P215", "Spin P2", "Spin P4"],
    # --- MSI ---
    "Katana": ["GF66", "GF76", "15", "17", "15 Gaming", "17 Gaming", "15 B13V", "17 B13V"],
    "GF": ["GF63", "GF63 Thin", "GF65", "GF65 Thin", "GF66", "GF76", "GF75", "GF72"],
    "Modern": ["14", "15", "14 C12M", "15 B12M", "14 E14", "15 A10M"],
    "Prestige": ["14", "15", "14 Evo", "14 A12M", "15 A12M", "16 AI Evo"],
    "Raider": ["GE66", "GE76", "GE68", "GE78", "GE75", "GE70"],
    "Stealth": ["15M", "17M", "15", "16 AI Studio", "17 A12M", "15 A12M"],
    "Creator": ["Z16", "M16", "Z17", "15M", "17M"],
    # --- Gigabyte / Aorus / Alienware (серии-модели) ---
    "Aorus": ["15", "17", "15 XE4", "15 XE5", "15P", "15G", "17G", "17X", "16X"],
    "G5": ["G5", "G5 KF", "G5 GE", "G5 MF", "G5 GD"],
    "G6": ["G6", "G6 KF", "G6 MF", "G6 XE"],
    "G7": ["G7", "G7 KF", "G7 MF", "G7 GE"],
    "X3": ["X3", "X3 Plus", "X3 Pro"],
    "X5": ["X5", "X5 v6", "X5 v8"],
    "X7": ["X7", "X7 DT", "X7 Pro"],
    "X9": ["X9", "X9 Pro"],
    "15G": ["15G", "15G XE5"],
    "15P": ["15P", "15P XD"],
    "17G": ["17G", "17G XE5"],
    "17X": ["17X", "17X XE5"],
    "m16": ["m16", "m16 R1", "m16 R2"],
    "m18": ["m18", "m18 R1", "m18 R2"],
    "x14": ["x14", "x14 R1", "x14 R2"],
    "x16": ["x16", "x16 R1", "x16 R2"],
    "Area-51": ["Area-51m", "Area-51m R2", "m15 R7"],
    # --- Apple ---
    "MacBook Air": ["M1", "M2", "M3", "M4", "2020", "2019", "2018", "2017",
                    "2015", "13", "15", "11"],
    "MacBook Pro": ["13", "14", "15", "16", "M1", "M2", "M3", "M4",
                    "14 M1 Pro", "14 M2 Pro", "14 M3", "14 M3 Pro", "14 M4",
                    "16 M1 Pro", "16 M1 Max", "16 M2 Max", "16 M3 Max",
                    "2019", "2018", "2017", "2015", "2020"],
    # --- Huawei / Honor / Samsung ---
    "MateBook": ["D14", "D15", "D16", "14", "16", "X Pro", "13", "E", "B5",
                 "D14 2021", "D15 2021", "14s", "16s", "X Pro 2022"],
    "MagicBook": ["X14", "X15", "X16", "14", "15", "16", "Pro", "X16 Plus",
                  "X14 Plus", "14 2022", "15 2022", "X16 2023", "X14 2023"],
    "Galaxy Book": ["Book2", "Book3", "Book4", "Go", "Pro", "Pro 360", "Flex",
                    "Flex 2", "Book2 360", "Book3 Pro", "Book3 15", "Book4 Pro",
                    "Book4 Edge", "Odyssey"],
}


def models_for(brand: str, series: str) -> list[str]:
    """Список основных моделей для выбранных бренда и серии."""
    series = (series or "").strip()
    if series and series not in ("Любая", ""):
        return list(MODELS_BY_SERIES.get(series, []))
    # серия «Любая» — собираем модели всех серий этого бренда
    brand = (brand or "").strip()
    out: list[str] = []
    seen: set[str] = set()
    for s in SERIES_BY_BRAND.get(brand, []):
        if s == "Любая":
            continue
        for m in MODELS_BY_SERIES.get(s, []):
            if m.lower() not in seen:
                seen.add(m.lower())
                out.append(m)
    return out
