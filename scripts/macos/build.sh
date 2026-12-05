#!/usr/bin/env bash
# Build the macOS .app bundle and .dmg for OpenSesame.
#
# Usage (run from anywhere):
#   ./build.sh                 # py313, arch from $ARCH (default x64)
#   ARCH=arm64 ./build.sh      # Apple Silicon
#   PYTHON_VERSION=3.12 ./build.sh
#
# Produces opensesame_<version>-py<NNN>-macos-<arch>-1.dmg in this directory.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
export ARCH="${ARCH:-x64}"

./build-env.sh "${PYTHON_VERSION}"

export PYTHON_VERSION
"${PYTHON:-python}" conda_env_to_app.py settings.py --clear --build --dmg
