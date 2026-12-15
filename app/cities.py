"""Определение города (слаг Авито) по названию.

Основной механизм — таблица крупных городов + транслитерация.
Дополнительно можно резолвить через API Авито (slocations), см. avito.py.
"""

import re

# Город -> URL-слаг на Авито (проверенные/стандартные слагы)
CITIES = {
    "москва": "moskva",
    "санкт-петербург": "sankt-peterburg",
    "питер": "sankt-peterburg",
    "спб": "sankt-peterburg",
    "новосибирск": "novosibirsk",
    "екатеринбург": "ekaterinburg",
    "казань": "kazan",
    "нижний новгород": "nizhniy_novgorod",
    "челябинск": "chelyabinsk",
    "самара": "samara",
    "омск": "omsk",
    "ростов-на-дону": "rostov-na-donu",
    "уфа": "ufa",
    "красноярск": "krasnoyarsk",
    "воронеж": "voronezh",
    "пермь": "perm",
    "волгоград": "volgograd",
    "краснодар": "krasnodar",
    "саратов": "saratov",
    "тюмень": "tyumen",
    "тольятти": "tolyatti",
    "ижевск": "izhevsk",
    "барнаул": "barnaul",
    "ульяновск": "ulyanovsk",
    "иркутск": "irkutsk",
    "хабаровск": "habarovsk",
    "ярославль": "yaroslavl",
    "владивосток": "vladivostok",
    "махачкала": "makhachkala",
    "томск": "tomsk",
    "оренбург": "orenburg",
    "кемерово": "kemerovo",
    "новокузнецк": "novokuznetsk",
    "рязань": "ryazan",
    "астрахань": "astrakhan",
    "набережные челны": "naberezhnye_chelny",
    "пенза": "penza",
    "липецк": "lipetsk",
    "киров": "kirov",
    "чебоксары": "cheboksary",
    "тула": "tula",
    "калининград": "kaliningrad",
    "курск": "kursk",
    "севастополь": "sevastopol",
    "сочи": "sochi",
    "ставрополь": "stavropol",
    "тверь": "tver",
    "магнитогорск": "magnitogorsk",
    "иваново": "ivanovo",
    "брянск": "bryansk",
    "белгород": "belgorod",
    "сургут": "surgut",
    "владимир": "vladimir",
    "архангельск": "arhangelsk",
    "чита": "chita",
    "симферополь": "simferopol",
    "смоленск": "smolensk",
    "волжский": "volzhskiy",
    "курган": "kurgan",
    "орёл": "orel",
    "орел": "orel",
    "череповец": "cherepovets",
    "вологда": "vologda",
    "саранск": "saransk",
    "владикавказ": "vladikavkaz",
    "якутск": "yakutsk",
    "мурманск": "murmansk",
    "подольск": "podolsk",
    "тамбов": "tambov",
    "грозный": "groznyy",
    "стерлитамак": "sterlitamak",
    "петрозаводск": "petrozavodsk",
    "кострома": "kostroma",
    "нижневартовск": "nizhnevartovsk",
    "таганрог": "taganrog",
    "сыктывкар": "syktyvkar",
    "комсомольск-на-амуре": "komsomolsk-na-amure",
    "нальчик": "nalchik",
    "братск": "bratsk",
    "нижнекамск": "nizhnekamsk",
    "дзержинск": "dzerzhinsk",
    "орск": "orsk",
    "ангарск": "angarsk",
    "химки": "himki",
    "энгельс": "engels",
    "благовещенск": "blagoveshchensk",
    "королёв": "korolyov",
    "королев": "korolyov",
    "псков": "pskov",
    "бийск": "bijsk",
    "прокопьевск": "prokopyevsk",
    "балаково": "balakovo",
    "рыбинск": "rybinsk",
    "армавир": "armavir",
    "люберцы": "lyubertsy",
    "мытищи": "mytishchi",
    "новороссийск": "novorossiysk",
    "сызрань": "syzran",
    "златоуст": "zlatoust",
    "шахты": "shahty",
    "великий новгород": "velikiy_novgorod",
    "новгород": "velikiy_novgorod",
    "каменск-уральский": "kamensk-uralskiy",
    "ессентуки": "essentuki",
    "кисловодск": "kislovodsk",
    "пятигорск": "pyatigorsk",
    "минеральные воды": "mineralnye_vody",
    "анапа": "anapa",
    "геленджик": "gelendzhik",
    "елец": "elets",
    "йошкар-ола": "yoshkar-ola",
    "петропавловск-камчатский": "petropavlovsk-kamchatskiy",
    "южно-сахалинск": "yuzhno-sahalinsk",
    "магадан": "magadan",
    "норильск": "norilsk",
    "абакан": "abakan",
    "кызыл": "kyzyl",
    "горно-алтайск": "gorno-altaysk",
    "улан-удэ": "ulan-ude",
    "элиста": "elista",
    "черкесск": "cherkessk",
    "майкоп": "maykop",
    "назрань": "nazran",
    "октябрьский": "oktyabrskiy",
    "новочебоксарск": "novocheboksarsk",
    "альметьевск": "almetevsk",
    "березники": "berezniki",
    "миасс": "miass",
    "нерюнгри": "neryungri",
    "бузулук": "buzuluk",
    "коломна": "kolomna",
    "балашиха": "balashiha",
    "домодедово": "domodedovo",
    "сергиев посад": "sergiev_posad",
    "раменское": "ramenskoe",
    "долгопрудный": "dolgoprudnyy",
    "жуковский": "zhukovskiy",
    "пушкино": "pushkino",
    "одинцово": "odintsovo",
    "красногорск": "krasnogorsk",
    "хотьково": "hotkovo",
    "климовск": "klimovsk",
    "электросталь": "elektrostal",
    "ногинск": "noginsk",
    "орехово-зуево": "orehovo-zuevo",
    "щёлково": "schyolkovo",
    "щелково": "schyolkovo",
    "серпухов": "serpuhov",
    "воскресенск": "voskresensk",
    "егорьевск": "egoryevsk",
    "клин": "klin",
    "дмитров": "dmitrov",
    "солнечногорск": "solnechnogorsk",
    "истра": "istra",
    "наро-фоминск": "naro-fominsk",
    "чехов": "chehov",
    "ступа": "stupino",
    "ступино": "stupino",
    "кашира": "kashira",
    "луховицы": "luhovitsy",
    "зарайск": "zaraysk",
    "шатура": "shatura",
}

