#!/usr/bin/env bash
# Regenerate all binary-build lockfiles. By default existing pins are kept;
# use UPGRADE=1 to re-resolve everything against current package indexes.
# Passing package==version arguments selectively re-resolves those packages.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXCLUDES="${ROOT}/excludes.txt"
# shellcheck disable=SC1091
source "${ROOT}/versions.env"
COMMAND="scripts/compile-lockfiles.sh"
UPGRADE_SPECS=("$@")

UV_BIN="${UV:-uv}"
command -v "${UV_BIN}" >/dev/null 2>&1 || {
  echo "uv not found on PATH — install uv ${UV_VERSION}: https://docs.astral.sh/uv/" >&2
  exit 1
}
ACTUAL_UV_VERSION="$("${UV_BIN}" --version | awk '{print $2}')"
if [[ "${ACTUAL_UV_VERSION}" != "${UV_VERSION}" ]]; then
  echo "Error: lockfiles must be compiled with uv ${UV_VERSION} (found ${ACTUAL_UV_VERSION})" >&2
  exit 1
fi

compile() {
  local platform_dir="$1"
  local python_version="$2"
  local python_platform="$3"
  local target="$4"
  local tag="py${python_version//./}"
  local output="${ROOT}/${platform_dir}/environment-${tag}-${target}.txt"
  local exact_python_version
  case "${python_version}" in
    3.10) exact_python_version="${PYTHON_310_VERSION}" ;;
    3.14) exact_python_version="${PYTHON_314_VERSION}" ;;
    *) echo "Error: unsupported Python series ${python_version}" >&2; exit 1 ;;
  esac

  local cmd=(
    "${UV_BIN}" pip compile "${ROOT}/${platform_dir}/requirements.in"
    --excludes "${EXCLUDES}"
    --python-version "${exact_python_version}"
    --python-platform "${python_platform}"
    --no-emit-package opensesame-core
    --custom-compile-command "${COMMAND}"
    --output-file "${output}"
  )
  if [[ "${UPGRADE:-0}" == "1" ]]; then
    cmd+=(--upgrade)
  fi
  if [[ "${#UPGRADE_SPECS[@]}" -gt 0 ]]; then
    local spec
    for spec in "${UPGRADE_SPECS[@]}"; do
      cmd+=(--upgrade-package "${spec}")
    done
  fi
  "${cmd[@]}"
}

compile_macos_build_tools() {
  local output="${ROOT}/macos/build-tools-requirements.lock.txt"
  local cmd=(
    "${UV_BIN}" pip compile "${ROOT}/macos/build-tools-requirements.txt"
    --python-version "${PYTHON_314_VERSION}"
    --custom-compile-command "${COMMAND}"
    --output-file "${output}"
  )
  if [[ "${UPGRADE:-0}" == "1" ]]; then
    cmd+=(--upgrade)
  fi
  if [[ "${#UPGRADE_SPECS[@]}" -gt 0 ]]; then
    local spec
    for spec in "${UPGRADE_SPECS[@]}"; do
      cmd+=(--upgrade-package "${spec}")
    done
  fi
  "${cmd[@]}"
}

for python_version in 3.10 3.14; do
  compile macos "${python_version}" x86_64-apple-darwin macos-x64
  compile macos "${python_version}" aarch64-apple-darwin macos-arm64
  compile windows "${python_version}" x86_64-pc-windows-msvc win64
done

compile_macos_build_tools
