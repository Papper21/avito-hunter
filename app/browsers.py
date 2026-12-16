"""Поддержка разных системных браузеров для входа в Авито.

Chromium-семейство (Chrome, Chromium, Vivaldi, Brave, Edge, Яндекс, Opera):
  тот же механизм, что и раньше — копия профиля + запуск с CDP-портом
  (Playwright подключается через connect_over_cdp).

Firefox:
  CDP нет — куки читаются напрямую из cookies.sqlite профиля
  (на Linux они не шифруются). Можно взять готовую сессию из профиля
  Firefox или запустить Firefox с временным профилем для входа.
"""

import configparser
import glob
import os
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass


@dataclass
class BrowserInfo:
    key: str
    title: str
    family: str                     # "chromium" | "firefox"
    binary_paths: tuple             # сначала абсолютные пути, потом имена в PATH
    config_candidates: tuple        # возможные папки профиля
    proc_names: tuple               # имена процессов для pgrep -x

    def find_binary(self) -> str | None:
        for p in self.binary_paths:
            if p.startswith("/") or p.startswith("%"):
                if os.path.exists(os.path.expandvars(p)):
                    return os.path.expandvars(p)
            else:
                found = shutil.which(p)
                if found:
                    return found
        return None

    def config_dir(self) -> str | None:
        for c in self.config_candidates:
            p = os.path.expanduser(os.path.expandvars(c))
            if os.path.isdir(p):
                return p
        return None

    def is_running(self) -> bool:
        if os.name == "nt":
            try:
                r = subprocess.run(["tasklist"], capture_output=True, text=True)
                out = (r.stdout or "").lower()
                for name in self.proc_names:
                    if f"{name.lower()}.exe" in out:
                        return True
            except Exception:
                pass
            return False
        for name in self.proc_names:
            try:
                r = subprocess.run(["pgrep", "-x", name],
                                   capture_output=True, text=True)
                if r.stdout.strip():
                    return True
            except FileNotFoundError:
                return False
        return False


BROWSERS = [
    BrowserInfo(
        key="chrome", title="Google Chrome", family="chromium",
        binary_paths=("/opt/google/chrome/chrome", "/usr/bin/google-chrome",
                      "/usr/bin/google-chrome-stable",
                      "google-chrome", "google-chrome-stable"),
        config_candidates=("~/.config/google-chrome",),
        proc_names=("chrome",),
    ),
    BrowserInfo(
        key="chromium", title="Chromium", family="chromium",
        binary_paths=("/usr/bin/chromium", "/usr/bin/chromium-browser",
                      "chromium", "chromium-browser"),
        config_candidates=("~/.config/chromium",),
        proc_names=("chromium",),
    ),
    BrowserInfo(
        key="vivaldi", title="Vivaldi", family="chromium",
        binary_paths=("/usr/bin/vivaldi", "/usr/bin/vivaldi-stable",
                      "/opt/vivaldi/vivaldi", "vivaldi", "vivaldi-stable"),
        config_candidates=("~/.config/vivaldi",),
        proc_names=("vivaldi-bin", "vivaldi"),
    ),
    BrowserInfo(
        key="brave", title="Brave", family="chromium",
        binary_paths=("/usr/bin/brave", "/usr/bin/brave-browser",
                      "/opt/brave.com/brave/brave", "brave", "brave-browser"),
        config_candidates=("~/.config/BraveSoftware/Brave-Browser",),
        proc_names=("brave", "brave-browser"),
    ),
    BrowserInfo(
        key="edge", title="Microsoft Edge", family="chromium",
        binary_paths=("/usr/bin/microsoft-edge-stable",
                      "/usr/bin/microsoft-edge",
                      "/opt/microsoft/msedge/microsoft-edge",
                      "microsoft-edge-stable", "microsoft-edge"),
        config_candidates=("~/.config/microsoft-edge",),
        proc_names=("msedge",),
    ),
    BrowserInfo(
        key="yandex", title="Яндекс Браузер", family="chromium",
        binary_paths=("/usr/bin/yandex-browser",
                      "/usr/bin/yandex-browser-stable",
                      "/opt/yandex/browser/yandex-browser",
                      "yandex-browser", "yandex-browser-stable"),
        config_candidates=("~/.config/yandex-browser",),
        proc_names=("yandex_browser", "yandex-browser"),
    ),
    BrowserInfo(
        key="opera", title="Opera", family="chromium",
        binary_paths=("/usr/bin/opera", "opera"),
        config_candidates=("~/.config/opera",),
        proc_names=("opera",),
    ),
    BrowserInfo(
        key="firefox", title="Mozilla Firefox", family="firefox",
        binary_paths=("/usr/bin/firefox", "/usr/lib/firefox/firefox", "firefox"),
        config_candidates=("~/.mozilla/firefox",
                           "~/snap/firefox/common/.mozilla/firefox",
                           "~/.var/app/org.mozilla.firefox/.mozilla/firefox"),
        proc_names=("firefox", "firefox-bin"),
    ),
]


