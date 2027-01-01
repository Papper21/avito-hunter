"""Проверка объявлений на риски и признаки перекупа/магазина.

Модуль не ходит в сеть: анализирует всё, что уже есть в объявлении
(фото, описание, цену, продавца, рыночную цену и другие объявления
текущей выдачи). Возвращает понятные флаги с пояснениями.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

LEVEL_LABELS = {
    "high": "Высокий риск",
    "medium": "Средний риск",
    "low": "Низкий риск",
    "clean": "Явных признаков риска не найдено",
}

LEVEL_SHORT = {
    "high": "🔴 Высокий",
    "medium": "🟡 Средний",
    "low": "🔵 Низкий",
    "clean": "✅ Чисто",
}

SEVERITY_ICONS = {"high": "🔴", "medium": "🟡", "low": "🔵"}


@dataclass
class RiskFlag:
    """Один найденный признак риска."""

    severity: str       # high | medium | low
    code: str
    text: str
    weight: int = 0


@dataclass
class RiskAssessment:
    """Итоговая оценка риска объявления."""

    score: int = 0
    level: str = "clean"
    flags: list[RiskFlag] = field(default_factory=list)
    reseller: bool = False
    photo_count: int = 0
    description_length: int = 0

    @property
    def label(self) -> str:
        return LEVEL_LABELS.get(self.level, self.level)

    @property
    def short_label(self) -> str:
        base = LEVEL_SHORT.get(self.level, self.level)
        return f"{base} ({self.score})" if self.level != "clean" else base

    @property
    def headline(self) -> str:
        if self.level == "clean":
            return "✅ Явных признаков риска не найдено"
        icon = SEVERITY_ICONS.get(self.level, "•")
        return f"{icon} {self.label} ({self.score}/100)"

    @property
    def reasons(self) -> list[str]:
        return [f.text for f in self.flags]


# --- шаблоны описания -------------------------------------------------------

_PREPAY_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"предоплат\w*|аванс\w*|оплат\w*\s+наперёд|оплата\s+наперед|"
    r"перевод\w*\s+на\s+карт\w*|перевест\w*\s+на\s+карт\w*|"
    r"только\s+перевод\w*|оплата\s+до\s+отправки|"
    r"отправ\w*\s+после\s+оплаты|сначала\s+оплата|"
    r"100\s*%\s*оплат\w*|полная\s+оплата|"
    r"переведу\s+на\s+карт\w*|скин\w*\s+деньги"
    r")"
)

_OFFSITE_RE = re.compile(
    r"(?i)(?:https?://\S+|www\.\S+|t\.me/\S+|wa\.me/\S+|"
    r"whatsapp|ватсап|телеграм|telegram|\bвк\b|"
    r"звоните\s+по\s+номеру|"
    r"(?<![\d+])(?:\+7|8)[\s\-()]*\d{3}[\s\-()]*\d{3}"
    r"[\s\-]*\d{2}[\s\-]*\d{2}(?!\d))"
)

_FAKE_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"китайск\w*\s+копи\w*|реплик\w*|подделк\w*|не\s+оригинал\w*|"
    r"копи\w*\s+(?:apple|iphone|macbook|ipad|ноутбук\w*)|"
    r"аналог\w*\s+(?:apple|iphone|macbook)|муляж\w*"
    r")"
)

_GRAVE_DEFECT_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"не\s+работает|не\s+включается|не\s+заряжается|не\s+загружается|"
    r"не\s+держит(?:\s+заряд)?|не\s+читает|не\s+видит|"
    r"неисправ\w*|разбит\w*|треснул\w*|залит\w*|утоплен\w*|"
    r"на\s+запчасти|под\s+восстановление|требует\s+ремонта|"
    r"(?:батарея|аккумулятор)\s+не\s+держит|"
    r"битые\s+пиксели|пятна\s+на\s+экране|полосы\s+на\s+экране|"
    r"не\s+держит\s+крышк\w*|"
    r"нет\s+изображения|нет\s+звука|не\s+ловит\s+сеть|"
    r"перегревается|выключается\s+сам"
    r")"
)

_COSMETIC_DEFECT_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"трещин\w*|царапин\w*|скол\w*|вмятин\w*|"
    r"потёртост\w*|потертост\w*|потёрт\w*|потерт\w*|"
    r"пятн\w*|засвет\w*|люфт\w*|потёрт\w*|"
    r"потрёпанн\w*|потрепанн\w*"
    r")"
)

_COMPLETENESS_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"нет\s+(?:зарядк\w*|зарядного|блока\s+питания|коробки|"
    r"документов|чека|комплекта)|"
    r"без\s+(?:зарядк\w*|зарядного|блока\s+питания|коробки|документов)"
    r")"
)

_RESELLER_DESC_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"наш\s+магазин|магазин\s+(?:техник\w*|электроник\w*|ноутбук\w*)|"
    r"салон\s+(?:связи|техник\w*)|trade[\-\s]?in|трейд[\-\s]?ин|"
    r"выкуп\w*|комиссион\w*|в\s+наличии|оптом|под\s+заказ|"
    r"менеджер\w*|юридическ\w+\s+лиц\w*|\bип\b|"
    r"гарантия\s+магазина|большой\s+выбор|поставк\w*|перекуп\w*|"
    r"несколько\s+(?:единиц|штук|моделей)"
    r")"
)

_SELLER_SHOP_RE = re.compile(
    r"(?i)(?<![а-яёa-z])(?:"
    r"магазин\w*|салон\w*|сервис\w*|центр\w*|техно\w*|"
    r"компьютер\w*|ноутбук\w*|digital|store|shop|trade|"
    r"выкуп\w*|лавк\w*|маркет\w*|техник\w*|гаджет\w*|"
    r"it[\-\s]?store|пк[\s\-]?shop"
    r")"
)

_NEG_BEFORE_RE = re.compile(
    r"(?:^|[^\w])(?:без|нет|не|не\s+было|не\s+имеет|не\s+имеются|"
    r"не\s+под|не\s+на)\s+(?:[а-яёa-z]+\s+){0,2}$",
    re.IGNORECASE,
)
_NEG_AFTER_RE = re.compile(
    r"^\s*(?:нет|отсутств\w*|не\s+(?:было|обнаруж\w*|наблюда\w*|"
    r"имеет\w*|имеются))",
    re.IGNORECASE,
)


def _snippet(value: str, limit: int = 45) -> str:
    value = " ".join(str(value).split())
    if len(value) > limit:
        return value[:limit - 1].rstrip() + "…"
    return value


def _negated(text: str, start: int, end: int, matched: str) -> bool:
    """Проверить отрицание рядом с найденным словом («без царапин»)."""
    low = matched.lower()
    if low.startswith("не ") or low.startswith("нет "):
        return False
    before = text[max(0, start - 34):start].lower()
    if _NEG_BEFORE_RE.search(before):
        return True
    after = text[end:end + 26].lower()
    if _NEG_AFTER_RE.match(after):
        return True
    # «царапин и сколов нет» — отрицание после перечисления
    if re.search(r"\b(?:царапин|трещин|скол\w*|вмятин|дефектов|"
                 r"неисправностей|потёртостей)\b", low):
        if re.search(r"\bнет\b", after):
            return True
    return False


def _find_phrases(text: str, regex: re.Pattern) -> list[str]:
    out: list[str] = []
    for m in regex.finditer(text or ""):
        matched = " ".join(m.group(0).split())
        if not matched:
            continue
        if regex is not _FAKE_RE and _negated(text, m.start(), m.end(),
                                               matched):
            continue
        key = matched.lower()
        if key not in [x.lower() for x in out]:
            out.append(matched)
    return out


def _find_offsite(text: str) -> list[str]:
    out: list[str] = []
    for m in _OFFSITE_RE.finditer(text or ""):
        matched = " ".join(m.group(0).split()).rstrip(".,;:!?)]")
        if "avito.ru" in matched.lower():
            continue
        if matched.lower() not in [x.lower() for x in out]:
            out.append(matched)
    return out


def _norm_seller(name: str) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip().lower())


def _plural_ads(n: int) -> str:
    n = abs(int(n))
    if 11 <= n % 100 <= 14:
        return "объявлений"
    return {1: "объявление", 2: "объявления", 3: "объявления",
            4: "объявления"}.get(n % 10, "объявлений")


def _plural_models(n: int) -> str:
    n = abs(int(n))
    if 11 <= n % 100 <= 14:
        return "моделей"
    return {1: "модель", 2: "модели", 3: "модели",
            4: "модели"}.get(n % 10, "моделей")


def build_risk_context(listings=None) -> dict:
    """Собрать статистику по продавцам для поиска перекупов."""
    seller_counts: dict[str, int] = {}
    seller_models: dict[str, set] = {}
    seen_ids: set[int] = set()
    for l in listings or []:
        lid = getattr(l, "id", 0) or 0
        if lid:
            if lid in seen_ids:
                continue
            seen_ids.add(lid)
        key = _norm_seller(getattr(l, "seller_name", ""))
        if not key:
            continue
        seller_counts[key] = seller_counts.get(key, 0) + 1
        mk = (getattr(l, "model_key", "") or
              getattr(l, "model_name", "") or
              getattr(l, "title", ""))
        seller_models.setdefault(key, set()).add(str(mk).lower())
    return {
        "seller_counts": seller_counts,
        "seller_models": seller_models,
    }


def assess_listing_risk(listing, context: dict | None = None
                        ) -> RiskAssessment:
    """Оценить риск объявления по всем доступным данным."""
    context = context or {}
    flags: list[RiskFlag] = []
    reseller_reasons: list[str] = []
    reseller = False

    def add(severity: str, code: str, text: str, weight: int | None = None):
        if any(f.code == code for f in flags):
            return
        if weight is None:
            weight = {"high": 30, "medium": 15, "low": 5}.get(severity, 5)
        flags.append(RiskFlag(severity, code, text, weight))

    title = str(getattr(listing, "title", "") or "")
    desc = str(getattr(listing, "description", "") or "")
    details = getattr(listing, "_details_data", None) or {}
    params = details.get("params") if isinstance(details, dict) else None
    try:
        params_text = "\n".join(f"{k}: {v}" for k, v in (params or {}).items())
    except Exception:
        params_text = ""
    text = "\n".join(x for x in (title, desc, params_text) if x)
    low_text = text.lower()

    # --- фото
    images = [u for u in (getattr(listing, "images", None) or []) if u]
    photo_count = len(images)
    if photo_count == 0:
        add("medium", "no_photos",
            "Фото отсутствуют — сложно оценить состояние и комплектацию", 20)
    elif photo_count == 1:
        add("medium", "few_photos",
            "Мало фото (1 шт.) — попросите дополнительные снимки", 15)
    elif photo_count == 2:
        add("medium", "few_photos",
            "Мало фото (2 шт.) — попросите дополнительные снимки", 10)
    elif photo_count == 3:
        add("low", "few_photos",
            "Немного фото (3 шт.) — по фото сложно оценить все детали", 4)

    # --- описание
    desc_len = len(desc.strip())
    if desc_len == 0:
        add("medium", "no_description",
            "Описание отсутствует — состояние и комплектация не раскрыты", 15)
    elif desc_len < 40:
        add("low", "short_description",
            f"Очень короткое описание ({desc_len} симв.) — попросите "
            f"подробности у продавца", 5)
    else:
        letters = [ch for ch in desc if ch.isalpha()]
        if len(letters) >= 20:
            upper = sum(1 for ch in letters if ch.isupper())
            if upper / len(letters) > 0.7:
                add("low", "caps_description",
                    "Описание написано заглавными буквами — признак "
                    "спама или небрежности", 3)

    # --- предоплата / перевод (высокий риск)
    prepay = _find_phrases(text, _PREPAY_RE)
    if prepay:
        add("high", "prepay",
            "Требуется предоплата/перевод — высокий риск мошенничества: "
            + ", ".join(f"«{_snippet(x, 30)}»" for x in prepay[:3]), 35)

    # --- подделка / реплика
    fake = _find_phrases(text, _FAKE_RE)
    if fake:
        add("high", "fake",
            "Возможна подделка/реплика: "
            + ", ".join(f"«{_snippet(x, 30)}»" for x in fake[:3]), 35)

    # --- контакты и ссылки вне Авито
    offsite = _find_offsite(text)
    if offsite:
        add("medium", "offsite",
            "В описании есть контакты или ссылки вне Авито — будьте "
            "осторожны: " + ", ".join(f"«{_snippet(x, 32)}»"
                                      for x in offsite[:3]), 15)

    # --- дефекты и неисправности
    grave = _find_phrases(text, _GRAVE_DEFECT_RE)
    if grave:
        add("high", "defects",
            "В описании указаны серьёзные дефекты: "
            + ", ".join(f"«{_snippet(x, 30)}»" for x in grave[:4]), 25)
    cosmetic = _find_phrases(text, _COSMETIC_DEFECT_RE)
    if cosmetic:
        shown = [x for x in cosmetic
                 if not any(x.lower() in g.lower() for g in grave)]
        if shown:
            add("medium", "cosmetic_defects",
                "В описании упомянуты дефекты/износ: "
                + ", ".join(f"«{_snippet(x, 30)}»" for x in shown[:4]), 10)
    complete = _find_phrases(text, _COMPLETENESS_RE)
    if complete:
        add("low", "incomplete",
            "Неполный комплект: "
            + ", ".join(f"«{_snippet(x, 30)}»" for x in complete[:3]), 5)

    # --- цена относительно рынка
    price = getattr(listing, "price", 0) or 0
    market = getattr(listing, "market_price", None)
    deviation = float(getattr(listing, "deviation", 0) or 0)
    if price <= 0:
        add("low", "no_price", "Цена не указана", 5)
    if market:
        if deviation >= 60:
            add("high", "too_cheap",
                f"Цена на {deviation:.0f}% ниже рынка — слишком низкая: "
                f"возможен обман или скрытые дефекты", 25)
        elif deviation >= 30:
            add("medium", "cheap",
                f"Цена на {deviation:.0f}% ниже рынка — проверьте причину "
                f"(дефекты, комплектация, продавец)", 12)
    discount = getattr(listing, "discount_percent", None)
    if discount and discount >= 70:
        add("low", "big_discount",
            f"Заявлена очень большая скидка ({discount}%) — старая цена "
            f"могла быть завышена", 4)

    # --- характеристики
    specs = getattr(listing, "specs", None) or {}
    known_specs = sum(1 for k in ("cpu", "gpu", "ram", "storage", "diagonal")
                      if specs.get(k))
    if known_specs == 0:
        add("low", "no_specs",
            "Характеристики не распознаны — уточните конфигурацию "
            "у продавца", 4)

    # --- признаки перекупа / магазина
    is_company = bool(getattr(listing, "is_company", False))
    seller_name = str(getattr(listing, "seller_name", "") or "").strip()
    if is_company:
        reseller_reasons.append("продавец — компания/магазин (по данным Авито)")
    name_hits = _find_phrases(seller_name, _SELLER_SHOP_RE)
    if name_hits:
        reseller_reasons.append(
            "название продавца похоже на магазин: «"
            + _snippet(seller_name, 35) + "»")
    desc_hits = _find_phrases(desc, _RESELLER_DESC_RE)
    if desc_hits:
        reseller_reasons.append(
            "в описании: " + ", ".join(f"«{_snippet(x, 28)}»"
                                       for x in desc_hits[:3]))
    seller_key = _norm_seller(seller_name)
    counts = context.get("seller_counts") or {}
    seller_count = int(counts.get(seller_key, 0)) if seller_key else 0
    if seller_count >= 2:
        models = (context.get("seller_models") or {}).get(seller_key) or set()
        extra = (f" ({len(models)} {_plural_models(len(models))})"
                 if len(models) > 1 else "")
        reseller_reasons.append(
            f"у продавца {seller_count} {_plural_ads(seller_count)} "
            f"в этой выдаче{extra}")
    if reseller_reasons:
        reseller = True
        strong = is_company and seller_count >= 4 or seller_count >= 6
        severity = "high" if strong else "medium"
        weight = 25 if strong else min(20, 8 + 4 * len(reseller_reasons))
        add(severity, "reseller",
            "Похоже на перекупа/магазин: " + "; ".join(reseller_reasons[:4]),
            weight)

    # --- рейтинг и отзывы продавца
    reviews = getattr(listing, "seller_reviews", None)
    rating = getattr(listing, "seller_rating", None)
    if reviews is not None:
        try:
            rv = int(reviews)
        except (TypeError, ValueError):
            rv = None
        if rv == 0:
            add("low", "no_reviews",
                "У продавца 0 отзывов — нет истории сделок", 5)
        elif rv is not None and 0 < rv < 3:
            add("low", "few_reviews",
                f"Мало отзывов у продавца ({rv}) — проверьте профиль", 3)
    if rating is not None:
        try:
            rt = float(rating)
        except (TypeError, ValueError):
            rt = None
        if rt is not None and rt < 4.0:
            add("medium", "low_rating",
                f"Низкий рейтинг продавца: {rt:g}", 10)
    if not seller_name and not is_company:
        add("low", "no_seller", "Продавец не указан", 3)

    flags.sort(key=lambda f: SEVERITY_ORDER.get(f.severity, 9))
    score = min(100, sum(f.weight for f in flags))
    if any(f.severity == "high" for f in flags) or score >= 60:
        level = "high"
    elif any(f.severity == "medium" for f in flags) or score >= 20:
        level = "medium"
    elif flags:
        level = "low"
    else:
        level = "clean"
    return RiskAssessment(
        score=score,
        level=level,
        flags=flags,
        reseller=reseller,
        photo_count=photo_count,
        description_length=desc_len,
    )
