#!/usr/bin/env bash
# Build the Windows conda environment for OpenSesame (py313, win64).
#
# Usage (Git Bash on windows-latest, or any Windows machine with Git Bash):
#   ./build-env.sh
#
# Requires: conda on PATH (conda-incubator/setup-miniconda in CI).
# Produces conda env at ./conda/opensesame-py313; pack.sh creates the
# .exe installer and .zip archive.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"

# setup-miniconda only puts conda on PATH for cmd/PowerShell; in Git Bash we
# have to source conda.sh ourselves.
if ! command -v conda >/dev/null 2>&1; then
  for base in "${CONDA:-}" "${CONDA_HOME:-}" \
    "$HOME/miniconda" "$HOME/miniconda3" "/c/Miniconda" \
    "/c/ProgramData/miniconda3" "/c/ProgramData/miniconda"; do
    [[ -z "${base}" ]] && continue
    conda_sh="$(cygpath -u "${base}" 2>/dev/null || echo "${base}")/etc/profile.d/conda.sh"
    if [[ -f "${conda_sh}" ]]; then
      # shellcheck disable=SC1090
      source "${conda_sh}"
      break
    fi
  done
fi
command -v conda >/dev/null 2>&1 || {
  echo "conda not found on PATH and no conda.sh located" >&2
  exit 1
}

PYTHON_VERSION="3.13"
PY_TAG="py313"
ENV_NAME="opensesame-${PY_TAG}"
ENV_DIR="${SCRIPT_DIR}/conda/${ENV_NAME}"
ENV_DIR_WIN="$(cygpath -m "${ENV_DIR}")"

# OpenSesame is installed from the local checkout, not PyPI.
OPENSESAME_SRC_WIN="$(cygpath -m "${OPENSESAME_SRC}")"

conda env remove -p "${ENV_DIR_WIN}" -y || true
conda create -p "${ENV_DIR_WIN}" "python=${PYTHON_VERSION}" -y

PIP=("${ENV_DIR}/python.exe" -m pip)

"${PIP[@]}" install -r "${SCRIPT_DIR}/pip_reqs/py313.txt"
"${PIP[@]}" install "${OPENSESAME_SRC_WIN}"
"${PIP[@]}" install --ignore-requires-python --no-deps psychopy
"${PIP[@]}" install psychopy_sounddevice psychopy_visionscience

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
