#!/usr/bin/env bash
# Build the environment (build-env.sh) and pack it into a distributable
# tarball.
#
# Usage:
#   ./pack.sh
#
# Produces opensesame_<version>-py313-linux-x64-1.tar.gz in ./dist.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
PY_TAG="py${PYTHON_VERSION//./}"
export PYTHON_VERSION
ENV_DIR="${SCRIPT_DIR}/env/opensesame-${PY_TAG}"

"${SCRIPT_DIR}/build-env.sh"

VERSION="$(python3 -c "import re;print(re.search(r'(?m)^version\s*=\s*\"([^\"]+)\"', open('${REPO_ROOT}/pyproject.toml').read()).group(1))")"
DIST_DIR="${SCRIPT_DIR}/dist"
mkdir -p "${DIST_DIR}"
OUT="${DIST_DIR}/opensesame_${VERSION}-${PY_TAG}-linux-x64-1.tar.gz"

# Console scripts get an absolute shebang pointing at the build machine's env
# path. Rewrite them to the same relocatable /bin/sh trampoline that
# `uv venv --relocatable` emits, so the tarball works unpacked anywhere.
TRAMPOLINE_FILE="$(mktemp)"
cat > "${TRAMPOLINE_FILE}" <<'TRAMPOLINE'
#!/bin/sh
'''exec' "$(dirname -- "$(realpath -- "$0")")"/'python' "$0" "$@"
' '''
TRAMPOLINE

fix_shebangs() {
  local f
  while IFS= read -r -d '' f; do
    if head -c 512 "${f}" | grep -q "^#!.*${ENV_DIR}/bin/python"; then
      tail -n +2 "${f}" > "${f}.tmp"
      cat "${TRAMPOLINE_FILE}" "${f}.tmp" > "${f}"
      rm "${f}.tmp"
    fi
  done < <(find "$1" -type f \( -path '*/bin/*' -o -path '*/scripts/*' \) -print0)
}

fix_shebangs "${ENV_DIR}/bin"
# Some packages install helper scripts under site-packages (e.g. */bin/*).
fix_shebangs "${ENV_DIR}/lib/python${PYTHON_VERSION}/site-packages"

rm "${TRAMPOLINE_FILE}"
tar -czf "${OUT}" -C "${SCRIPT_DIR}/env" "opensesame-${PY_TAG}"

echo "Created ${OUT}"
echo "Users unpack it anywhere and run: tar xzf <file> && <dir>/bin/opensesame"
