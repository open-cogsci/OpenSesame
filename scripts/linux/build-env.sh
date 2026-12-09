#!/usr/bin/env bash
# Build the Linux environment for OpenSesame (py313, x64).
#
# Usage:
#   ./build-env.sh
#
# Requires: uv on PATH (astral-sh/setup-uv in CI), the system libraries listed
# in the comments below (the CI workflow installs them), and ffmpeg libraries
# for ffpyplayer (libavcodec etc., also installed by CI).
# Produces a self-contained environment at ./env/opensesame-py313; pack.sh
# then creates the tarball.
#
# The pip steps mirror linux-installer.sh (the venv-based installer shipped
# at the repo root), except opensesame-core is installed from the local
# checkout (${OPENSESAME_SRC}) instead of PyPI. All packages — including
# psychopy and its dependencies — are pinned in environment-py313-linux-x64.txt.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"

PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
if [[ "${PYTHON_VERSION}" != "3.13" ]]; then
  echo "Error: only Python 3.13 has a lockfile (environment-py313-linux-x64.txt)" >&2
  exit 1
fi
ENV_NAME="opensesame-py313"
ENV_DIR="${SCRIPT_DIR}/env/${ENV_NAME}"
LOCK="${SCRIPT_DIR}/environment-py313-linux-x64.txt"

if [[ ! -f "${LOCK}" ]]; then
  echo "Error: no lockfile ${LOCK}" >&2
  echo "Generate it with: uv pip compile requirements.in -o $(basename "${LOCK}") \\" >&2
  echo "  --python-version ${PYTHON_VERSION} --python-platform x86_64-unknown-linux-gnu" >&2
  exit 1
fi

command -v uv >/dev/null 2>&1 || {
  echo "uv not found on PATH — install it: https://docs.astral.sh/uv/" >&2
  exit 1
}

# 1. Self-contained CPython: uv's python-build-standalone distribution is a
#    relocatable prefix (bin/, lib/), so copying it gives us a conda-env-
#    equivalent layout without conda.
uv python install "${PYTHON_VERSION}" --install-dir "${SCRIPT_DIR}/.python"
PYDIR="$(find "${SCRIPT_DIR}/.python" -maxdepth 1 -type d -name "cpython-${PYTHON_VERSION}.*" | head -1)"
if [[ -z "${PYDIR}" ]]; then
  echo "Error: could not locate installed CPython under ${SCRIPT_DIR}/.python" >&2
  exit 1
fi

rm -rf "${ENV_DIR}"
mkdir -p "${SCRIPT_DIR}/env"
mv "${PYDIR}" "${ENV_DIR}"

# Allow uv to install into this prefix (it ships an EXTERNALLY-MANAGED marker).
rm -f "${ENV_DIR}/lib/python${PYTHON_VERSION}/EXTERNALLY-MANAGED"

# 2. Locked environment, then OpenSesame itself from the local checkout.
#    All of opensesame-core's dependencies are pinned inside the lockfile, so
#    --no-deps keeps the env exactly as reviewed.
export PATH="${ENV_DIR}/bin:${PATH}"
export LDFLAGS="-L${ENV_DIR}/lib ${LDFLAGS:-}"
export CPPFLAGS="-I${ENV_DIR}/include/python${PYTHON_VERSION} ${CPPFLAGS:-}"
export LD_LIBRARY_PATH="${ENV_DIR}/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
uv pip install --python "${ENV_DIR}/bin/python${PYTHON_VERSION}" --system -r "${LOCK}"
uv pip install --python "${ENV_DIR}/bin/python${PYTHON_VERSION}" --system --no-deps "${OPENSESAME_SRC}"

echo "Environment built at ${ENV_DIR}"
