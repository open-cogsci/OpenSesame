#!/usr/bin/env bash
# Build the Windows environment for OpenSesame (win64).
#
# Usage (Git Bash):
#   ./build-env.sh                 # Python 3.14 (default)
#   PYTHON_VERSION=3.10 ./build-env.sh
#
# Requires the exact uv version from scripts/versions.env. PYTHON_VERSION selects
# the 3.10 or 3.14 series; versions.env selects the exact maintenance release.
# Produces a self-contained python-build-standalone prefix at
# ./env/opensesame-py<tag>, installs the fully pinned target lockfile, installs
# opensesame-core from the local checkout with --no-deps, and copies the Windows
# launchers/icons into the environment.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"
export PYTHON_VERSION="${PYTHON_VERSION:-3.14}"
# shellcheck disable=SC1091
source "${REPO_ROOT}/scripts/versions.env"

case "${PYTHON_VERSION}" in
  3.10) EXACT_PYTHON_VERSION="${PYTHON_310_VERSION}" ;;
  3.14) EXACT_PYTHON_VERSION="${PYTHON_314_VERSION}" ;;
  *)
    echo "Error: PYTHON_VERSION must be 3.10 or 3.14" >&2
    exit 1
    ;;
esac

PY_TAG="py${PYTHON_VERSION//./}"
ENV_NAME="opensesame-${PY_TAG}"
ENV_DIR="${SCRIPT_DIR}/env/${ENV_NAME}"
LOCK="${SCRIPT_DIR}/environment-${PY_TAG}-win64.txt"

if [[ ! -f "${LOCK}" ]]; then
  echo "Error: no lockfile ${LOCK}" >&2
  echo "Generate all lockfiles with scripts/compile-lockfiles.sh" >&2
  exit 1
fi

UV_BIN="${UV:-uv}"
command -v "${UV_BIN}" >/dev/null 2>&1 || {
  echo "uv not found on PATH — install uv ${UV_VERSION}: https://docs.astral.sh/uv/" >&2
  exit 1
}
ACTUAL_UV_VERSION="$("${UV_BIN}" --version | awk '{print $2}')"
if [[ "${ACTUAL_UV_VERSION}" != "${UV_VERSION}" ]]; then
  echo "Error: builds require uv ${UV_VERSION} (found ${ACTUAL_UV_VERSION})" >&2
  exit 1
fi

# uv is a native Windows binary and needs Windows-style paths.
OPENSESAME_SRC_WIN="$(cygpath -m "${OPENSESAME_SRC}")"

# python-build-standalone is a relocatable prefix (python.exe, Lib/, DLLs/), so
# copying it gives a conda-env-equivalent layout without conda.
"${UV_BIN}" python install "${EXACT_PYTHON_VERSION}" --install-dir "$(cygpath -m "${SCRIPT_DIR}/.python")"
PYDIR="$(find "${SCRIPT_DIR}/.python" -maxdepth 1 -type d -name "cpython-${EXACT_PYTHON_VERSION}-*" | head -1)"
if [[ -z "${PYDIR}" ]]; then
  echo "Error: could not locate installed CPython under ${SCRIPT_DIR}/.python" >&2
  exit 1
fi

rm -rf "${ENV_DIR}"
mkdir -p "${SCRIPT_DIR}/env"
cp -R "${PYDIR}" "${ENV_DIR}"

# Allow uv to install into this prefix (it ships an EXTERNALLY-MANAGED marker).
rm -f "${ENV_DIR}/Lib/EXTERNALLY-MANAGED"

# Locked dependencies, then OpenSesame itself from the local checkout. The
# lockfile is a flattened environment, so --no-deps is required: without it the
# installer would re-resolve intentionally excluded transitive dependencies
# (or pull opensesame-core from PyPI) during installation.
PYEXE="$(cygpath -m "${ENV_DIR}/python.exe")"
LOCK_WIN="$(cygpath -m "${LOCK}")"
"${UV_BIN}" pip install --python "${PYEXE}" --system --no-deps -r "${LOCK_WIN}"
"${UV_BIN}" pip install --python "${PYEXE}" --system --no-deps "${OPENSESAME_SRC_WIN}"

# Smoke-test the bundled runtime. Besides catching missing dependencies, this
# verifies that intentionally excluded packages were not reintroduced.
(
  cd "${SCRIPT_DIR}"
  PYTHONDONTWRITEBYTECODE=1 "${PYEXE}" -I - <<'PYTEST'
import importlib
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

for module in (
    "libqtopensesame.__main__",
    "qtpy.QtWebEngineWidgets",
    "pygame",
    "psychopy",
    "pyqt_code_editor",
):
    importlib.import_module(module)

for module in ("ffpyplayer", "gevent", "tables", "pywinhook"):
    try:
        importlib.import_module(module)
    except ImportError:
        pass
    else:
        raise RuntimeError(f"unexpectedly bundled excluded package: {module}")


from PyQt6.QtWidgets import QApplication

app = QApplication(["opensesame"])
if not app.libraryPaths():
    raise RuntimeError("Qt plugin initialization failed")

print("binary-build smoke test passed")
PYTEST
)

# Bundle launchers and icons.
cp "${SCRIPT_DIR}/py/opensesame.py" "${SCRIPT_DIR}/py/sigmund-analyst.py" \
  "${ENV_DIR}/Lib/site-packages/"
cp "${SCRIPT_DIR}/bat/opensesame.bat" "${SCRIPT_DIR}/bat/sigmund-analyst.bat" \
  "${ENV_DIR}/"
mkdir -p "${ENV_DIR}/share/icons"
cp "${SCRIPT_DIR}/ico/"*.ico "${ENV_DIR}/share/icons/"

echo "Environment built at ${ENV_DIR}"
