"""Клиент Авито: поиск ноутбуков и разбор страниц поиска.

Данные берутся из страницы поиска https://www.avito.ru/{город}/noutbuki —
в HTML встроен JSON-блок <script type="mime/invalid" data-mfe-state="true">,
в котором лежат все объявления (цена, старая цена, фото, описание, продавец).

Защита от бана: паузы между страницами, повторные попытки, понятные ошибки.
Если requests блокируют — есть «браузерный режим» (Playwright), где капчу
можно решить руками в открывшемся окне браузера.
"""

import base64
import hashlib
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
    "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", '
                 '"Not_A Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Dest": "document",
}

# общие заголовки без Accept/Sec-Fetch-* (они зависят от типа запроса:
# навигация по HTML или XHR к JSON-эндпоинту)
_BASE_HEADERS = {
    key: HEADERS[key] for key in (
        "User-Agent", "Accept-Language", "Cache-Control", "Pragma",
        "Sec-Ch-Ua", "Sec-Ch-Ua-Mobile", "Sec-Ch-Ua-Platform",
    )
}

BASE_URL = "https://www.avito.ru"
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROWSER_PROFILE_DIR = os.path.join(APP_DIR, "browser_profile")

# TLS/HTTP2-отпечаток должен совпадать с версией браузера в заголовках
BROWSER_IMPERSONATE = "chrome131"

_POW_GET_URL = BASE_URL + "/web/3/firewallPow/get"
_POW_VERIFY_URL = BASE_URL + "/web/3/firewallPow/verify"
_POW_MAX_NONCE = 5_000_000
_POW_MAX_COMPLEXITY = 8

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


def _pow_challenge_from_response(resp) -> str | None:
    """Достать pow_challenge из JSON-ответа 439."""
    try:
        data = resp.json()
    except Exception:
        return None
    if isinstance(data, dict):
        challenge = data.get("pow_challenge")
        if isinstance(challenge, str) and challenge:
            return challenge
    return None


def _decode_pow_jwt(jwt: str) -> tuple[str, int]:
    """Вернуть (id, compl) из payload JWT challenge_jwt."""
    parts = (jwt or "").split(".")
    if len(parts) < 2:
        raise ValueError("invalid JWT")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    raw = base64.urlsafe_b64decode(payload)
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("invalid JWT payload")
    cid = data.get("id")
    compl = data.get("compl")
    if not isinstance(cid, str) or not cid:
        raise ValueError("invalid JWT id")
    if not isinstance(compl, int) or isinstance(compl, bool):
        raise ValueError("invalid JWT complexity")
    if compl < 0 or compl > _POW_MAX_COMPLEXITY:
        raise ValueError("unsupported JWT complexity")
    return cid, compl


def _find_pow_nonce(challenge_id: str, complexity: int,
                    max_nonce: int = _POW_MAX_NONCE) -> int:
    """Найти nonce, чтобы SHA-256(id:nonce) начинался с compl нулей."""
    prefix = "0" * complexity
    for nonce in range(max_nonce + 1):
        digest = hashlib.sha256(
            f"{challenge_id}:{nonce}".encode("utf-8")).hexdigest()
        if digest.startswith(prefix):
            return nonce
    raise ValueError("nonce search exhausted")


def _pow_verified(data) -> bool:
    """Проверить success.result.verified в ответе /firewallPow/verify."""
    if not isinstance(data, dict):
        return False
    success = data.get("success")
    if not isinstance(success, dict):
        return False
    result = success.get("result")
    if not isinstance(result, dict):
        return False
    return result.get("verified") is True


def _has_firewall_captcha(html: str) -> bool:
    """На странице есть форма проверки Авито (капча/галочка/WebGL)."""
    text = (html or "")[:30000].lower()
    return any(marker in text for marker in (
        "js-firewall-form", "firewall-form", 'id="h-captcha"',
        "id='h-captcha'", 'id="geetest_captcha"', "id='geetest_captcha'",
        "firewallcaptcha/get", "gt4.js", "h-captcha-response",
        "js-form-captcha",
    ))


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