# Красивый список городов для выпадающего меню (самые популярные)
POPULAR_CITIES = [
    "Москва", "Санкт-Петербург", "Новосибирск", "Екатеринбург", "Казань",
    "Нижний Новгород", "Челябинск", "Самара", "Омск", "Ростов-на-Дону",
    "Уфа", "Красноярск", "Воронеж", "Пермь", "Волгоград", "Краснодар",
    "Саратов", "Тюмень", "Тольятти", "Ижевск", "Барнаул", "Ульяновск",
    "Иркутск", "Хабаровск", "Ярославль", "Владивосток", "Томск",
    "Оренбург", "Кемерово", "Новокузнецк", "Рязань", "Астрахань",
    "Набережные Челны", "Пенза", "Липецк", "Киров", "Чебоксары", "Тула",
    "Калининград", "Курск", "Севастополь", "Сочи", "Ставрополь", "Тверь",
    "Магнитогорск", "Иваново", "Брянск", "Белгород", "Сургут", "Владимир",
    "Архангельск", "Чита", "Симферополь", "Смоленск", "Вологда", "Курган",
    "Саранск", "Владикавказ", "Якутск", "Мурманск", "Тамбов", "Грозный",
]

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def normalize_name(name: str) -> str:
    """Нижний регистр, убрать лишние пробелы."""
    return re.sub(r"\s+", " ", (name or "").strip().lower())


def transliterate(name: str) -> str:
    """Транслитерация русского названия в слаг (как на Авито)."""
    slug = []
    for ch in name.lower():
        if ch in _TRANSLIT:
            slug.append(_TRANSLIT[ch])
        elif ch == " ":
            slug.append("_")
        elif ch in "abcdefghijklmnopqrstuvwxyz0123456789-":
            slug.append(ch)
    slug = re.sub(r"[^a-z0-9_-]", "", "".join(slug))
    slug = re.sub(r"_+", "_", slug)
    slug = slug.strip("_")
    return slug


def resolve_slug(city: str) -> str:
    """Получить слаг Авито по названию города."""
    name = normalize_name(city)
    if not name:
        raise ValueError("Введите название города")
    if name in CITIES:
        return CITIES[name]
    slug = transliterate(name)
    if not slug:
        raise ValueError(f"Не удалось распознать город «{city}». "
                         f"Попробуйте написать по-другому.")
    return slug


def all_city_names() -> list[str]:
    """Все города из таблицы красивыми именами (популярные — первыми)."""
    names: list[str] = []
    seen: set[str] = set()
    for name in POPULAR_CITIES:  # уже красивые имена
        if name and name.lower() not in seen:
            seen.add(name.lower())
            names.append(name)
    for key in sorted(CITIES):
        display = key.title()  # «санкт-петербург» -> «Санкт-Петербург»
        if display and display.lower() not in seen:
            seen.add(display.lower())
            names.append(display)
    return names


# полный список городов для выпадающего поиска (вычисляется один раз)
ALL_CITIES = all_city_names()
