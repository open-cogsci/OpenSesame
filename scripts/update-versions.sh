#!/usr/bin/env bash
# Selectively update exact build-system versions or locked Python dependencies.
#
# Usage:
#   scripts/update-versions.sh python=3.14.10 pyqt_code_editor=2.0.1
#   scripts/update-versions.sh uv=0.13.12 windows-runner=windows-2025
#
# Build-system keys:
#   python=X.Y.Z             update the exact Python for series X.Y
#   python3.10=X.Y.Z         update only the Python 3.10 build
#   python3.14=X.Y.Z         update only the Python 3.14 build
#   uv=X.Y.Z                 update the exact uv version
#   setup-uv=vX.Y.Z          update the pinned setup-uv action
#   windows-runner=LABEL     update the exact Windows runner label
#   macos-x64-runner=LABEL   update the exact macOS Intel runner label
#   macos-arm64-runner=LABEL update the exact macOS arm64 runner label
#
# Every other key is treated as a Python dependency. For example,
# pyqt_code_editor=2.0.1 selectively re-resolves that package to 2.0.1 in all
# applicable lockfiles while preserving other existing pins where possible.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSIONS_FILE="${ROOT}/versions.env"
WORKFLOW_FILE="${ROOT}/../.github/workflows/build.yaml"

usage() {
  sed -n '2,20p' "${BASH_SOURCE[0]}"
}

die() {
  echo "Error: $*" >&2
  exit 1
}

if [[ "$#" -eq 0 ]]; then
  usage
  exit 1
fi

PYTHON_BIN="$(command -v python3 || command -v python || true)"
[[ -n "${PYTHON_BIN}" ]] || die "python3 (or python) is required"

versions_updates=()
workflow_updates=()
dependency_specs=()
uv_update_value=""
setup_uv_sha=""
python_update=0

