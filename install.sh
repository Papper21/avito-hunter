#!/usr/bin/env bash
# Установка Avito Hunter на Arch Linux (запуск: ./install.sh)
set -e
cd "$(dirname "$0")"

echo "============================================"
echo "   УСТАНОВКА AVITO HUNTER (Arch Linux)"
echo "============================================"
echo

if ! command -v python3 >/dev/null 2>&1; then
    echo "[ОШИБКА] Python не найден. Установи: sudo pacman -S python"
    exit 1
fi

if ! python3 -c "import tkinter" 2>/dev/null; then
    echo "Не хватает библиотеки tk — она нужна для окна программы."
    read -r -p "Установить tk сейчас (sudo pacman -S tk)? [y/n] " ans
    if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
        sudo pacman -S tk
    else
        echo "Выполни вручную:  sudo pacman -S tk"
        echo "и запусти ./install.sh ещё раз."
        exit 1
    fi
fi

echo "Создаю виртуальное окружение..."
python3 -m venv .venv

echo "Устанавливаю библиотеки (пару минут)..."
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt

chmod +x start.sh update_cookies.sh install.sh 2>/dev/null || true

# ярлык в меню приложений
APPS="$HOME/.local/share/applications"
mkdir -p "$APPS"
cat > "$APPS/avito-hunter.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Avito Hunter
Comment=Поиск выгодных ноутбуков на Авито
Exec=$(pwd)/start.sh
Path=$(pwd)
Icon=$(pwd)/assets/icon.png
Terminal=false
Categories=Utility;Network;
EOF
chmod +x "$APPS/avito-hunter.desktop"
update-desktop-database "$APPS" 2>/dev/null || true

echo
echo "============================================"
echo "   ГОТОВО!"
echo "   Запуск:  ./start.sh"
echo "   или найди «Avito Hunter» в меню приложений"
echo "============================================"
