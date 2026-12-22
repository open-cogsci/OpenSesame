#!/usr/bin/env bash
# Regenerate all binary-build lockfiles. By default existing pins are kept;
# use UPGRADE=1 to re-resolve everything against current package indexes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXCLUDES="${ROOT}/excludes.txt"
COMMAND="scripts/compile-lockfiles.sh"

compile() {
  local platform_dir="$1"
  local python_version="$2"
  local python_platform="$3"
  local target="$4"
  local tag="py${python_version//./}"
  local output="${ROOT}/${platform_dir}/environment-${tag}-${target}.txt"

  local cmd=(
    uv pip compile "${ROOT}/${platform_dir}/requirements.in"
    --excludes "${EXCLUDES}"
    --python-version "${python_version}"
    --python-platform "${python_platform}"
    --no-emit-package opensesame-core
    --custom-compile-command "${COMMAND}"
    --output-file "${output}"
  )
  if [[ "${UPGRADE:-0}" == "1" ]]; then
    cmd+=(--upgrade)
  fi
  "${cmd[@]}"
}

for python_version in 3.10 3.14; do
  compile linux "${python_version}" x86_64-manylinux_2_34 linux-x64
  compile macos "${python_version}" x86_64-apple-darwin macos-x64
  compile macos "${python_version}" aarch64-apple-darwin macos-arm64
  compile windows "${python_version}" x86_64-pc-windows-msvc win64
done
