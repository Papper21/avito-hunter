"""Клиент Авито: поиск ноутбуков и разбор страниц поиска.

Данные берутся из страницы поиска https://www.avito.ru/{город}/noutbuki —
в HTML встроен JSON-блок <script type="mime/invalid" data-mfe-state="true">,
в котором лежат все объявления (цена, старая цена, фото, описание, продавец).

Защита от бана: паузы между страницами, повторные попытки, понятные ошибки.
Если requests блокируют — есть «браузерный режим» (Playwright), где капчу
можно решить руками в открывшемся окне браузера.
"""

import html as _html
import json
import os
import random
import re
import threading
import time
from collections import deque

import requests
from bs4 import BeautifulSoup

try:
    from curl_cffi import requests as _curl_requests  # type: ignore
except Exception:
    _curl_requests = None

from .cities import resolve_slug
from .models import Listing

LAPTOP_CATEGORY_ID = 98


class _JsonUnavailable(Exception):
    """JSON-эндпоинт недоступен — вернёмся к HTML-поиску."""

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
              "image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Upgrade-Insecure-Requests": "1",
    "Referer": "https://www.avito.ru/",
    "Sec-Ch-Ua": '"Chromium";v="131", "Not_A Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Dest": "document",
}

BASE_URL = "https://www.avito.ru"

# признак блокировки
_BLOCK_MARKERS = ("доступ ограничен", "проблема с ip", "captcha", "антиробот",
                  "доступ к сайту", "проверка безопасности", "firewall",
                  "решите капчу")
_IP_BLOCK_MARKERS = ("доступ ограничен", "проблема с ip", "firewall")
_CAPTCHA_MARKERS = ("captcha", "капча", "не робот", "роботом",
                    "подтвердите, что вы", "проверка безопасности")

# скрипт с данными объявлений (атрибуты могут идти в любом порядке)
_STATE_RE = re.compile(
    r"<script[^>]*data-mfe-state[^>]*>(.*?)</script>", re.DOTALL
)

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class AvitoError(Exception):
    """Базовая ошибка клиента."""


class AvitoBlockedError(AvitoError):
    """Авито ограничил доступ (капча/блокировка IP)."""


class AvitoCaptchaError(AvitoBlockedError):
    """Авито просит решить капчу (лечится вручную в браузере)."""


class AvitoIpBlockError(AvitoBlockedError):
    """Авито заблокировал IP-адрес."""


def _playwright_install_cmd() -> str:
    """Команда установки Chromium для Playwright (для подсказки)."""
    if os.name == "nt":
        return r"python\python.exe -m playwright install chromium"
    return "playwright install chromium"


def browser_mode_no_browser_message() -> str:
    """Понятная подсказка, если браузерный режим не смог открыть браузер."""
    return (
        "Браузерный режим не смог открыть браузер.\n\n"
        "Не найден ни Chromium от Playwright, ни системный браузер "
        "(Google Chrome, Chromium, Microsoft Edge, Яндекс Браузер и др.).\n\n"
        "Что делать:\n"
        "• Установите Google Chrome или Microsoft Edge — программа сама "
        "будет открывать его в браузерном режиме.\n"
        "• Либо один раз выполните в папке программы:\n"
        f"   {_playwright_install_cmd()}\n\n"
        "Для входа в Авито кнопкой «👤 Войти в Авито» браузерный режим "
        "не нужен — там используется ваш обычный браузер."
    )


def launch_playwright_chromium(p, launch_opts: dict, fallbacks=None):
    """Запустить браузер для браузерного режима.

    Сначала пробуем Chromium, скачанный для Playwright. Если его нет
    (типичная ситуация на Windows — не выполняли `playwright install
    chromium`), автоматически запускаем установленный системный
    Chromium-браузер (Chrome, Edge, Chromium и т.д.) через Playwright.

    Возвращает (browser, название_браузера). Если ничего не запустилось —
    понятная ошибка AvitoError.
    """
    try:
        return p.chromium.launch(**launch_opts), "Playwright Chromium"
    except Exception:
        pass
    if fallbacks is None:
        try:
            from .browsers import chromium_browsers
            fallbacks = chromium_browsers()
        except Exception:
            fallbacks = []
    for title, exe in fallbacks:
        try:
            opts = dict(launch_opts)
            opts["executable_path"] = exe
            return p.chromium.launch(**opts), title
        except Exception:
            continue
    # крайний случай — стандартные каналы Playwright
    for channel in ("msedge", "chrome"):
        try:
            opts = dict(launch_opts)
            opts["channel"] = channel
            return p.chromium.launch(**opts), channel
        except Exception:
            continue
    raise AvitoError(browser_mode_no_browser_message())


