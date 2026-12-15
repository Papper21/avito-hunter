@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "python\pythonw.exe" (
  echo Не найден python\pythonw.exe — распакуйте архив полностью!
  pause
  exit /b 1
)
start "" "%~dp0python\pythonw.exe" "%~dp0main.py"
