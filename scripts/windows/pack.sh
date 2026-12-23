#!/usr/bin/env bash
# Build the Windows environment and package the Windows artifacts:
#   opensesame_<version>-py<tag>-win64-1.exe  (NSIS installer)
#   opensesame_<version>-py<tag>-win64-1.zip  (portable env folder)
#
# Usage (Git Bash):
#   ./pack.sh            # both artifacts, Python 3.14 by default
#   ./pack.sh --zip      # portable zip only
#   ./pack.sh --exe      # NSIS installer only
#   PYTHON_VERSION=3.10 ./pack.sh
#
# Requires the exact uv version from scripts/versions.env, makensis (NSIS 3),
# and 7-Zip. Override tool paths with MAKENSIS
# and SEVENZIP.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
export PYTHON_VERSION="${PYTHON_VERSION:-3.14}"

"${SCRIPT_DIR}/build-env.sh"

PY_TAG="py${PYTHON_VERSION//./}"
ENV_NAME="opensesame-${PY_TAG}"
ENV_DIR="${SCRIPT_DIR}/env/${ENV_NAME}"
DIST_DIR="${SCRIPT_DIR}/dist"
mkdir -p "${DIST_DIR}"

VERSION="$(grep -m1 '^version' "${REPO_ROOT}/pyproject.toml" | cut -d'"' -f2)"
ARTIFACT_VERSION="${VERSION}-${PY_TAG}-win64-1"
ARTIFACT="opensesame_${ARTIFACT_VERSION}"

DO_ZIP=1
DO_EXE=1
for arg in "$@"; do
  case "${arg}" in
    --zip) DO_EXE=0 ;;
    --exe) DO_ZIP=0 ;;
  esac
done

find_makensis() {
  if [[ -n "${MAKENSIS:-}" ]]; then echo "${MAKENSIS}"; return; fi
  for candidate in \
    "/c/Program Files (x86)/NSIS/makensis.exe" \
    "/c/Program Files/NSIS/makensis.exe"; do
    [[ -f "${candidate}" ]] && { echo "${candidate}"; return; }
  done
  command -v makensis || true
}

if [[ "${DO_EXE}" == "1" ]]; then
  MAKENSIS_BIN="$(find_makensis)"
  [[ -n "${MAKENSIS_BIN}" ]] || { echo "makensis not found (install NSIS or set MAKENSIS)" >&2; exit 1; }

  # Render the NSI script: {version} and {env_folder} placeholders.
  ENV_FOLDER_NSI="$(cygpath -m "${ENV_DIR}")"
  sed -e "s/{version}/${ARTIFACT_VERSION}/g" \
      -e "s|{env_folder}|${ENV_FOLDER_NSI}|g" \
      "${SCRIPT_DIR}/nsi/py3.nsi.tmpl" > "${SCRIPT_DIR}/build.nsi"

  (cd "${SCRIPT_DIR}" && MSYS2_ARG_CONV_EXCL='*' "${MAKENSIS_BIN}" /V4 /P3 build.nsi)
  mv "${SCRIPT_DIR}/opensesame_${ARTIFACT_VERSION}.exe" "${DIST_DIR}/"
fi

if [[ "${DO_ZIP}" == "1" ]]; then
  SEVENZIP_BIN="${SEVENZIP:-/c/Program Files/7-Zip/7z.exe}"
  [[ -f "${SEVENZIP_BIN}" ]] || SEVENZIP_BIN="$(command -v 7z || command -v 7za || true)"
  [[ -n "${SEVENZIP_BIN}" ]] || { echo "7-Zip not found (install it or set SEVENZIP)" >&2; exit 1; }

  # Rename the env folder to the artifact version before archiving, matching
  # the upstream zip layout.
  mv "${ENV_DIR}" "${SCRIPT_DIR}/env/${ARTIFACT}"
  (cd "${SCRIPT_DIR}/env" && "${SEVENZIP_BIN}" a -y "../dist/${ARTIFACT}.zip" "${ARTIFACT}")
fi

echo "Created ${ARTIFACT}.exe / ${ARTIFACT}.zip in ${DIST_DIR}"
