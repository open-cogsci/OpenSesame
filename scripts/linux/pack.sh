#!/usr/bin/env bash
# Pack the opensesame-py313 conda environment into a distributable tarball.
#
# Usage:
#   ./pack.sh
#
# Requires: conda-pack (conda install -n base -c conda-forge conda-pack)
# and the env built by build-env.sh.
# Produces opensesame_<version>-py313-linux-x64-1.tar.gz in this directory.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONDA_HOME="${CONDA_HOME:-${HOME}/miniconda3}"
PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
ENV_NAME="opensesame-py${PYTHON_VERSION//./}"
PY_TAG="py${PYTHON_VERSION//./}"
ARCH="${ARCH:-x64}"

VERSION="$(python3 -c "import re;print(re.search(r'(?m)^version\s*=\s*\"([^\"]+)\"', open('${REPO_ROOT}/pyproject.toml').read()).group(1))")"
OUT="${SCRIPT_DIR}/opensesame_${VERSION}-${PY_TAG}-linux-${ARCH}-1.tar.gz"

if [[ -f "${CONDA_HOME}/etc/profile.d/conda.sh" ]]; then
  # shellcheck disable=SC1091
  source "${CONDA_HOME}/etc/profile.d/conda.sh"
fi

# conda-pack is installed into the base env; call it by absolute path since
# base is not activated in this shell.
CONDA_PACK="${CONDA_PACK:-$(conda info --base 2>/dev/null)/bin/conda-pack}"
if [[ ! -x "${CONDA_PACK}" ]]; then
  echo "conda-pack not found — run: conda install -n base -c conda-forge conda-pack" >&2
  exit 1
fi

"${CONDA_PACK}" -n "${ENV_NAME}" -o "${OUT}" --ignore-editable-packages

echo "Created ${OUT}"
echo "Users unpack it anywhere and run: tar xzf <file> && <dir>/bin/opensesame"