def launch_playwright_chromium_persistent(p, user_data_dir, launch_opts: dict,
                                          context_opts=None, fallbacks=None):
    """Запустить браузер с постоянным профилем (куки и проверки живут между
    запусками). Возвращает (context, название_браузера)."""
    opts = dict(launch_opts)
    if context_opts:
        opts.update(context_opts)
    try:
        return (p.chromium.launch_persistent_context(user_data_dir, **opts),
                "Playwright Chromium")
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
            o = dict(opts)
            o["executable_path"] = exe
            return p.chromium.launch_persistent_context(user_data_dir, **o), title
        except Exception:
            continue
    for channel in ("msedge", "chrome"):
        try:
            o = dict(opts)
            o["channel"] = channel
            return p.chromium.launch_persistent_context(user_data_dir, **o), channel
        except Exception:
            continue
    raise AvitoError(browser_mode_no_browser_message())


class AvitoClient:
    """HTTP-клиент Авито с парсингом поисковой выдачи."""

    def __init__(self, min_delay: float = 3.0, max_delay: float = 5.5,
                 proxy: str | None = None):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.proxy = None
        self.session = self._make_http_session()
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
        # карточки объявлений — последовательно и с мягким лимитером,
        # чтобы «Уточнить характеристики» не упиралось в блокировку IP
        self.item_min_delay = 1.0
        self.item_max_delay = 1.8
        self.item_max_per_minute = 24
        self._item_last_req = 0.0
        self._item_req_times: deque = deque()
        self._item_lock = threading.Lock()
        self._tls = threading.local()
        self._session_version = 0

    @staticmethod
    def _make_http_session():
        """Сессия с TLS/HTTP2-отпечатком Chrome 131 (curl_cffi).

        Заголовки UA/Sec-Ch-Ua берутся из _BASE_HEADERS и соответствуют
        выбранному профилю, а Accept/Sec-Fetch-* выставляются под каждый
        запрос (HTML-страница или XHR к JSON-эндпоинту).
        """
        if _curl_requests is not None:
            sess = None
            try:
                # default_headers=False — чтобы не подмешивались лишние
                # Sec-Fetch-User и т.п. от другого типа запроса
                sess = _curl_requests.Session(
                    impersonate=BROWSER_IMPERSONATE, default_headers=False)
            except TypeError:
                try:
                    sess = _curl_requests.Session(
                        impersonate=BROWSER_IMPERSONATE)
                except Exception:
                    sess = None
            except Exception:
                try:
                    sess = _curl_requests.Session(impersonate="chrome")
                except Exception:
                    sess = None
            if sess is not None:
                sess.headers.update(_BASE_HEADERS)
                return sess
        sess = requests.Session()
        sess.headers.update(_BASE_HEADERS)
        return sess

    def _document_headers(self, referer: str | None = None) -> dict:
        headers = dict(HEADERS)
        if referer:
            headers["Referer"] = referer
        return headers

    def _xhr_headers(self, referer: str | None = None) -> dict:
        headers = dict(_BASE_HEADERS)
        headers.update({
            "Accept": "application/json, text/plain, */*",
            "Referer": referer or BASE_URL + "/",
            "X-Requested-With": "XMLHttpRequest",
            "X-Source": "client-browser",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Dest": "empty",
        })
        return headers

    @staticmethod
    def _is_xhr_url(url: str) -> bool:
        return "/web/" in (url or "")

    def _request_headers(self, url: str, referer: str | None = None) -> dict:
        if self._is_xhr_url(url):
            return self._xhr_headers(referer)
        return self._document_headers(referer)

    def _send_get(self, sess, url: str, headers, timeout: int):
        """GET через общий вежливый лимитер (под блокировкой)."""
        with self._req_lock:
            self._polite_wait()
            resp = sess.get(url, timeout=timeout, headers=headers)
            self._note_request()
        return resp

    def _send_post_json(self, sess, url: str, payload, headers,
                        timeout: int = 15):
        """POST JSON через общий вежливый лимитер."""
        with self._req_lock:
            self._polite_wait()
            resp = sess.post(url, json=payload, timeout=timeout,
                             headers=headers)
            self._note_request()
        return resp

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

    @staticmethod
    def _block_kind(resp) -> str:
        """Точнее определить тип блокировки (капча или просто лимит IP)."""
        text = getattr(resp, "text", "") or ""
        status = getattr(resp, "status_code", 0) or 0
        kind = AvitoClient.classify_block(text, status)
        if kind == "captcha":
            return "captcha"
        headers = getattr(resp, "headers", None) or {}
        try:
            show = str(headers.get("X-Firewall-Show-Captcha")
                       or headers.get("x-firewall-show-captcha") or "").lower()
        except Exception:
            show = ""
        if show == "true":
            return "captcha"
        low = text[:8000].lower()
        if status in (403, 429):
            if "too-many-requests" in low and "firewall/captcha/show" in low:
                return "captcha"
            if _has_firewall_captcha(text):
                return "captcha"
        return kind

    def _solve_firewall_pow(self, resp, referer: str | None = None,
                            sess=None) -> bool:
        """Решить proof-of-work Авито после ответа 439.

        Браузер в этом случае делает:
        POST /web/3/firewallPow/get {challenge} -> JWT с id и compl,
        затем подбирает nonce (SHA-256(id:nonce) с compl нулей) и
        POST /web/3/firewallPow/verify {challenge, nonce}.
        """
        try:
            challenge = _pow_challenge_from_response(resp)
            if not challenge:
                return False
            sess = sess if sess is not None else self.session
            headers = self._xhr_headers(referer)
            headers["Origin"] = BASE_URL
            r1 = self._send_post_json(
                sess, _POW_GET_URL, {"challenge": challenge}, headers)
            if getattr(r1, "status_code", 0) != 200:
                return False
            try:
                data1 = r1.json()
            except Exception:
                return False
            try:
                jwt = data1["success"]["result"]["challenge_jwt"]
            except Exception:
                return False
            if not isinstance(jwt, str) or not jwt:
                return False
            cid, compl = _decode_pow_jwt(jwt)
            nonce = _find_pow_nonce(cid, compl)
            r2 = self._send_post_json(
                sess, _POW_VERIFY_URL,
                {"challenge": jwt, "nonce": nonce}, headers)
            if getattr(r2, "status_code", 0) != 200:
                return False
            try:
                data2 = r2.json()
            except Exception:
                return False
            ok = _pow_verified(data2)
            if ok and sess is self.session:
                self._session_version += 1
            return ok
        except Exception:
            return False

    def _get(self, url: str, timeout: int = 30, retries: int = 3,
             referer: str | None = None):
        """GET с паузами, повторами, PoW на 439 и проверкой блокировки."""
        last_exc = None
        pow_tried = False
        attempt = 0
        while attempt < retries:
            headers = self._request_headers(url, referer)
            try:
                resp = self._send_get(self.session, url, headers, timeout)
            except Exception as exc:  # сетевые ошибки (requests/curl_cffi)
                last_exc = exc
                time.sleep(1.5 * (attempt + 1))
                attempt += 1
                continue
            if getattr(resp, "status_code", None) == 439 and not pow_tried:
                pow_tried = True
                if self._solve_firewall_pow(resp, referer=referer):
                    continue  # повторяем исходный запрос без траты попытки
            if self.is_blocked(resp):
                self._note_block()
                if self._block_kind(resp) == "captcha":
                    raise AvitoCaptchaError(self._captcha_message())
                raise AvitoIpBlockError(self._ip_block_message())
            if resp.status_code >= 500:
                last_exc = AvitoError(f"Ошибка сервера Авито: {resp.status_code}")
                time.sleep(2.0 * (attempt + 1))
                attempt += 1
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
        """GET карточки объявления: последовательно и с отдельным лимитером."""
        last_exc = None
        pow_tried = False
        attempt = 0
        while attempt < retries:
            headers = self._document_headers(referer)
            try:
                self._item_polite_wait()
                sess = self._detail_session()
                resp = sess.get(url, timeout=timeout, headers=headers)
            except Exception as exc:  # сетевые ошибки
                last_exc = exc
                time.sleep(0.4 * (attempt + 1))
                attempt += 1
                continue
            if getattr(resp, "status_code", None) == 439 and not pow_tried:
                pow_tried = True
                if self._solve_firewall_pow(resp, referer=referer, sess=sess):
                    continue  # повторяем карточку после PoW
            if self.is_blocked(resp):
                self._note_block()
                if self._block_kind(resp) == "captcha":
                    raise AvitoCaptchaError(self._captcha_message())
                raise AvitoIpBlockError(self._ip_block_message())
            if resp.status_code >= 500:
                last_exc = AvitoError(
                    f"Ошибка сервера Авито: {resp.status_code}")
                time.sleep(0.8 * (attempt + 1))
                attempt += 1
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
            "2. Включить «Браузерный режим» и пройти проверку в окне "
            "браузера.\n"
            "3. Подождать 10–30 минут и попробовать снова.\n"
            "4. Уменьшить число страниц поиска.\n"
            "5. Сменить интернет (например, раздать Wi-Fi с телефона) "
            "или указать прокси в поле «Прокси».\n"
            "6. Если сессия устарела — нажми «👤 Войти в Авито»."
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
            resp = self._send_get(
                self.session, url, self._xhr_headers(), 15)
            if (getattr(resp, "status_code", None) == 439
                    and self._solve_firewall_pow(resp, referer=BASE_URL + "/")):
                resp = self._send_get(
                    self.session, url, self._xhr_headers(), 15)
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
                           on_page, label: str = "",
                           city_name: str = "") -> list[Listing]:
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
                progress(f"{label}Загрузка страницы {page}/{last_page}…",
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
                    progress(f"{label}Авито просит капчу — открываю окно "
                             f"браузера, реши её…", page - 1, last_page)
                html = self._fetch_browser(html_url(page), progress)
                try:
                    resp = self._get(url, referer=prev_url)
                except AvitoCaptchaError:
                    items, total = self.parse_search_html(html)
            except AvitoBlockedError:
                cooldown = random.uniform(120, 180) * self.pace_factor
                if progress:
                    progress(f"{label}Авито притормозил (блокировка IP) — "
                             f"пауза {int(cooldown)} сек (нажми "
                             f"«Продолжить запросы», чтобы не ждать)…",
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
                        progress(f"{label}Авито просит капчу — открываю окно "
                                 f"браузера, реши её…", page - 1, last_page)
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
                if city_name and not getattr(it, "location", ""):
                    it.location = city_name
                if it.id not in seen:
                    seen.add(it.id)
                    listings.append(it)
                    page_new.append(it)
            if progress:
                progress(f"{label}Страница {page}/{last_page}: "
                         f"+{len(page_new)} объявлений "
                         f"(всего {len(listings)})", page, last_page)
            if on_page:
                on_page(page_new, page, last_page, total)
            if not items:
                break
        return listings

    def _search_single_city(
        self,
        city: str,
        query: str,
        price_min,
        price_max,
        pages: int,
        private_only: bool,
        browser_mode: bool,
        progress,
        cancel,
        resume,
        on_page,
        label: str = "",
    ) -> list[Listing]:
        """Поиск по одному городу (JSON, при недоступности — HTML)."""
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

        # JSON-эндпоинт (бесплатный и лёгкий); если недоступен — HTML-поиск
        if location_id and not browser_mode:
            try:
                return self._search_json_pages(
                    location_id, slug, query, price_min, price_max, pages,
                    private_only, progress, cancel, resume, on_page,
                    label=label, city_name=city_name)
            except _JsonUnavailable:
                pass

        for page in range(1, last_page + 1):
            if cancel and cancel.is_set():
                break
            if progress:
                progress(f"{label}Загрузка страницы {page}/{last_page}…",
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
                        progress(f"{label}Авито просит капчу — открываю окно "
                                 f"браузера, реши её…", page - 1, last_page)
                    html = self._fetch_browser(url, progress)
                except AvitoBlockedError:
                    # блокировка IP: адаптивная пауза и повтор
                    cooldown = random.uniform(120, 180) * self.pace_factor
                    if progress:
                        progress(f"{label}Авито притормозил (блокировка IP) — "
                                 f"пауза {int(cooldown)} сек (нажми "
                                 f"«Продолжить запросы», чтобы не ждать)…",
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
                            progress(f"{label}Авито просит капчу — открываю "
                                     f"окно браузера, реши её…",
                                     page - 1, last_page)
                        html = self._fetch_browser(url, progress)

            # Авито может ответить редиректом (301) на страницу категории —
            # следуем по нему (до 2 раз)
            for _attempt in range(2):
                target = self._redirect_url(html)
                if not target:
                    break
                if progress:
                    progress(f"{label}Авито перенаправил запрос — иду "
                             f"по ссылке…", page - 1, last_page)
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
                if city_name and not getattr(it, "location", ""):
                    it.location = city_name
                if it.id not in seen:
                    seen.add(it.id)
                    listings.append(it)
                    page_new.append(it)
            new_count = len(page_new)
            if progress:
                progress(f"{label}Страница {page}/{last_page}: +{new_count} "
                         f"объявлений (всего {len(listings)})",
                         page, last_page)
            if on_page:
                on_page(page_new, page, last_page, _total)

            if not items:
                break  # дальше страниц нет
            if page >= last_page:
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

        В city можно передать несколько городов через запятую:
        «Москва, Санкт-Петербург, Казань». Результаты объединяются,
        повторяющиеся объявления убираются.

        progress(строка, готово_страниц, всего_страниц).
        on_page(new_listings, страница, всего_страниц, total) вызывается
        после разбора каждой страницы — для постепенного вывода в интерфейс.
        """
        cities: list[str] = []
        for part in re.split(r"[,;]", str(city or "")):
            name = part.strip()
            if name and name not in cities:
                cities.append(name)
        if not cities:
            cities = ["Москва"]
        multi = len(cities) > 1

        if not browser_mode:
            self.warmup()  # заходим на главную как живой посетитель

        all_listings: list[Listing] = []
        global_seen: set[int] = set()

        def collect(page_new, page, last_page, total):
            fresh: list[Listing] = []
            for it in page_new or []:
                lid = getattr(it, "id", 0) or 0
                if lid:
                    if lid in global_seen:
                        continue
                    global_seen.add(lid)
                all_listings.append(it)
                fresh.append(it)
            if on_page:
                on_page(fresh, page, last_page, total)

        for idx, cname in enumerate(cities):
            if cancel and cancel.is_set():
                break
            label = (f"{cname} ({idx + 1}/{len(cities)}): "
                     if multi else "")
            self._search_single_city(
                cname, query, price_min, price_max, pages, private_only,
                browser_mode, progress, cancel, resume, collect, label=label)
        return all_listings

    # --------------------------------------------------------- браузер-режим

    def _fetch_browser(self, url: str, progress=None) -> str:
        """Получить HTML через реальный браузер (проверку решает человек).

        Использует постоянный профиль browser_profile/ — куки, PoW и
        Qrator-проверка сохраняются между запусками. Если Авито показал
        страницу с капчей/галочкой, программа не закрывает окно сразу,
        а ждёт, пока пользователь пройдёт проверку.
        """
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except ImportError as exc:
            raise AvitoError(
                "Браузерный режим требует Playwright.\n"
                "Установите: pip install playwright\n"
                f"и браузер: {_playwright_install_cmd()}"
            ) from exc

        html = ""
        ctx = None
        browser = None
        try:
            with sync_playwright() as p:
                launch_opts = {
                    "headless": False,
                    "args": [
                        "--disable-blink-features=AutomationControlled",
                        "--start-maximized",
                    ],
                }
                if self.proxy:
                    launch_opts["proxy"] = {"server": self.proxy}
                try:
                    os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)
                except Exception:
                    pass
                ctx = None
                if os.path.isdir(BROWSER_PROFILE_DIR):
                    try:
                        ctx, _name = launch_playwright_chromium_persistent(
                            p, BROWSER_PROFILE_DIR, launch_opts,
                            context_opts={"locale": "ru-RU",
                                          "viewport": None})
                    except Exception:
                        ctx = None
                if ctx is None:
                    browser, _name = launch_playwright_chromium(p, launch_opts)
                    ctx = browser.new_context(locale="ru-RU", viewport=None)
                try:
                    ctx.add_init_script(
                        "Object.defineProperty(navigator, 'webdriver', "
                        "{get: () => false});")
                except Exception:
                    pass
                # сохранённые куки сессии подхватываем, только если в профиле
                # ещё нет кук Авито — чтобы не затереть свежие Qrator/PoW
                try:
                    existing = [c for c in ctx.cookies()
                                if "avito" in (c.get("domain") or "")]
                    if not existing:
                        cookies_path = os.path.join(
                            APP_DIR, "session_cookies.json")
                        with open(cookies_path, encoding="utf-8") as f:
                            data = json.load(f)
                        valid = [c for c in data
                                 if isinstance(c, dict) and c.get("name")
                                 and c.get("value")]
                        if valid:
                            ctx.add_cookies(valid)
                except Exception:
                    pass
                pages = getattr(ctx, "pages", None) or []
                page = pages[0] if pages else ctx.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                if progress:
                    progress("Браузер открыт — если появилась проверка, "
                             "реши её…", None, None)
                # ждём, пока на странице не появится выдача: если это
                # проверка Авито — человек решает её в окне браузера
                deadline = time.time() + 180
                blocked_since = None
                last_note = time.time()
                while time.time() < deadline:
                    try:
                        html = page.content()
                    except Exception:
                        time.sleep(1)
                        continue
                    if "data-mfe-state" in html:
                        break
                    captcha = _has_firewall_captcha(html)
                    low_head = html[:4000].lower()
                    is_block = ("доступ ограничен" in low_head
                                or "проблема с ip" in low_head)
                    if captcha:
                        blocked_since = None
                        if progress and time.time() - last_note > 8:
                            last_note = time.time()
                            progress("Авито просит проверку — реши её в окне "
                                     "браузера (галочка/капча)…", None, None)
                    elif is_block:
                        if blocked_since is None:
                            blocked_since = time.time()
                        elif time.time() - blocked_since > 8:
                            break  # блок без капчи — ждать нечего
                    else:
                        blocked_since = None
                        if progress and time.time() - last_note > 8:
                            last_note = time.time()
                            progress("Жду загрузки страницы Авито…",
                                     None, None)
                    time.sleep(1.5)
                # забираем свежие куки из браузера в нашу сессию
                changed = False
                try:
                    for c in ctx.cookies():
                        if "avito" in (c.get("domain") or ""):
                            self.session.cookies.set(
                                c["name"], c["value"],
                                domain=c.get("domain") or "",
                                path=c.get("path") or "/")
                            changed = True
                except Exception:
                    pass
                if changed:
                    self._session_version += 1
        finally:
            try:
                if ctx is not None:
                    ctx.close()
                elif browser is not None:
                    browser.close()
            except Exception:
                pass
        if AvitoClient.html_looks_blocked(html):
            if _has_firewall_captcha(html):
                raise AvitoCaptchaError(
                    "Проверка Авито не пройдена (окно браузера закрыто "
                    "или время вышло).\nПовтори поиск — откроется окно "
                    "с проверкой, пройди её.")
            raise AvitoIpBlockError(self._ip_block_message())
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
            headers = dict(_BASE_HEADERS)
            headers.update({
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,"
                          "image/*,*/*;q=0.8",
                "Referer": BASE_URL + "/",
            })
            resp = self.session.get(url, timeout=15, headers=headers)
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
