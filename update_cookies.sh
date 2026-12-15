#!/usr/bin/env bash
# Обновить куки сессии Авито (закройте Chrome перед запуском)
cd "$(dirname "$0")"
exec .venv/bin/python update_cookies.py