class AvitoClient:
    """HTTP-клиент Авито с парсингом поисковой выдачи."""

    def __init__(self, min_delay: float = 2.5, max_delay: float = 4.5,
                 proxy: str | None = None):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.proxy = None
        self.session = self._make_http_session()
        self.session.headers.update(HEADERS)
        if proxy:
            self.set_proxy(proxy)
        self._warmed = False
        self._city_location_id: int | None = None
        self._city_cache: dict[str, tuple[str, str, int | None]] = {}
        # вежливый лимитер: паузы между ЛЮБЫМИ запросами к Авито,
        # включая новые поиски подряд
        self.max_per_minute = 8
        self.pace_factor = 1.0
        self._last_req = 0.0
        self._req_times: deque = deque()
        self._req_lock = threading.Lock()
        # карточки объявлений грузятся чаще и параллельно (но с отдельным
        # мягким лимитером), чтобы «Уточнить характеристики» не ждал минутами
        self.item_min_delay = 0.45
        self.item_max_delay = 0.85
        self.item_max_per_minute = 45
        self._item_last_req = 0.0
        self._item_req_times: deque = deque()
        self._item_lock = threading.Lock()
        self._tls = threading.local()
        self._session_version = 0

    @staticmethod
    def _make_http_session():
        """Сессия с TLS/HTTP2-отпечатком Chrome (curl_cffi), если доступна."""
        if _curl_requests is not None:
            try:
                return _curl_requests.Session(impersonate="chrome")
            except Exception:
                pass
        return requests.Session()

    def _iter_session_cookies(self):
        """Кук-джар в виде списка Cookie (поддерживает requests и curl_cffi)."""
        try:
            jar = getattr(self.session.cookies, "jar", None)
            if jar is not None:
                return list(jar)
            return list(self.session.cookies)
        except Exception:
            return []

    # -------------------------------------------------------------- лимитер

    def _polite_wait(self):
        """Выдержать человеческую паузу перед запросом к Авито."""
        now = time.time()
        base = random.uniform(self.min_delay, self.max_delay) * self.pace_factor
        wait = self._last_req + base - now
        while self._req_times and now - self._req_times[0] > 60:
            self._req_times.popleft()
        if len(self._req_times) >= self.max_per_minute:
            wait = max(wait, self._req_times[0] + 60 - now
                       + random.uniform(1, 3))
        if wait > 0:
            time.sleep(wait)

    def _note_request(self):
        self._last_req = time.time()
        self._req_times.append(self._last_req)

    def _note_block(self):
        # после блокировки замедляемся (до 4x) на будущее
        self.pace_factor = min(self.pace_factor * 1.5, 4.0)

    def _note_success(self):
        # плавно возвращаемся к обычному темпу после серии успехов
        self.pace_factor = max(1.0, self.pace_factor * 0.97)

    def set_proxy(self, proxy: str | None):
        """Задать прокси: 'host:port', 'http://...', 'socks5://...'."""
        proxy = (proxy or "").strip()
        self._session_version += 1
        if not proxy:
            self.proxy = None
            try:
                self.session.proxies.clear()
            except Exception:
                self.session.proxies = {}
            return
        if "://" not in proxy:
            proxy = "http://" + proxy
        self.proxy = proxy
        self.session.proxies = {"http": proxy, "https": proxy}
        self._warmed = False

    def load_cookies(self, path: str) -> int:
        """Загрузить куки сессии из JSON (формат Playwright).

        Нужно для обхода блокировки Авито: с «живыми» куками браузера
        Авито пускает запросы даже с проблемного IP.
        Возвращает число загруженных кук.
        """
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return 0
        count = 0
        for c in data:
            if not isinstance(c, dict) or "name" not in c or "value" not in c:
                continue
            try:
                self.session.cookies.set(
                    c["name"], c["value"],
                    domain=c.get("domain", ""),
                    path=c.get("path", "/"),
                )
                count += 1
            except Exception:
                continue
        if count:
            self._session_version += 1
        return count

    # ------------------------------------------------------------------ HTTP

    def _get(self, url: str, timeout: int = 30, retries: int = 3,
             referer: str | None = None):
        """GET с паузами, повторными попытками и проверкой блокировки."""
        last_exc = None
        headers = {"Referer": referer} if referer else None
        for attempt in range(retries):
            try:
                with self._req_lock:
                    self._polite_wait()
                    resp = self.session.get(url, timeout=timeout,
                                            headers=headers)
                    self._note_request()
            except Exception as exc:  # сетевые ошибки (requests/curl_cffi)
                last_exc = exc
                time.sleep(1.5 * (attempt + 1))
                continue
            if self.is_blocked(resp):
                self._note_block()
                if self.classify_block(resp.text, resp.status_code) == "captcha":
                    raise AvitoCaptchaError(self._captcha_message())
                raise AvitoIpBlockError(self._ip_block_message())
            if resp.status_code >= 500:
                last_exc = AvitoError(f"Ошибка сервера Авито: {resp.status_code}")
                time.sleep(2.0 * (attempt + 1))
                continue
            if resp.status_code == 404:
                raise AvitoError(
                    "Страница не найдена. Проверьте название города.")
            self._note_success()
            return resp
        raise AvitoError(f"Не удалось получить ответ от Авито: {last_exc}")

    def _detail_session(self):
        """Сессия для фоновой загрузки карточек (своя у каждого потока)."""
        if threading.current_thread() is threading.main_thread():
            return self.session
        tls = self._tls
        sess = getattr(tls, "session", None)
        if sess is None or getattr(tls, "version", None) != self._session_version:
            sess = self._make_http_session()
            sess.headers.update(HEADERS)
            for c in self._iter_session_cookies():
                try:
                    sess.cookies.set(c.name, c.value,
                                     domain=c.domain or "",
                                     path=c.path or "/")
                except Exception:
                    continue
            if self.proxy:
                try:
                    sess.proxies = {"http": self.proxy,
                                    "https": self.proxy}
                except Exception:
                    pass
            tls.session = sess
            tls.version = self._session_version
        return sess

    def _item_polite_wait(self):
        """Отдельный лимитер для карточек: быстрее поиска, но с паузами."""
        with self._item_lock:
            now = time.time()
            base = (random.uniform(self.item_min_delay, self.item_max_delay)
                    * self.pace_factor)
            wait = self._item_last_req + base - now
            while (self._item_req_times
                   and now - self._item_req_times[0] > 60):
                self._item_req_times.popleft()
            if len(self._item_req_times) >= self.item_max_per_minute:
                wait = max(wait, self._item_req_times[0] + 60 - now
                           + random.uniform(0.3, 1.0))
            if wait > 0:
                time.sleep(wait)
            self._item_last_req = time.time()
            self._item_req_times.append(self._item_last_req)

    def _get_item(self, url: str, timeout: int = 30, retries: int = 2,
                  referer: str | None = None):
        """GET карточки объявления: параллельно и с отдельным лимитером."""
        last_exc = None
        headers = {"Referer": referer} if referer else None
        for attempt in range(retries):
            try:
                self._item_polite_wait()
                sess = self._detail_session()
                resp = sess.get(url, timeout=timeout, headers=headers)
            except Exception as exc:  # сетевые ошибки
                last_exc = exc
                time.sleep(0.4 * (attempt + 1))
                continue
            if self.is_blocked(resp):
                self._note_block()
                if self.classify_block(resp.text,
                                       resp.status_code) == "captcha":
                    raise AvitoCaptchaError(self._captcha_message())
                raise AvitoIpBlockError(self._ip_block_message())
            if resp.status_code >= 500:
                last_exc = AvitoError(
                    f"Ошибка сервера Авито: {resp.status_code}")
                time.sleep(0.8 * (attempt + 1))
                continue
            if resp.status_code == 404:
                raise AvitoError(
                    "Страница не найдена. Проверьте название города.")
            self._note_success()
            return resp
        raise AvitoError(
            f"Не удалось получить ответ от Авито: {last_exc}")

    @staticmethod
    def is_blocked(resp: requests.Response) -> bool:
        """Похоже ли, что Авито нас заблокировал."""
        if resp.status_code in (429, 439, 403):
            return True
        if resp.status_code != 200:
            return False
        headers = getattr(resp, "headers", None) or {}
        try:
            ctype = (headers.get("content-type") or "").lower()
        except Exception:
            ctype = ""
        if "json" in ctype:
            return False
        return AvitoClient.html_looks_blocked(resp.text)

    @staticmethod
    def html_looks_blocked(html: str) -> bool:
        """Проверка HTML на заглушку/капчу Авито."""
        head = (html or "")[:4000].lower()
        if any(m in head for m in _BLOCK_MARKERS):
            return True
        tm = _TITLE_RE.search(html or "")
        if tm:
            title = tm.group(1).lower()
            if "доступ ограничен" in title or "проблема с ip" in title \
                    or "captcha" in title:
                return True
        return False

    @staticmethod
    def classify_block(html: str, status: int = 200) -> str:
        """Тип блокировки: 'captcha' | 'ip' | 'other'."""
        text = html or ""
        low = text[:4000].lower()
        tm = _TITLE_RE.search(text)
        title = tm.group(1).lower() if tm else ""
        if "доступ ограничен" in title or "проблема с ip" in title:
            return "ip"
        if any(m in title for m in ("captcha", "капча", "проверк", "робот")):
            return "captcha"
        if any(m in low for m in _IP_BLOCK_MARKERS):
            return "ip"
        if any(m in low for m in _CAPTCHA_MARKERS):
            return "captcha"
        if status in (429, 439, 403):
            return "ip"
        return "other"

    @staticmethod
    def _captcha_message() -> str:
        return (
            "Авито просит пройти капчу.\n\n"
            "Программа открывает окно браузера с капчей — реши её там, "
            "и поиск продолжится автоматически.\n\n"
            "Если окно не открылось (нет Playwright), установи один раз:\n"
            "  .venv/bin/pip install playwright\n"
            "  .venv/bin/playwright install chromium"
        )

    @staticmethod
    def _ip_block_message() -> str:
        return (
            "Авито ограничил доступ: проблема в блокировке IP-адреса.\n\n"
            "Что можно сделать:\n"
            "1. Нажать «▶ Продолжить запросы» внизу окна — поиск повторится.\n"
            "2. Подождать 10–30 минут и попробовать снова.\n"
            "3. Уменьшить число страниц поиска.\n"
            "4. Сменить интернет (например, раздать Wi-Fi с телефона) "
            "или указать прокси в поле «Прокси».\n"
            "5. Если сессия устарела — нажми «👤 Войти в Авито»."
        )

    @staticmethod
    def _block_message() -> str:
        return AvitoClient._ip_block_message()

    def warmup(self):
        """Прогреваем сессию: заходим на главную как обычный посетитель."""
        if self._warmed:
            return
        try:
            self._get(BASE_URL + "/", timeout=20, retries=2)
        except AvitoError:
            pass  # прогрев не критичен — продолжаем поиск
        self._warmed = True

    def has_cookies(self) -> bool:
        """Есть ли в сессии куки Авито."""
        try:
            return any("avito" in (c.domain or "")
                       for c in self._iter_session_cookies())
        except Exception:
            return False

    def save_cookies(self, path: str) -> int:
        """Сохранить обновлённые куки сессии в файл (Playwright-формат)."""
        out = []
        try:
            for c in self._iter_session_cookies():
                if "avito" in (c.domain or ""):
                    out.append({
                        "name": c.name, "value": c.value,
                        "domain": c.domain, "path": c.path or "/",
                    })
        except Exception:
            return 0
        if not out:
            return 0
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
            os.chmod(path, 0o600)
        except OSError:
            return 0
        return len(out)

    # ------------------------------------------------------------------ город

    def resolve_city(self, city: str) -> tuple[str, str]:
        """(слаг, название) города. Сначала API Авито, затем таблица.

        Заодно сохраняет locationId Авито в self._city_location_id
        (нужен для JSON-поиска /web/1/js/items).
        """
        key = (city or "").strip().lower()
        cached = self._city_cache.get(key)
        if cached is not None:
            slug_c, pretty_c, id_c = cached
            self._city_location_id = id_c
            return slug_c, pretty_c

        self._city_location_id = None
        slug = None
        pretty = city.strip()
        loc_id = None

        try:
            url = BASE_URL + "/web/1/slocations?limit=10&q=" + \
                requests.utils.quote(city)
            with self._req_lock:
                self._polite_wait()
                resp = self.session.get(url, timeout=15)
                self._note_request()
            if not self.is_blocked(resp) and resp.status_code == 200:
                found = self._parse_slocations(resp.json(), city)
                if found:
                    slug = found.get("urlPath") or None
                    pretty = found.get("name") or pretty
                    loc_id = found.get("id")
        except Exception:
            pass  # API недоступен — используем таблицу городов

        if not slug:
            slug = resolve_slug(city)
        if not slug:
            raise AvitoError(f"Не удалось определить город «{city}»")
        if loc_id is not None:
            try:
                self._city_location_id = int(loc_id)
            except (TypeError, ValueError):
                self._city_location_id = None
        self._city_cache[key] = (slug, pretty, self._city_location_id)
        return slug, pretty

    @staticmethod
    def _parse_slocations(data, query: str):
        """Достаём локацию из ответа slocations (старый и новый формат)."""
        locations = []

        def walk(obj):
            if isinstance(obj, dict):
                if isinstance(obj.get("locations"), list):
                    locations.extend(obj["locations"])
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v)

        walk(data)
        q = query.strip().lower()
        best = None
        best_key = None
        for loc in locations:
            if not isinstance(loc, dict):
                continue
            core = loc.get("location", loc)
            if not isinstance(core, dict):
                continue
            names = core.get("names") if isinstance(core.get("names"), dict) else {}
            name = str(core.get("name") or names.get("1") or "").strip()
            if not name:
                continue
            slug = core.get("urlPath") or loc.get("urlPath") or ""
            loc_id = core.get("id") or loc.get("id") or core.get("locationId")
            nm = name.lower()
            if nm == q:
                score = 0
            elif nm.startswith(q):
                score = 1
            elif q[:5] and q[:5] in nm:
                score = 2
            else:
                continue
            key = (score, len(nm))
            if best_key is None or key < best_key:
                best_key = key
                best = {"name": name, "urlPath": slug, "id": loc_id}
        return best

    # ----------------------------------------------------------------- поиск

    @staticmethod
    def _json_url(location_id: int, query: str, price_min, price_max,
                  private_only: bool, page: int) -> str:
        """URL JSON-эндпоинта выдачи Авито (/web/1/js/items)."""
        pairs = [
            ("locationId", int(location_id)),
            ("categoryId", LAPTOP_CATEGORY_ID),
            ("page", int(page)),
        ]
        if query and query.strip():
            pairs.append(("query", query.strip()))
        if price_min:
            pairs.append(("priceMin", int(price_min)))
        if price_max:
            pairs.append(("priceMax", int(price_max)))
        if private_only:
            pairs.append(("user", 1))
        qs = "&".join(
            f"{k}={requests.utils.quote(str(v))}" for k, v in pairs)
        return f"{BASE_URL}/web/1/js/items?{qs}"

    @staticmethod
    def _parse_json_search(data: dict):
        """Разобрать JSON-ответ /web/1/js/items -> (listings, total)."""
        catalog = data.get("catalog") or {}
        raw_items = catalog.get("items") or []
        listings = [AvitoClient._parse_item(it) for it in raw_items
                    if isinstance(it, dict)]
        total = data.get("totalCount")
        if total is None:
            total = data.get("totalElements")
        return listings, total

    def _search_json_pages(self, location_id: int, slug: str, query: str,
                           price_min, price_max, pages: int,
                           private_only: bool, progress, cancel, resume,
                           on_page) -> list[Listing]:
        """Поиск через JSON-эндпоинт с вызовом on_page после каждой страницы."""
        listings: list[Listing] = []
        seen: set[int] = set()
        last_page = min(pages, 30)

        def html_url(page: int) -> str:
            p = {"p": page}
            if query.strip():
                p["q"] = query.strip()
            if price_min:
                p["pmin"] = int(price_min)
            if price_max:
                p["pmax"] = int(price_max)
            if private_only:
                p["s"] = 104
            qs = "&".join(f"{k}={requests.utils.quote(str(v))}"
                          for k, v in p.items())
            return f"{BASE_URL}/{slug}/noutbuki?{qs}"

        for page in range(1, last_page + 1):
            if cancel and cancel.is_set():
                break
            if progress:
                progress(f"Загрузка страницы {page}/{last_page}…",
                         page - 1, last_page)
            url = self._json_url(location_id, query, price_min, price_max,
                                 private_only, page)
            prev_url = html_url(page - 1) if page > 1 else BASE_URL + "/"
            items = None
            total = None
            resp = None
            try:
                resp = self._get(url, referer=prev_url)
            except AvitoCaptchaError:
                if progress:
                    progress("Авито просит капчу — открываю окно браузера, "
                             "реши её…", page - 1, last_page)
                html = self._fetch_browser(html_url(page), progress)
                try:
                    resp = self._get(url, referer=prev_url)
                except AvitoCaptchaError:
                    items, total = self.parse_search_html(html)
            except AvitoBlockedError:
                cooldown = random.uniform(45, 75) * self.pace_factor
                if progress:
                    progress(f"Авито притормозил (блокировка IP) — пауза "
                             f"{int(cooldown)} сек (нажми «Продолжить "
                             f"запросы», чтобы не ждать)…",
                             page - 1, last_page)
                end = time.time() + cooldown
                while time.time() < end:
                    if cancel and cancel.is_set():
                        break
                    if resume is not None and resume.is_set():
                        break
                    time.sleep(1)
                if cancel and cancel.is_set():
                    break
                try:
                    resp = self._get(url, referer=prev_url)
                except AvitoCaptchaError:
                    if progress:
                        progress("Авито просит капчу — открываю окно "
                                 "браузера, реши её…", page - 1, last_page)
                    html = self._fetch_browser(html_url(page), progress)
                    items, total = self.parse_search_html(html)
            except AvitoError:
                if page == 1 and not listings:
                    raise _JsonUnavailable()
                raise

            if items is None:
                try:
                    data = resp.json()
                    if (not isinstance(data, dict)
                            or not isinstance(data.get("catalog"), dict)):
                        raise ValueError("not a catalog response")
                    items, total = self._parse_json_search(data)
                except Exception:
                    try:
                        items, total = self.parse_search_html(resp.text)
                    except Exception:
                        if page == 1 and not listings:
                            raise _JsonUnavailable()
                        raise

            page_new = []
            for it in items:
                if it.id not in seen:
                    seen.add(it.id)
                    listings.append(it)
                    page_new.append(it)
            if progress:
                progress(f"Страница {page}/{last_page}: +{len(page_new)} "
                         f"объявлений (всего {len(listings)})",
                         page, last_page)
            if on_page:
                on_page(page_new, page, last_page, total)
            if not items:
                break
        return listings

    def search(
        self,
        query: str = "",
        city: str = "Москва",
        price_min: int | None = None,
        price_max: int | None = None,
        pages: int = 3,
        private_only: bool = False,
        browser_mode: bool = False,
        progress=None,
        cancel=None,
        resume=None,
        on_page=None,
    ) -> list[Listing]:
        """Поиск ноутбуков.

        progress(строка, готово_страниц, всего_страниц).
        on_page(new_listings, страница, всего_страниц, total) вызывается
        после разбора каждой страницы — для постепенного вывода в интерфейс.
        """
        slug, city_name = self.resolve_city(city)
        location_id = getattr(self, "_city_location_id", None)
        params = {"p": 1}
        if query.strip():
            params["q"] = query.strip()
        if price_min:
            params["pmin"] = int(price_min)
        if price_max:
            params["pmax"] = int(price_max)
        if private_only:
            params["s"] = 104  # только частные продавцы

        def page_url(page: int) -> str:
            p = dict(params)
            p["p"] = page
            qs = "&".join(f"{k}={requests.utils.quote(str(v))}"
                          for k, v in p.items())
            return f"{BASE_URL}/{slug}/noutbuki?{qs}"

        listings: list[Listing] = []
        seen: set[int] = set()
        last_page = min(pages, 30)  # Авито отдаёт максимум ~1500 объявлений

        if not browser_mode:
            self.warmup()  # заходим на главную как живой посетитель

        # JSON-эндпоинт (бесплатный и лёгкий); если недоступен — HTML-поиск
        if location_id and not browser_mode:
            try:
                return self._search_json_pages(
                    location_id, slug, query, price_min, price_max, pages,
                    private_only, progress, cancel, resume, on_page)
            except _JsonUnavailable:
                pass

        for page in range(1, last_page + 1):
            if cancel and cancel.is_set():
                break
            if progress:
                progress(f"Загрузка страницы {page}/{last_page}…",
                         page - 1, last_page)

            prev_url = page_url(page - 1) if page > 1 else BASE_URL + "/"
            if browser_mode:
                html = self._fetch_browser(page_url(page), progress)
            else:
                url = page_url(page)
                try:
                    html = self._get(url, referer=prev_url).text
                except AvitoCaptchaError:
                    if progress:
                        progress("Авито просит капчу — открываю окно "
                                 "браузера, реши её…", page - 1, last_page)
                    html = self._fetch_browser(url, progress)
                except AvitoBlockedError:
                    # блокировка IP: адаптивная пауза и повтор
                    cooldown = random.uniform(45, 75) * self.pace_factor
                    if progress:
                        progress(f"Авито притормозил (блокировка IP) — пауза "
                                 f"{int(cooldown)} сек (нажми «Продолжить "
                                 f"запросы», чтобы не ждать)…",
                                 page - 1, last_page)
                    end = time.time() + cooldown
                    while time.time() < end:
                        if cancel and cancel.is_set():
                            break
                        if resume is not None and resume.is_set():
                            break
                        time.sleep(1)
                    if cancel and cancel.is_set():
                        break
                    try:
                        html = self._get(url, referer=prev_url).text
                    except AvitoCaptchaError:
                        if progress:
                            progress("Авито просит капчу — открываю окно "
                                     "браузера, реши её…", page - 1, last_page)
                        html = self._fetch_browser(url, progress)

            # Авито может ответить редиректом (301) на страницу категории —
            # следуем по нему (до 2 раз)
            for _attempt in range(2):
                target = self._redirect_url(html)
                if not target:
                    break
                if progress:
                    progress("Авито перенаправил запрос — иду по ссылке…",
                             page - 1, last_page)
                if target.startswith("/"):
                    target = BASE_URL + target
                if browser_mode:
                    html = self._fetch_browser(target, progress)
                else:
                    try:
                        html = self._get(target, referer=prev_url).text
                    except AvitoCaptchaError:
                        html = self._fetch_browser(target, progress)

            items, _total = self.parse_search_html(html)
            page_new = []
            for it in items:
                if it.id not in seen:
                    seen.add(it.id)
                    listings.append(it)
                    page_new.append(it)
            new_count = len(page_new)
            if progress:
                progress(f"Страница {page}/{last_page}: +{new_count} "
                         f"объявлений (всего {len(listings)})",
                         page, last_page)
            if on_page:
                on_page(page_new, page, last_page, _total)

            if not items:
                break  # дальше страниц нет
            if page >= last_page:
                break

        return listings

    # --------------------------------------------------------- браузер-режим

    def _fetch_browser(self, url: str, progress=None) -> str:
        """Получить HTML через реальный браузер (капчу решает человек)."""
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except ImportError as exc:
            raise AvitoError(
                "Браузерный режим требует Playwright.\n"
                "Установите: pip install playwright\n"
                f"и браузер: {_playwright_install_cmd()}"
            ) from exc

        with sync_playwright() as p:
            launch_opts = {"headless": False}
            if self.proxy:
                launch_opts["proxy"] = {"server": self.proxy}
            browser, _browser_name = launch_playwright_chromium(
                p, launch_opts)
            ctx = browser.new_context(user_agent=HEADERS["User-Agent"],
                                      locale="ru-RU")
            # подгружаем куки сессии Авито (обход блокировки IP)
            try:
                cookies_path = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "session_cookies.json")
                with open(cookies_path, encoding="utf-8") as f:
                    data = json.load(f)
                valid = [c for c in data
                         if isinstance(c, dict) and c.get("name")
                         and c.get("value")]
                if valid:
                    ctx.add_cookies(valid)
            except Exception:
                pass
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            if progress:
                progress("Браузер открыт — если появилась капча, реши её…",
                         None, None)
            # ждём, пока на странице не появится выдача: если это капча —
            # человек решает её в окне браузера, программа ждёт до 3 минут
            deadline = time.time() + 180
            html = ""
            last_note = time.time()
            while time.time() < deadline:
                html = page.content()
                if "data-mfe-state" in html:
                    break
                low_head = html[:4000].lower()
                if "доступ ограничен" in low_head or "проблема с ip" in low_head:
                    break  # блокировка IP — капчу не покажут
                if progress and time.time() - last_note > 8:
                    last_note = time.time()
                    progress("Жду решения капчи в окне браузера…", None, None)
                time.sleep(2)
            # забираем свежие куки из браузера в нашу сессию
            try:
                for c in ctx.cookies():
                    if "avito" in (c.get("domain") or ""):
                        self.session.cookies.set(
                            c["name"], c["value"],
                            domain=c.get("domain") or "",
                            path=c.get("path") or "/")
            except Exception:
                pass
            browser.close()
        if AvitoClient.html_looks_blocked(html):
            if AvitoClient.classify_block(html) == "captcha":
                raise AvitoCaptchaError(
                    "Капча не решена (окно браузера закрыто или время вышло).\n"
                    "Повтори поиск — откроется окно с капчей, реши её.")
            raise AvitoIpBlockError(
                "Авито ограничил доступ: проблема в блокировке IP-адреса.\n\n"
                "Совет: выключите «Браузерный режим» — обычный режим "
                "работает с вашей сессией Авито (куки загружаются "
                "автоматически).\n"
                "Если и обычный режим блокируется — нажмите «▶ Продолжить "
                "запросы» внизу, обновите сессию кнопкой «👤 Войти в Авито» "
                "или смените сеть/прокси."
            )
        return html

    # ------------------------------------------------------------- разбор

    @staticmethod
    def parse_search_html(html: str) -> tuple[list[Listing], int | None]:
        """Разобрать HTML страницы поиска в список объявлений.

        Сначала пробуем JSON-блок (data-mfe-state), затем — разбор
        HTML-карточек (вариант страницы для залогиненных пользователей).
        """
        if AvitoClient.html_looks_blocked(html):
            if AvitoClient.classify_block(html) == "captcha":
                raise AvitoCaptchaError(AvitoClient._captcha_message())
            raise AvitoIpBlockError(AvitoClient._ip_block_message())
        saw_state = False
        for m in _STATE_RE.finditer(html):
            try:
                data = json.loads(m.group(1))
                d = data["loaderData"]["data"]
            except (json.JSONDecodeError, KeyError, TypeError):
                continue  # не тот блок — пробуем следующий
            saw_state = True
            items_raw = (d.get("catalog") or {}).get("items") or []
            total = d.get("totalCount")
            if items_raw:
                listings = [AvitoClient._parse_item(it) for it in items_raw]
                return listings, total
            # валидная страница выдачи, но объявлений нет
            if isinstance(d.get("catalog"), dict):
                return [], total

        # запасной путь: разбор HTML-карточек
        items, total = AvitoClient._parse_items_html(html)
        if items:
            return items, total
        if saw_state:
            # страница Авито распознана, но это не выдача (редирект и т.п.)
            return [], None
        raise AvitoError(
            "Не удалось найти данные объявлений на странице.\n\n"
            "Возможные причины:\n"
            "1. Авито показал скрытую проверку/капчу — подождите "
            "10–30 минут и повторите поиск.\n"
            "2. Авито изменил структуру сайта — тогда нужно обновить "
            "программу (напишите разработчику).\n\n"
            "Если у вас включён «Браузерный режим» — проверьте, "
            "что в открывшемся окне браузера отображается обычная "
            "выдача Авито, а не капча."
        )

    @staticmethod
    def _redirect_url(html: str) -> str | None:
        """Если Авито вернул редирект (301) — вернуть целевой URL."""
        for m in _STATE_RE.finditer(html):
            try:
                d = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            dd = (d.get("loaderData") or {}).get("data")
            if isinstance(dd, dict) and dd.get("redirected") and dd.get("url"):
                return dd["url"]
        return None

    @staticmethod
    def _parse_item(it: dict) -> Listing:
        iva = it.get("iva") or {}

        # текущая цена (с учётом скидки) — из PriceStep
        price = it.get("priceDetailed", {}).get("value") or 0
        price_steps = iva.get("PriceStep") or []
        if price_steps:
            pd = price_steps[0].get("payload", {}).get("priceDetailed") or {}
            if pd.get("value"):
                price = pd["value"]
        old_price = it.get("priceDetailed", {}).get("value")
        if old_price == price:
            old_price = it.get("priceWithoutDiscount")
        discount = None
        if old_price and old_price > price > 0:
            discount = round((old_price - price) / old_price * 100)

        # описание
        desc = ""
        desc_steps = iva.get("DescriptionStep") or []
        if desc_steps:
            desc = desc_steps[0].get("payload", {}).get("description") or ""
            desc = _html.unescape(str(desc))

        # фото
        images = []
        for im in it.get("images") or []:
            if isinstance(im, dict):
                url = (im.get("318x318") or im.get("236x236")
                       or im.get("208x208") or im.get("640x480")
                       or (next(iter(im.values()), None) if im else None))
                if url:
                    images.append(url)

        # продавец
        seller_name, rating, reviews, is_company = "", None, None, False
        user_steps = iva.get("UserInfoStep") or []
        for st in user_steps:
            payload = st.get("payload", {})
            profile = payload.get("profile") or {}
            if not seller_name:
                seller_name = profile.get("title") or ""
            r = payload.get("rating") or {}
            if rating is None:
                try:
                    rating = float(r.get("score"))
                except (TypeError, ValueError):
                    pass
            reviews_summary = str(r.get("summary") or "")
            nums = re.findall(r"\d[\d\s\u00a0]*", reviews_summary)
            if reviews is None and nums:
                reviews = int(re.sub(r"[^\d]", "", nums[0]) or 0)
            # бейджи продавца: «Компания», «Самозанятый»...
            for badge in payload.get("badges") or []:
                title = str(badge.get("title") or "").lower()
                if "компания" in title:
                    is_company = True
        second_steps = iva.get("SecondLineStep") or []
        for st in second_steps:
            val = (st.get("payload") or {}).get("value") or ""
            if "компания" in str(val).lower():
                is_company = True

        # дата (если относительная не заполнена — считаем из timestamp)
        date_text = ""
        date_steps = iva.get("DateInfoStep") or []
        if date_steps:
            date_text = date_steps[0].get("payload", {}).get("relative") or ""
        if not date_text:
            ts = it.get("sortTimeStamp") or it.get("allowTimeStamp")
            if ts:
                date_text = AvitoClient._relative_date(int(ts))

        location = ""
        loc = it.get("location")
        if isinstance(loc, dict):
            location = loc.get("name") or ""
        address = (it.get("addressDetailed") or {}).get("locationName") or ""

        return Listing(
            id=it.get("id") or 0,
            title=_html.unescape(str(it.get("title") or "")),
            url=BASE_URL + (it.get("urlPath") or ""),
            price=int(price or 0),
            old_price=int(old_price) if old_price else None,
            discount_percent=discount,
            description=desc,
            images=images,
            location=location,
            address=address,
            date_text=date_text,
            seller_name=seller_name,
            seller_rating=rating,
            seller_reviews=reviews,
            is_company=is_company,
        )

    @staticmethod
    def _parse_items_html(html: str) -> tuple[list[Listing], int | None]:
        """Запасной разбор: HTML-карточки основной выдачи.

        Берём карточки только из контейнера выдачи (data-marker="catalog-serp"),
        чтобы «Похожие объявления» не попадали в результаты.
        """
        soup = BeautifulSoup(html, "html.parser")
        container = soup.find(attrs={"data-marker": "catalog-serp"}) \
            or soup.find("div", id="bx_serp-item-list")
        scope = container if container is not None else soup
        cards = scope.find_all("div", attrs={"data-marker": "item"})
        listings: list[Listing] = []

        for card in cards:
            try:
                item_id = int(card.get("data-item-id") or 0)

                title_a = card.find("a", attrs={"data-marker": "item-title"})
                title = ""
                url_path = ""
                if title_a:
                    url_path = title_a.get("href") or ""
                    span = title_a.find("span")
                    if span and span.get_text(strip=True):
                        title = span.get_text(" ", strip=True)
                    else:
                        title = title_a.get("title") or ""
                        # убрать хвост «... в Москве»
                        title = re.sub(r"\s+в\s+[А-ЯЁ][а-яё-]{2,30}$", "", title).strip()

                price = 0
                pm = card.find("meta", attrs={"itemprop": "price"})
                if pm:
                    try:
                        price = int(float(pm.get("content") or 0))
                    except (TypeError, ValueError):
                        price = 0
                if not price:  # запасной вариант — из текста цены
                    pv = card.find("span", attrs={"data-marker": "item-price-value"})
                    if pv:
                        digits = re.sub(r"[^\d]", "", pv.get_text())
                        if digits:
                            price = int(digits)

                old_price = None
                op = card.find("span", attrs={"data-marker": "old-price-value"})
                if op:
                    digits = re.sub(r"[^\d]", "", op.get_text())
                    if digits:
                        old_price = int(digits)

                discount = None
                dv = card.find("span", attrs={"data-marker": "discount-value"})
                if dv:
                    m = re.search(r"(\d+)", dv.get_text())
                    if m:
                        discount = int(m.group(1))
                if discount and not old_price and price:
                    old_price = int(round(price / (1 - discount / 100)))

                # фото: сначала маркеры слайдера (там все URL), потом img src
                images = []
                for li in card.find_all(attrs={"data-marker": re.compile(
                        r"^slider-image/image-https?://")}):
                    src = li.get("data-marker", "").split("image-", 1)[-1]
                    if src and src not in images:
                        images.append(src)
                for img in card.find_all("img", src=re.compile(r"img\.avito\.st")):
                    src = img.get("src") or ""
                    if src and src not in images:
                        images.append(src)
                images = images[:8]

                # описание: самый длинный абзац с ограничением строк
                desc = ""
                desc_p = card.find_all("p", style=re.compile(r"max-lines"))
                if desc_p:
                    best = max(desc_p, key=lambda p: len(p.get_text(" ", strip=True)))
                    desc = best.get_text(" ", strip=True)
                else:
                    p_longest = max(
                        (p.get_text(" ", strip=True) for p in card.find_all("p")),
                        key=len, default="")
                    if len(p_longest) > 40:
                        desc = p_longest

                # дата
                date_text = ""
                dp = card.find("p", attrs={"data-marker": "item-date"})
                if dp:
                    date_text = dp.get_text(strip=True)

                # продавец
                seller_name, is_company = "", False
                seller_a = card.find("a", href=re.compile(r"/brands/"))
                if seller_a:
                    span = seller_a.find("span")
                    seller_name = (span.get_text(" ", strip=True)
                                   if span else seller_a.get_text(" ", strip=True))
                    # отрезаем рейтинг: «Магазин 5,0 · 100 отзывов» -> «Магазин»
                    seller_name = re.split(r"\s+\d[.,]\d\b", seller_name)[0].strip()
                card_text = card.get_text(" ", strip=True).lower()
                if "компания" in card_text:
                    is_company = True
                if seller_a:
                    href = seller_a.get("href") or ""
                    # у частников ссылка /brands/<32-значный хеш>, у магазинов — имя
                    if re.search(r"/brands/[0-9a-f]{16,}", href):
                        is_company = False
                    else:
                        is_company = True

                listings.append(Listing(
                    id=item_id,
                    title=title,
                    url=BASE_URL + url_path,
                    price=price,
                    old_price=old_price,
                    discount_percent=discount,
                    description=desc,
                    images=images,
                    location="",
                    address="",
                    date_text=date_text,
                    seller_name=seller_name,
                    seller_rating=None,
                    seller_reviews=None,
                    is_company=is_company,
                ))
            except Exception:
                continue  # кривая карточка — пропускаем

        # общее число объявлений (из счётчика в заголовке/хлебных крошках)
        total = None
        tm = re.search(r"([\d\s\u00a0]{3,})\s*объявлени", soup.get_text(" ", strip=True))
        if tm:
            digits = re.sub(r"[^\d]", "", tm.group(1))
            if digits:
                total = int(digits)
        return listings, total

    @staticmethod
    def parse_item_details(html: str) -> dict:
        """Полное описание и характеристики со страницы объявления."""
        out = {"description": "", "params": {}}
        diag_param_re = re.compile(
            r"(?:диагонал[а-яё]*|размер\s+экрана|"
            r"экран[а-яё]*|дисплей)"
            r"[^\d\n]{0,24}(\d{1,2}(?:[.,]\d+)?)(?!\d)"
            r"(?!\s*[xх×:/]\s*\d)"
            r"\s*(?:[-–—‒]?\s*(?:дюйм[а-яё]*|"
            r"[\"“”„‟″′’‘＂]|inch(?:es)?|in|д\.))?",
            re.IGNORECASE)
        try:
            soup = BeautifulSoup(html, "html.parser")
            desc = soup.find(attrs={"data-marker": "item-view/item-description"})
            if desc:
                out["description"] = desc.get_text("\n", strip=True)
            def add_param(li):
                txt = li.get_text(" ", strip=True)
                if ":" in txt or "：" in txt:
                    sep = ":" if ":" in txt else "："
                    k, v = txt.split(sep, 1)
                else:
                    parts = [p.strip(" :：") for p in li.stripped_strings
                             if p.strip(" :：")]
                    if len(parts) < 2:
                        return
                    k, v = parts[0], " ".join(parts[1:])
                k = re.sub(r"\s+", " ", k).strip()
                v = re.sub(r"\s+", " ", v).strip()
                if k and v and k not in out["params"]:
                    out["params"][k] = v

            box = soup.find(attrs={"data-marker": "item-view/item-params"})
            if box is None:
                for marker in ("item-view/item-details",
                               "item-view/item-params-list"):
                    box = soup.find(attrs={"data-marker": marker})
                    if box is not None:
                        break
            if box is not None:
                for li in box.find_all("li"):
                    add_param(li)
                # если разметка без <li>, достаём диагональ из текста блока
                if not any(("диагонал" in k.lower()
                            or "размер экрана" in k.lower())
                           for k in out["params"]):
                    box_text = box.get_text(" ", strip=True)
                    mdiag = diag_param_re.search(box_text)
                    if mdiag:
                        out["params"]["Диагональ экрана"] = mdiag.group(1)
            if not any(("диагонал" in k.lower()
                        or "размер экрана" in k.lower())
                       for k in out["params"]):
                # запасной поиск по подписи «Диагональ экрана» в любом месте
                for lab in soup.find_all(
                        string=re.compile(r"Диагональ экрана|Размер экрана",
                                          re.IGNORECASE)):
                    el = lab.parent
                    for _depth in range(3):
                        if el is None:
                            break
                        txt = el.get_text(" ", strip=True)
                        if txt and len(txt) <= 300:
                            mdiag = diag_param_re.search(txt)
                            if mdiag and 8 <= float(
                                    mdiag.group(1).replace(",", ".")) <= 22:
                                out["params"]["Диагональ экрана"] = mdiag.group(1)
                                break
                        el = el.parent
                    if "Диагональ экрана" in out["params"]:
                        break
            if not out["params"]:
                # запасной вариант: ищем список характеристик по известным названиям
                known = ("диагонал", "экран", "разрешение", "процессор",
                         "оператив", "озу", "накопит", "ssd", "видеокарт",
                         "матриц", "частота", "год выпуска", "модель",
                         "бренд", "вес", "графическ")
                for li in soup.find_all("li"):
                    if len(out["params"]) >= 40:
                        break
                    txt = li.get_text(" ", strip=True)
                    if ":" not in txt and "：" not in txt and \
                            len(list(li.stripped_strings)) < 2:
                        continue
                    key = txt.split(":")[0].split("：")[0].lower()
                    if any(w in key for w in known):
                        add_param(li)
        except Exception:
            pass
        return out

    def fetch_item_details(self, url: str) -> dict | None:
        """Скачать страницу объявления (полное описание + параметры)."""
        try:
            resp = self._get_item(url, timeout=30, retries=2,
                                  referer=BASE_URL + "/")
        except AvitoError:
            return None
        if self.html_looks_blocked(resp.text):
            return None
        return self.parse_item_details(resp.text)

    def download_image(self, url: str) -> bytes | None:
        """Скачать картинку (для показа в интерфейсе)."""
        try:
            resp = self.session.get(url, timeout=15)
            if resp.status_code == 200 and len(resp.content) > 100:
                return resp.content
        except Exception:
            pass
        return None

    @staticmethod
    def _relative_date(ts_ms: int) -> str:
        """Из unix-timestamp в «N часов назад»."""
        delta = max(0, int(time.time() - ts_ms / 1000))
        if delta < 60:
            return "только что"
        if delta < 3600:
            return f"{delta // 60} мин назад"
        if delta < 86400:
            return f"{delta // 3600} ч назад"
        if delta < 86400 * 7:
            return f"{delta // 86400} дн назад"
        return f"{delta // 86400 // 7} нед назад"
