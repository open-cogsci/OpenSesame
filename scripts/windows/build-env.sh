#!/usr/bin/env bash
# Build the Windows environment for OpenSesame (py313, win64).
#
# Usage (Git Bash on windows-latest, or any Windows machine with Git Bash):
#   ./build-env.sh
#
# Requires: uv on PATH (astral-sh/setup-uv in CI). No conda.
# Produces a self-contained environment at ./env/opensesame-py313: a
# uv-managed CPython (python-build-standalone) plus the fully pinned
# packages from environment-py313-win64.txt. pack.sh creates the .exe
# installer and .zip archive.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"

PYTHON_VERSION="3.13"
PY_TAG="py313"
ENV_NAME="opensesame-${PY_TAG}"
ENV_DIR="${SCRIPT_DIR}/env/${ENV_NAME}"
LOCK="${SCRIPT_DIR}/environment-${PY_TAG}-win64.txt"

if [[ ! -f "${LOCK}" ]]; then
  echo "Error: no lockfile ${LOCK}" >&2
  echo "Generate it with: uv pip compile requirements.in -o $(basename "${LOCK}") \\" >&2
  echo "  --python-version ${PYTHON_VERSION} --python-platform x86_64-pc-windows-msvc" >&2
  exit 1
fi

command -v uv >/dev/null 2>&1 || {
  echo "uv not found on PATH — install it: https://docs.astral.sh/uv/" >&2
  exit 1
}

# OpenSesame is installed from the local checkout, not PyPI.
OPENSESAME_SRC_WIN="$(cygpath -m "${OPENSESAME_SRC}")"

# 1. Self-contained CPython: uv's python-build-standalone distribution is a
#    relocatable prefix (python.exe, Lib/, DLLs/), so copying it gives us a
#    conda-env-equivalent layout without conda.
#    cygpath -m: uv is a native Windows binary and needs Windows-style paths.
uv python install "${PYTHON_VERSION}" --install-dir "$(cygpath -m "${SCRIPT_DIR}/.python")"
PYDIR="$(find "${SCRIPT_DIR}/.python" -maxdepth 1 -type d -name "cpython-${PYTHON_VERSION}.*" | head -1)"
if [[ -z "${PYDIR}" ]]; then
  echo "Error: could not locate installed CPython under ${SCRIPT_DIR}/.python" >&2
  exit 1
fi

rm -rf "${ENV_DIR}"
mkdir -p "${SCRIPT_DIR}/env"
mv "${PYDIR}" "${ENV_DIR}"

# Allow uv to install into this prefix (it ships an EXTERNALLY-MANAGED marker).
rm -f "${ENV_DIR}/Lib/EXTERNALLY-MANAGED"

# 2. Locked environment, then OpenSesame itself from the local checkout.
#    All of opensesame-core's dependencies are pinned inside the lockfile, so
#    --no-deps keeps the env exactly as reviewed.
PYEXE="$(cygpath -m "${ENV_DIR}/python.exe")"
LOCK_WIN="$(cygpath -m "${LOCK}")"
uv pip install --python "${PYEXE}" --system -r "${LOCK_WIN}"
uv pip install --python "${PYEXE}" --system --no-deps "${OPENSESAME_SRC_WIN}"

# Bundle launchers, icons, Qt configs and Jupyter kernel (mirrors the
# upstream build.bat copy steps).
cp "${SCRIPT_DIR}/py/opensesame.py" "${SCRIPT_DIR}/py/sigmund-analyst.py" \
  "${ENV_DIR}/Lib/site-packages/"
cp "${SCRIPT_DIR}/bat/opensesame.bat" "${SCRIPT_DIR}/bat/sigmund-analyst.bat" \
  "${ENV_DIR}/"
mkdir -p "${ENV_DIR}/share/icons"
cp "${SCRIPT_DIR}/ico/opensesame.ico" "${SCRIPT_DIR}/ico/sigmund-analyst.ico" \
  "${ENV_DIR}/share/icons/"
cp "${SCRIPT_DIR}/misc/qt-root.conf" "${ENV_DIR}/qt.conf"
mkdir -p "${ENV_DIR}/Library/bin"
cp "${SCRIPT_DIR}/misc/qt-library.conf" "${ENV_DIR}/Library/bin/qt.conf"
mkdir -p "${ENV_DIR}/share/jupyter/kernels/python3"
cp "${SCRIPT_DIR}/misc/kernel.json" "${ENV_DIR}/share/jupyter/kernels/python3/"