# дополнительные пути для Windows
if os.name == "nt":
    _WIN_EXTRA = {
        "chrome": (
            (r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
             r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
             r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            (r"~\AppData\Local\Google\Chrome\User Data",),
        ),
        "chromium": (
            (r"%LOCALAPPDATA%\Chromium\Application\chrome.exe",),
            (r"~\AppData\Local\Chromium\User Data",),
        ),
        "vivaldi": (
            (r"%LOCALAPPDATA%\Vivaldi\Application\vivaldi.exe",
             r"%PROGRAMFILES%\Vivaldi\Application\vivaldi.exe"),
            (r"~\AppData\Local\Vivaldi\User Data",),
        ),
        "brave": (
            (r"%PROGRAMFILES%\BraveSoftware\Brave-Browser\Application\brave.exe",
             r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
            (r"~\AppData\Local\BraveSoftware\Brave-Browser\User Data",),
        ),
        "edge": (
            (r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe",
             r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe"),
            (r"~\AppData\Local\Microsoft\Edge\User Data",),
        ),
        "yandex": (
            (r"%LOCALAPPDATA%\Yandex\YandexBrowser\Application\browser.exe",
             r"%PROGRAMFILES%\Yandex\YandexBrowser\Application\browser.exe"),
            (r"~\AppData\Local\Yandex\YandexBrowser\User Data",),
        ),
        "opera": (
            (r"%LOCALAPPDATA%\Programs\Opera\opera.exe",
             r"%PROGRAMFILES%\Opera\opera.exe"),
            (r"~\AppData\Roaming\Opera Software\Opera Stable",),
        ),
        "firefox": (
            (r"%PROGRAMFILES%\Mozilla Firefox\firefox.exe",
             r"%PROGRAMFILES(X86)%\Mozilla Firefox\firefox.exe"),
            (r"~\AppData\Roaming\Mozilla\Firefox",),
        ),
    }
    for _b in BROWSERS:
        _extra = _WIN_EXTRA.get(_b.key)
        if _extra:
            _b.binary_paths = _extra[0] + _b.binary_paths
            _b.config_candidates = _extra[1] + _b.config_candidates


def get_browser(key: str) -> BrowserInfo | None:
    for b in BROWSERS:
        if b.key == key:
            return b
    return None


def detect_installed() -> list[BrowserInfo]:
    """Установленные в системе браузеры из списка поддерживаемых."""
    return [b for b in BROWSERS if b.find_binary()]


def chromium_browsers() -> list[tuple[str, str]]:
    """Установленные Chromium-браузеры: [(название, путь к исполняемому файлу)].

    Используются как запасной вариант для «Браузерного режима», если
    Chromium от Playwright ещё не скачан (на Windows всегда есть Edge).
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for b in BROWSERS:
        if b.family != "chromium":
            continue
        exe = b.find_binary()
        if exe and exe not in seen:
            seen.add(exe)
            out.append((b.title, exe))
    return out


# ---------------------------------------------------------------- Firefox

def _profiles_from_ini(base: str) -> list[str]:
    """Профили Firefox из profiles.ini (+ резервный поиск каталогов)."""
    dirs: list[str] = []
    default_dir = ""
    ini = os.path.join(base, "profiles.ini")
    if os.path.isfile(ini):
        cp = configparser.ConfigParser()
        try:
            cp.read(ini, encoding="utf-8")
        except Exception:
            cp = None
        if cp is not None:
            for sec in cp.sections():
                if not sec.startswith("Profile"):
                    continue
                path = cp.get(sec, "Path", fallback="")
                if not path:
                    continue
                is_rel = cp.get(sec, "IsRelative", fallback="1") == "1"
                full = os.path.join(base, path) if is_rel else path
                if full not in dirs:
                    dirs.append(full)
            for sec in cp.sections():
                if sec.startswith("Install"):
                    d = cp.get(sec, "Default", fallback="")
                    if d:
                        cand = os.path.join(base, d)
                        if os.path.isdir(cand):
                            default_dir = cand
    for p in sorted(glob.glob(os.path.join(base, "*.default*"))):
        if os.path.isdir(p) and p not in dirs:
            dirs.append(p)
    if default_dir and default_dir in dirs:
        dirs.remove(default_dir)
        dirs.insert(0, default_dir)
    return [d for d in dirs if os.path.isdir(d)]


def firefox_profile_dirs() -> list[str]:
    """Все найденные профили Firefox (обычный, snap, flatpak)."""
    ff = get_browser("firefox")
    if not ff:
        return []
    out: list[str] = []
    for cand in ff.config_candidates:
        base = os.path.expanduser(cand)
        if os.path.isdir(base):
            for d in _profiles_from_ini(base):
                if d not in out:
                    out.append(d)
    return out


def read_firefox_cookies(profile_dir: str) -> list[dict]:
    """Куки Авито из cookies.sqlite профиля Firefox (Playwright-формат)."""
    src = os.path.join(profile_dir, "cookies.sqlite")
    if not os.path.isfile(src):
        return []
    tmpdir = tempfile.mkdtemp(prefix="avito-ff-cookies-")
    try:
        for suffix in ("", "-wal", "-shm"):
            s = src + suffix
            if os.path.isfile(s):
                shutil.copy2(s, os.path.join(tmpdir, "cookies.sqlite" + suffix))
        con = sqlite3.connect(os.path.join(tmpdir, "cookies.sqlite"))
        try:
            rows = con.execute(
                "SELECT name, value, host, path FROM moz_cookies "
                "WHERE host LIKE '%avito%'").fetchall()
        finally:
            con.close()
        return [{"name": str(n), "value": str(v),
                 "domain": str(h), "path": str(p or "/")}
                for n, v, h, p in rows]
    except Exception:
        return []
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def find_firefox_session() -> tuple[str, list[dict]] | None:
    """Найти профиль Firefox с куками Авито -> (папка профиля, куки)."""
    for prof in firefox_profile_dirs():
        cookies = read_firefox_cookies(prof)
        if cookies:
            return prof, cookies
    return None


def firefox_temp_profile() -> str:
    """Создать временный профиль Firefox для входа в Авито."""
    d = os.path.join(tempfile.gettempdir(), "avito-hunter-firefox-profile")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    return d
