#!/usr/bin/env bash
# Удаление Avito Hunter (запуск: ./uninstall.sh)
cd "$(dirname "$0")" || exit 1
APP_DIR="$(pwd)"

echo "============================================"
echo "   УДАЛЕНИЕ AVITO HUNTER"
echo "============================================"
echo "Папка программы: $APP_DIR"
echo

read -r -p "1) Удалить ярлык из меню приложений? [Y/n] " a1
case "$a1" in
    n|N|нет|Нет) ;;
    *)
        rm -f "$HOME/.local/share/applications/avito-hunter.desktop"
        rm -f "$HOME/Desktop/avito-hunter.desktop"
        update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
        echo "   Ярлык удалён."
        ;;
esac

read -r -p "2) Удалить личные данные (сессия Авито, настройки, кэши)? [Y/n] " a2
case "$a2" in
    n|N|нет|Нет) ;;
    *)
        rm -f session_cookies.json config.json cpu_scores.json gpu_scores.json favorites.json
        rm -rf browser_profile
        echo "   Личные данные удалены."
        ;;
esac

read -r -p "3) Удалить библиотеки (.venv — ставились только в папку программы)? [Y/n] " a3
case "$a3" in
    n|N|нет|Нет) ;;
    *)
        rm -rf .venv
        echo "   .venv удалён."
        ;;
esac

rm -rf /tmp/avito-hunter-chrome-copy 2>/dev/null || true

echo
read -r -p "4) Удалить папку программы целиком ($APP_DIR)? [y/N] " a4
case "$a4" in
    y|Y|да|Да)
        cd /
        ( setsid bash -c 'sleep 1; rm -rf "$1"' _ "$APP_DIR" >/dev/null 2>&1 & )
        echo "   Папка будет удалена через секунду."
        ;;
    *)
        echo "   Папка оставлена: $APP_DIR"
        echo "   Удалить вручную:  rm -rf \"$APP_DIR\""
        ;;
esac

echo
echo "============================================"
echo " Что установщик менял в системе:"
echo "  • Ярлык ~/.local/share/applications/avito-hunter.desktop"
echo "  • Пакет tk (pacman) — только если его не было и ты согласился"
echo "    Если tk больше не нужен:  sudo pacman -Rns tk"
echo "  • Остальное (requests, customtkinter, Pillow, beautifulsoup4)"
echo "    лежит только внутри .venv в папке программы."
echo "============================================"