for arg in "$@"; do
  [[ "${arg}" == *=* ]] || die "expected key=value, got '${arg}'"
  key="${arg%%=*}"
  value="${arg#*=}"
  value="${value#=}"
  [[ -n "${key}" && -n "${value}" ]] || die "empty key or value in '${arg}'"
  key="$(printf '%s' "${key}" | tr '[:upper:]' '[:lower:]')"

  case "${key}" in
    python|python3.10|python3.14)
      [[ "${value}" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || \
        die "python version must be exact X.Y.Z, got '${value}'"
      if [[ "${key}" == "python" ]]; then
        series="$(printf '%s' "${value}" | cut -d. -f1,2)"
      else
        series="${key#python}"
      fi
      case "${series}" in
        3.10|3.14) ;;
        *) die "unsupported Python series '${series}' (currently 3.10 or 3.14)" ;;
      esac
      series_tag="${series//./}"
      python_update=1
      versions_updates+=("PYTHON_${series_tag}_VERSION=${value}")
      echo "Python ${series} -> ${value}"
      ;;
    uv)
      [[ "${value}" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || \
        die "uv version must be exact X.Y.Z, got '${value}'"
      uv_update_value="${value}"
      versions_updates+=("UV_VERSION=${value}")
      workflow_updates+=("uv=${value}")
      echo "uv -> ${value}"
      ;;
    setup-uv)
      [[ "${value}" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+$ ]] || \
        die "setup-uv version must be a release tag such as v10.4.2"
      [[ "${value}" == v* ]] || value="v${value}"
      setup_uv_sha="$(git ls-remote https://github.com/astral-sh/setup-uv.git "refs/tags/${value}" | awk 'NR == 1 {print $1}')"
      [[ "${setup_uv_sha}" =~ ^[0-9a-f]{40}$ ]] || \
        die "could not resolve setup-uv release tag ${value}"
      workflow_updates+=("setup-uv=${setup_uv_sha}|${value}")
      echo "setup-uv -> ${value} (${setup_uv_sha})"
      ;;
    windows-runner)
      [[ "${value}" =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid runner label '${value}'"
      workflow_updates+=("windows-runner=${value}")
      echo "Windows runner -> ${value}"
      ;;
    macos-x64-runner)
      [[ "${value}" =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid runner label '${value}'"
      workflow_updates+=("macos-x64-runner=${value}")
      echo "macOS x64 runner -> ${value}"
      ;;
    macos-arm64-runner)
      [[ "${value}" =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid runner label '${value}'"
      workflow_updates+=("macos-arm64-runner=${value}")
      echo "macOS arm64 runner -> ${value}"
      ;;
    *)
      dependency_name="$(printf '%s' "${key}" | tr '[:upper:]_' '[:lower:]-')"
      dependency_specs+=("${dependency_name}==${value}")
      echo "dependency ${dependency_name} -> ${value}"
      ;;
  esac
done

# setup-uv uses an embedded checksum table when require-checksums is enabled.
# Refuse to select a uv version that the pinned action cannot verify.
if [[ -n "${uv_update_value}" ]]; then
  "${PYTHON_BIN}" - "${WORKFLOW_FILE}" "${uv_update_value}" "${setup_uv_sha}" <<'PYCHECK'
import json
import re
import sys
import urllib.request
from pathlib import Path

workflow = Path(sys.argv[1]).read_text()
uv_version = sys.argv[2]
setup_uv_sha = sys.argv[3]
if not setup_uv_sha:
    match = re.search(r'astral-sh/setup-uv@([0-9a-f]{40})', workflow)
    if match is None:
        raise SystemExit('Error: could not identify the pinned setup-uv action')
    setup_uv_sha = match.group(1)
url = (f'https://raw.githubusercontent.com/astral-sh/setup-uv/{setup_uv_sha}'
       '/src/download/checksum/known-checksums.json')
try:
    with urllib.request.urlopen(url, timeout=15) as response:
        checksums = json.load(response)
except Exception as exc:
    raise SystemExit(f'Error: could not read setup-uv checksums from {url}: {exc}')
missing = [
    key for key in (
        f'x86_64-pc-windows-msvc-{uv_version}',
        f'x86_64-apple-darwin-{uv_version}',
        f'aarch64-apple-darwin-{uv_version}',
    )
    if key not in checksums
]
if missing:
    raise SystemExit(
        f'Error: setup-uv@{setup_uv_sha} has no checksums for uv {uv_version}. '
        'Update setup-uv first or in the same invocation with setup-uv=vX.Y.Z.'
    )
PYCHECK
fi

if [[ "${#versions_updates[@]}" -gt 0 ]]; then
  "${PYTHON_BIN}" - "${VERSIONS_FILE}" "${versions_updates[@]}" <<'PYUPDATE'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
for update in sys.argv[2:]:
    key, value = update.split('=', 1)
    pattern = rf'(?m)^{re.escape(key)}=.*$'
    replacement = f'{key}={value}'
    text, count = re.subn(pattern, replacement, text, count=1)
    if count != 1:
        raise SystemExit(f'Error: {key} not found in {path}')
path.write_text(text)
PYUPDATE
fi

if [[ "${#workflow_updates[@]}" -gt 0 ]]; then
  "${PYTHON_BIN}" - "${WORKFLOW_FILE}" "${workflow_updates[@]}" <<'PYUPDATE'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()

def replace_once(pattern, replacement, label):
    global text
    text, count = re.subn(pattern, replacement, text, count=1)
    if count != 1:
        raise SystemExit(f'Error: could not update {label} in {path}')

def replace_twice(pattern, replacement, label):
    global text
    text, count = re.subn(pattern, replacement, text)
    if count != 2:
        raise SystemExit(f'Error: expected two {label} entries in {path}, found {count}')

for update in sys.argv[2:]:
    key, value = update.split('=', 1)
    if key == 'uv':
        replace_once(r'(?m)^(\s*UV_VERSION:\s*")[^"]+(")',
                     rf'\g<1>{value}\g<2>', 'uv version')
    elif key == 'windows-runner':
        replace_once(r'(?m)^(\s*runs-on:\s*)windows-[^\s]+',
                     rf'\g<1>{value}', 'Windows runner')
    elif key == 'macos-x64-runner':
        replace_twice(r'(?m)^(\s*runner:\s*)[^\n]+(\n\s*arch:\s*x64)',
                      rf'\g<1>{value}\g<2>', 'macOS x64 runner')
    elif key == 'macos-arm64-runner':
        replace_twice(r'(?m)^(\s*runner:\s*)[^\n]+(\n\s*arch:\s*arm64)',
                      rf'\g<1>{value}\g<2>', 'macOS arm64 runner')
    elif key == 'setup-uv':
        sha, tag = value.split('|', 1)
        pattern = r'(?m)^(\s*uses:\s*astral-sh/setup-uv@)[0-9a-f]{40}\s*#\s*v[^\s]+'
        replacement = rf'\g<1>{sha} # {tag}'
        text, count = re.subn(pattern, replacement, text)
        if count != 2:
            raise SystemExit(
                f'Error: expected two setup-uv entries in {path}, found {count}')
    else:
        raise SystemExit(f'Error: unsupported workflow key {key}')
path.write_text(text)
PYUPDATE
fi

if [[ "${#dependency_specs[@]}" -gt 0 || "${python_update}" == "1" ]]; then
  if [[ "${#dependency_specs[@]}" -gt 0 ]]; then
    echo "Selectively re-resolving: ${dependency_specs[*]}"
  else
    echo "Re-resolving lockfiles for the updated Python version"
  fi
  if [[ "${#dependency_specs[@]}" -gt 0 ]]; then
    "${ROOT}/compile-lockfiles.sh" "${dependency_specs[@]}"
  else
    "${ROOT}/compile-lockfiles.sh"
  fi
fi

echo "Version update complete. Review the resulting diff before committing."
