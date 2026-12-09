#!/usr/bin/env bash
set -euo pipefail

# Usage:
#   ./build-env.sh 3.13
#   ./build-env.sh py313
#   ./build-env.sh 313
#
# Derives:
#   - Python version (e.g., 3.13)
#   - Tag digits (e.g., 313)
#   - Env name: opensesame-py{digits} (e.g., opensesame-py313)
#
# Requires: uv (https://docs.astral.sh/uv/). No conda.
# Produces a self-contained environment at ./env/opensesame-py{digits}:
# a uv-managed CPython (python-build-standalone) plus the fully pinned
# packages from environment-py{digits}-macos-${ARCH}.txt.

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <python-version-or-tag>"
  echo "Examples: $0 3.13 | $0 py313 | $0 313"
  exit 1
fi

ARG="$1"
digits=""
version=""

if [[ "$ARG" =~ ^[Pp][Yy]([0-9]{2,3})$ ]]; then
  # py313 or py310
  digits="${BASH_REMATCH[1]}"
  major="${digits:0:1}"
  minor="${digits:1}"
  version="${major}.${minor}"
elif [[ "$ARG" =~ ^([0-9]+)\.([0-9]+)$ ]]; then
  # 3.13 or 3.10
  major="${BASH_REMATCH[1]}"
  minor="${BASH_REMATCH[2]}"
  version="${major}.${minor}"
  digits="${major}${minor}"
elif [[ "$ARG" =~ ^([0-9]{2,3})$ ]]; then
  # 313 or 310
  digits="${BASH_REMATCH[1]}"
  major="${digits:0:1}"
  minor="${digits:1}"
  version="${major}.${minor}"
else
  echo "Error: argument must look like 3.13, py313, or 313" >&2
  exit 1
fi

ENV_NAME="opensesame-py${digits}"
ARCH="${ARCH:-x64}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

LOCK="${SCRIPT_DIR}/environment-py${digits}-macos-${ARCH}.txt"
ENV_DIR="${SCRIPT_DIR}/env/${ENV_NAME}"
PYTHON_BIN="python${version}"

if [[ ! -f "${LOCK}" ]]; then
  echo "Error: no lockfile ${LOCK}" >&2
  echo "Generate it with: uv pip compile requirements.in -o $(basename "${LOCK}") \\" >&2
  echo "  --python-version ${version} --python-platform $( [[ "${ARCH}" == "arm64" ]] && echo aarch64 || echo x86_64 )-apple-darwin" >&2
  exit 1
fi

command -v uv >/dev/null 2>&1 || {
  echo "uv not found on PATH — install it: https://docs.astral.sh/uv/" >&2
  exit 1
}

# OpenSesame source checkout to install; defaults to this repository's root.
export OPENSESAME_SRC="${OPENSESAME_SRC:-${REPO_ROOT}}"

# 1. Self-contained CPython: uv's python-build-standalone distribution is a
#    relocatable prefix (bin/, lib/, include/), so copying it gives us a
#    conda-env-equivalent layout without conda.
uv python install "${version}" --install-dir "${SCRIPT_DIR}/.python"
PYDIR="$(find "${SCRIPT_DIR}/.python" -maxdepth 1 -type d -name "cpython-${version}.*" | head -1)"
if [[ -z "${PYDIR}" ]]; then
  echo "Error: could not locate installed CPython under ${SCRIPT_DIR}/.python" >&2
  exit 1
fi

rm -rf "${ENV_DIR}"
mkdir -p "${SCRIPT_DIR}/env"
mv "${PYDIR}" "${ENV_DIR}"

# Allow uv to install into this prefix (it ships an EXTERNALLY-MANAGED marker).
rm -f "${ENV_DIR}/lib/python${version}/EXTERNALLY-MANAGED"

# 2. Locked environment, then OpenSesame itself from the local checkout.
#    All of opensesame-core's dependencies are pinned inside the lockfile, so
#    --no-deps keeps the env exactly as reviewed.
uv pip install --python "${ENV_DIR}/bin/${PYTHON_BIN}" --system -r "${LOCK}"
uv pip install --python "${ENV_DIR}/bin/${PYTHON_BIN}" --system --no-deps "${OPENSESAME_SRC}"

echo "Environment built at ${ENV_DIR}"
