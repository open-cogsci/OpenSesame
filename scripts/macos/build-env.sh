#!/usr/bin/env bash
# Build the macOS environment for OpenSesame.
#
# Usage:
#   ./build-env.sh                         # Python 3.14, host architecture
#   ARCH=arm64 ./build-env.sh
#   ARCH=arm64 PYTHON_VERSION=3.10 ./build-env.sh
#
# Requires the exact uv version from scripts/versions.env. PYTHON_VERSION selects
# the 3.10 or 3.14 series; versions.env selects the exact maintenance release.
# Produces a self-contained python-build-standalone prefix at
# ./env/opensesame-py<tag>, installs the fully pinned target lockfile, and then
# installs opensesame-core from the local checkout with --no-deps.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"
export PYTHON_VERSION="${PYTHON_VERSION:-3.14}"
# shellcheck disable=SC1091
source "${REPO_ROOT}/scripts/versions.env"
if [[ -z "${ARCH:-}" ]]; then
  case "$(uname -m)" in
    x86_64) ARCH=x64 ;;
    arm64) ARCH=arm64 ;;
    *) ARCH=x64 ;;
  esac
fi
export ARCH

case "${PYTHON_VERSION}" in
  3.10) EXACT_PYTHON_VERSION="${PYTHON_310_VERSION}" ;;
  3.14) EXACT_PYTHON_VERSION="${PYTHON_314_VERSION}" ;;
  *)
    echo "Error: PYTHON_VERSION must be 3.10 or 3.14" >&2
    exit 1
    ;;
esac
case "${ARCH}" in
  x64|arm64) ;;
  *)
    echo "Error: ARCH must be x64 or arm64" >&2
    exit 1
    ;;
esac

HOST_ARCH="$(uname -m)"
if [[ "${ARCH}" == "x64" && "${HOST_ARCH}" != "x86_64" ]] || \
   [[ "${ARCH}" == "arm64" && "${HOST_ARCH}" != "arm64" ]]; then
  echo "Error: ARCH=${ARCH} requires a matching macOS host architecture (found ${HOST_ARCH})" >&2
  exit 1
fi

PY_TAG="py${PYTHON_VERSION//./}"
ENV_NAME="opensesame-${PY_TAG}"
ENV_DIR="${SCRIPT_DIR}/env/${ENV_NAME}"
LOCK="${SCRIPT_DIR}/environment-${PY_TAG}-macos-${ARCH}.txt"
PYTHON_BIN="python${PYTHON_VERSION}"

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

# python-build-standalone is a relocatable prefix (bin/, lib/, include/), so
# copying it gives a conda-env-equivalent layout without conda.
"${UV_BIN}" python install "${EXACT_PYTHON_VERSION}" --install-dir "${SCRIPT_DIR}/.python"
PYDIR="$(find "${SCRIPT_DIR}/.python" -maxdepth 1 -type d -name "cpython-${EXACT_PYTHON_VERSION}-*" | head -1)"
if [[ -z "${PYDIR}" ]]; then
  echo "Error: could not locate installed CPython under ${SCRIPT_DIR}/.python" >&2
  exit 1
fi

rm -rf "${ENV_DIR}"
mkdir -p "${SCRIPT_DIR}/env"
cp -R "${PYDIR}" "${ENV_DIR}"

# Allow uv to install into this prefix (it ships an EXTERNALLY-MANAGED marker).
rm -f "${ENV_DIR}/lib/python${PYTHON_VERSION}/EXTERNALLY-MANAGED"

# Locked dependencies, then OpenSesame itself from the local checkout. The
# lockfile is a flattened environment, so --no-deps is required: without it the
# installer would re-resolve intentionally excluded transitive dependencies
# (or pull opensesame-core from PyPI) during installation.
"${UV_BIN}" pip install --python "${ENV_DIR}/bin/${PYTHON_BIN}" --system --no-deps -r "${LOCK}"
"${UV_BIN}" pip install --python "${ENV_DIR}/bin/${PYTHON_BIN}" --system --no-deps "${OPENSESAME_SRC}"

# Smoke-test the bundled runtime. Besides catching missing dependencies, this
# verifies that intentionally excluded packages were not reintroduced.
(
  cd "${SCRIPT_DIR}"
  PYTHONDONTWRITEBYTECODE=1 "${ENV_DIR}/bin/${PYTHON_BIN}" -I - <<'PYTEST'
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

echo "Environment built at ${ENV_DIR}"
