"""Фоновая проверка новых версий на GitHub Releases."""

from __future__ import annotations

import re

LATEST_RELEASE_API = (
    "https://api.github.com/repos/Papper21/avito-hunter/releases/latest"
)
RELEASES_PAGE_URL = "https://github.com/Papper21/avito-hunter/releases/latest"


def parse_version(text: str) -> tuple[int, ...]:
    """Превратить «v1.4» или «1.4.2» в кортеж чисел для сравнения."""
    nums = re.findall(r"\d+", str(text or ""))
    if not nums:
        return ()
    return tuple(int(x) for x in nums[:4])


def is_newer(remote_version: str, current_version: str) -> bool:
    """Новая ли версия remote_version по сравнению с current_version."""
    remote = parse_version(remote_version)
    current = parse_version(current_version)
    if not remote or not current:
        return False
    # выравниваем длину: 1.4 == 1.4.0
    size = max(len(remote), len(current))
    remote = remote + (0,) * (size - len(remote))
    current = current + (0,) * (size - len(current))
    return remote > current


def check_latest_release(current_version: str, timeout: float = 5.0,
                         http_get=None) -> dict | None:
    """Проверить последний релиз GitHub.

    Возвращает словарь {"version", "tag", "url", "name"} только если
    доступна версия новее current_version. Любые сетевые/форматные ошибки
    тихо игнорируются (фоновая проверка не должна мешать работе).
    """
    if http_get is None:
        try:
            import requests
        except Exception:
            return None
        http_get = requests.get
    try:
        resp = http_get(
            LATEST_RELEASE_API,
            timeout=timeout,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"AvitoHunter/{current_version}",
            },
        )
        if getattr(resp, "status_code", 0) != 200:
            return None
        data = resp.json()
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    tag = str(data.get("tag_name") or "").strip()
    if not tag or not is_newer(tag, current_version):
        return None
    version = re.sub(r"^[vV]", "", tag)
    url = str(data.get("html_url") or RELEASES_PAGE_URL)
    name = str(data.get("name") or tag)
    return {"version": version, "tag": tag, "url": url, "name": name}
