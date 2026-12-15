#!/usr/bin/env python3
"""Обновить куки сессии Авито из профиля Chrome.

Запуск:  .venv/bin/python update_cookies.py  (или ./update_cookies.sh)

Как это работает:
1. Копирует профиль Chrome во временную папку.
2. Запускает Chrome (откроется окно на пару секунд).
3. Открывает avito.ru и сохраняет куки в session_cookies.json.

Перед запуском закрой Chrome (если он открыт), чтобы куки в копии
профиля были актуальными.
"""

import json
import os
import shutil
import subprocess
import sys
import time

import requests

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_SRC = os.path.expanduser("~/.config/google-chrome")
PROFILE_TMP = "/tmp/avito-hunter-chrome-copy"
OUT_PATH = os.path.join(APP_DIR, "session_cookies.json")

CHROME_CANDIDATES = (
    "/opt/google/chrome/chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)


def find_chrome() -> str | None:
    for path in CHROME_CANDIDATES:
        if os.path.exists(path):
            return path
    return shutil.which("google-chrome") or shutil.which("chromium")


def main() -> int:
    chrome = find_chrome()
    if not chrome:
        print("[ОШИБКА] Chrome не найден")
        return 1
    if not os.path.isdir(PROFILE_SRC):
        print(f"[ОШИБКА] Профиль Chrome не найден: {PROFILE_SRC}")
        return 1

    print("Копирую профиль Chrome...")
    if os.path.exists(PROFILE_TMP):
        shutil.rmtree(PROFILE_TMP, ignore_errors=True)
    shutil.copytree(
        PROFILE_SRC, PROFILE_TMP,
        ignore=shutil.ignore_patterns(
            "Cache", "Code Cache", "GPUCache", "Service Worker",
            "DawnCache", "GrShaderCache", "Crashpad", "component_crx_cache",
            "BrowserMetrics", "CertificateRevocation"),
    )

    print("Запускаю Chrome (появится окно)...")
    proc = subprocess.Popen(
        [chrome, "--remote-debugging-port=9222",
         f"--user-data-dir={PROFILE_TMP}", "--no-first-run", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    ready = False
    for _ in range(60):
        try:
            requests.get("http://127.0.0.1:9222/json/version", timeout=2)
            ready = True
            break
        except Exception:
            time.sleep(0.5)
    if not ready:
        print("[ОШИБКА] Chrome не запустился с отладкой")
        proc.terminate()
        return 1

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
            ctx = browser.contexts[0]
            page = ctx.new_page()
            page.goto("https://www.avito.ru/", wait_until="domcontentloaded",
                      timeout=60000)
            page.wait_for_timeout(5000)
            html = page.content()
            if "Доступ ограничен" in html:
                print("[ВНИМАНИЕ] Авито показал блокировку даже в браузере — "
                      "смените сеть/прокси и попробуйте ещё раз.")
            cookies = ctx.cookies()
            avito = [c for c in cookies if "avito" in (c.get("domain") or "")]
            browser.close()
    except ImportError:
        print("[ОШИБКА] Не установлен playwright: "
              ".venv/bin/pip install playwright")
        proc.terminate()
        return 1
    finally:
        proc.terminate()
        # не оставляем копию профиля с куками
        shutil.rmtree(PROFILE_TMP, ignore_errors=True)

    json.dump(avito, open(OUT_PATH, "w"), ensure_ascii=False, indent=1)
    os.chmod(OUT_PATH, 0o600)
    print(f"OK: сохранено {len(avito)} кук Авито в {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
