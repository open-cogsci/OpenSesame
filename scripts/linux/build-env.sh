#!/usr/bin/env bash
# Build the Linux conda environment for OpenSesame (py313, x64).
#
# Usage:
#   ./build-env.sh
#
# Requires: conda (set CONDA_HOME if not ~/miniconda3) and the system
# libraries listed in the comments below (the CI workflow installs them).
# Produces conda env "opensesame-py313"; pack.sh then creates the tarball.
#
# The pip steps mirror linux-installer.sh (the venv-based installer shipped
# at the repo root), except opensesame-core is installed from the local
# checkout (${OPENSESAME_SRC}) instead of PyPI.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"
CONDA_HOME="${CONDA_HOME:-${HOME}/miniconda3}"

PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
CP_VERSION="cp${PYTHON_VERSION//./}"
ENV_NAME="opensesame-py${PYTHON_VERSION//./}"

if [[ -f "${CONDA_HOME}/etc/profile.d/conda.sh" ]]; then
  # shellcheck disable=SC1091
  source "${CONDA_HOME}/etc/profile.d/conda.sh"
else
  echo "Could not find conda.sh at ${CONDA_HOME}/etc/profile.d/conda.sh" >&2
  echo "Set CONDA_HOME to your conda installation root." >&2
  exit 1
fi

# wxPython has no PyPI Linux wheels; use the extras.wxpython.org build for
# Ubuntu 24.04 (cp310-cp313). Only Python 3.10+ is supported.
case "${CP_VERSION}" in
  cp310|cp311|cp312|cp313) ;;
  *)
    echo "Error: unsupported Python version ${PYTHON_VERSION} (need 3.10-3.13)" >&2
    exit 1
    ;;
esac
WXPYTHON_URL="https://extras.wxpython.org/wxPython4/extras/linux/gtk3/ubuntu-24.04/wxpython-4.2.3-${CP_VERSION}-${CP_VERSION}-linux_x86_64.whl"

conda env remove -n "${ENV_NAME}" -y || true
conda create -n "${ENV_NAME}" "python=${PYTHON_VERSION}" -y
conda activate "${ENV_NAME}"

# NOTE: do not `pip install --upgrade pip` here — clobbering the conda-managed
# pip makes conda-pack fail its consistency check.

# --- ffpyplayer handling (same stub fallback as linux-installer.sh) ---
if ! python -m pip install ffpyplayer; then
  echo "ffpyplayer unavailable — creating a stub package"
  STUB_DIR="$(mktemp -d /tmp/ffpyplayer-stub.XXXXXX)"
  mkdir -p "${STUB_DIR}/ffpyplayer"
  printf '"""Stub ffpyplayer — the real package is not available for this Python version."""\n' \
    > "${STUB_DIR}/ffpyplayer/__init__.py"
  cat > "${STUB_DIR}/setup.py" << 'STUBEOF'
from setuptools import setup, find_packages
setup(name="ffpyplayer", version="4.3.2", packages=find_packages())
STUBEOF
  python -m pip install "${STUB_DIR}"
  rm -rf "${STUB_DIR}"
fi

# OpenSesame from the local checkout; extensions/plugins from PyPI (--pre,
# same as linux-installer.sh).
python -m pip install "${OPENSESAME_SRC}"
python -m pip install opensesame-extension-updater opensesame-extension-osweb \
  opensesame-plugin-psychopy opensesame-plugin-media_player_mpy --pre

python -m pip install https://github.com/smathot/PyGaze/archive/refs/tags/release/0.8.8.tar.gz

# expyriment depends on pygame (unavailable for newest Pythons); install
# --no-deps and provide pygame-ce instead.
python -m pip install --no-deps \
  https://github.com/open-cogsci/opensesame-windows-build-scripts/raw/refs/heads/master/libs/expyriment-0.10.0+opensesame2-py3-none-any.whl
python -m pip install pygame-ce

python -m pip install "${WXPYTHON_URL}"
python -m pip install psychopy --ignore-requires-python
python -m pip install psychopy_visionscience psychopy_sounddevice

conda deactivate
