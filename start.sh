#!/usr/bin/env bash
# Запуск Avito Hunter на Linux
cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PY="python3"
else
    echo "Python не найден. Установи: sudo pacman -S python tk"
    exit 1
fi

exec "$PY" main.py
