#!/usr/bin/env bash
# Build the macOS .app bundle and .dmg for OpenSesame.
#
# Usage:
#   ./pack.sh                         # Python 3.14, host architecture
#   ARCH=arm64 ./pack.sh
#   ARCH=arm64 PYTHON_VERSION=3.10 ./pack.sh
#
# Produces opensesame_<version>-py<tag>-macos-<arch>-1.dmg in ./dist.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

export PYTHON_VERSION="${PYTHON_VERSION:-3.14}"
if [[ -z "${ARCH:-}" ]]; then
  case "$(uname -m)" in
    x86_64) ARCH=x64 ;;
    arm64) ARCH=arm64 ;;
    *) ARCH=x64 ;;
  esac
fi
export ARCH

./build-env.sh

"${PYTHON:-python}" bundle_app.py settings.py --clear --build --dmg

# Exercise the packaged Qt runtime. Import tests alone do not catch plugin-path
# misconfiguration, so create a real QApplication using Qt's offscreen backend.
APP_RESOURCES="${SCRIPT_DIR}/dist/OpenSesame.app/Contents/Resources"
QT_QPA_PLATFORM=offscreen \
PYTHONHOME="${APP_RESOURCES}" \
PYTHONNOUSERSITE=1 \
PYTHONDONTWRITEBYTECODE=1 \
"${APP_RESOURCES}/bin/python${PYTHON_VERSION}" -I - <<'PYTEST'
import os

from PyQt6.QtCore import QLibraryInfo
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

app = QApplication(["opensesame"])
view = QWebEngineView()
view.setHtml("<html><body>test</body></html>")
plugin_path = QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)
if not app.libraryPaths() or not os.path.isdir(plugin_path):
    raise RuntimeError(f"invalid Qt plugin path: {plugin_path}")
print("packaged Qt runtime smoke test passed")
PYTEST
