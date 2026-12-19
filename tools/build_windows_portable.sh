#!/usr/bin/env bash
# Сборка портативной версии Avito Hunter для Windows 10/11 (x64).
# Запускать на Linux с доступом в интернет (curl, tar, python3 + pip).
# Результат: dist/avito-hunter-windows-portable.zip
#
# В архиве НЕ будет личных данных: session_cookies.json, config.json,
# favorites.json в сборку не копируются (см. .gitignore).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="${BUILD_DIR:-/tmp/avito-hunter-winbuild}"
OUT="$ROOT/dist"
PY_VER="3.12.16"
PY_TAG="20261211"

mkdir -p "$BUILD" "$OUT"
cd "$BUILD"

echo "== 1. Портативный Python $PY_VER (python-build-standalone, с Tkinter)"
if [ ! -f python-win.tar.gz ]; then
  curl -L -o python-win.tar.gz \
    "https://github.com/astral-sh/python-build-standalone/releases/download/${PY_TAG}/cpython-${PY_VER}%2B${PY_TAG}-x86_64-pc-windows-msvc-install_only.tar.gz"
fi
rm -rf pywin && mkdir pywin && tar -xzf python-win.tar.gz -C pywin

echo "== 2. Windows-колёса библиотек"
mkdir -p wheels
python3 -m pip download --only-binary=:all: --platform win_amd64 \
  --python-version 3.12 --implementation cp --abi cp312 -d wheels \
  requests curl_cffi customtkinter Pillow beautifulsoup4 playwright

echo "== 3. Сборка AvitoHunter-Windows"
APP="$BUILD/AvitoHunter-Windows"
rm -rf "$APP" && mkdir -p "$APP/app" "$APP/assets" "$APP/tests"
cp -r pywin/python "$APP/python"

# чистим лишнее из Python (заголовки, отладочные символы, тесты, pip)
PY="$APP/python"
find "$PY" -name "*.pdb" -delete
rm -rf "$PY/include" "$PY/libs" "$PY/Lib/venv" "$PY/Lib/ensurepip" \
       "$PY/Lib/idlelib" "$PY/Lib/turtledemo" "$PY/Lib/pydoc_data" \
       "$PY/Lib/lib2to3" "$PY/Lib/test" "$PY/tcl/nmake" \
       "$PY/Lib/site-packages/pip" "$PY"/Lib/site-packages/pip-*.dist-info
find "$PY" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true

# распаковываем колёса в site-packages
python3 - "$APP/python/Lib/site-packages" wheels/*.whl <<'PYEOF'
import sys, zipfile
dest, wheels = sys.argv[1], sys.argv[2:]
for w in wheels:
    with zipfile.ZipFile(w) as z:
        z.extractall(dest)
PYEOF

# код программы и базы (только общие файлы, без личных данных!)
cp "$ROOT/main.py" "$ROOT/requirements.txt" "$APP/"
cp "$ROOT"/app/*.py "$APP/app/"
cp "$ROOT"/assets/icon.png "$APP/assets/"
cp "$ROOT"/tests/*.py "$APP/tests/"
cp "$ROOT/cpu_scores.json" "$ROOT/gpu_scores.json" "$APP/"
cp "$ROOT/AvitoHunter.bat" "$ROOT/AvitoHunter-debug.bat" "$ROOT/README-WINDOWS.txt" "$APP/"

echo "== 4. Упаковка zip"
cd "$BUILD"
python3 - "$OUT/avito-hunter-windows-portable.zip" <<'PYEOF'
import sys, zipfile, os
out = sys.argv[1]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for root, dirs, files in os.walk("AvitoHunter-Windows"):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            p = os.path.join(root, f)
            z.write(p, p)
PYEOF
echo "Готово: $OUT/avito-hunter-windows-portable.zip"
