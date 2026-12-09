#!/usr/bin/env bash
# Build the environment (build-env.sh) and package OpenSesame as a .deb
# for Debian/Ubuntu amd64.
#
# Usage:
#   ./pack-deb.sh   # -> opensesame_<ver>_amd64.deb
#
# Produces the .deb in ./dist. Requires dpkg-deb (present on Debian/Ubuntu
# and on the ubuntu-24.04[-arm] CI runners).
#
# Layout: the relocatable env prefix goes to /opt/opensesame/env, the
# `opensesame` console script is symlinked into /usr/bin, and the desktop
# entry, icon and MIME type come from the repo's mime/ directory.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
PY_TAG="py${PYTHON_VERSION//./}"
ENV_DIR="${SCRIPT_DIR}/env/opensesame-${PY_TAG}"

# Reuse an existing env (e.g. right after pack.sh) instead of rebuilding.
[[ -d "${ENV_DIR}/bin" ]] || "${SCRIPT_DIR}/build-env.sh"

VERSION="$(python3 -c "import re;print(re.search(r'(?m)^version\s*=\s*\"([^\"]+)\"', open('${REPO_ROOT}/pyproject.toml').read()).group(1))")"
DEB_ARCH=amd64
OUT="${SCRIPT_DIR}/dist/opensesame_${VERSION}_${DEB_ARCH}.deb"
mkdir -p "${SCRIPT_DIR}/dist"

WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
ROOT="${WORK}/pkg"
mkdir -p "${ROOT}/DEBIAN" \
         "${ROOT}/opt/opensesame" \
         "${ROOT}/usr/bin" \
         "${ROOT}/usr/share/applications" \
         "${ROOT}/usr/share/icons/hicolor/scalable/apps" \
         "${ROOT}/usr/share/mime/packages"

# 1. Env payload. Console-script shebangs point at the build path; rewrite
#    them to the same relocatable trampoline pack.sh uses for the tarball.
cp -a "${ENV_DIR}" "${ROOT}/opt/opensesame/env"
TRAMPOLINE_FILE="$(mktemp)"
cat > "${TRAMPOLINE_FILE}" <<'TRAMPOLINE'
#!/bin/sh
'''exec' "$(dirname -- "$(realpath -- "$0")")"/'python' "$0" "$@"
' '''
TRAMPOLINE
fix_shebangs() {
  local f
  while IFS= read -r -d '' f; do
    if [[ "$(head -c 2 "${f}")" == "#!" ]] && head -1 "${f}" | grep -q "^#!.*${ENV_DIR}/bin/python"; then
      tail -n +2 "${f}" > "${f}.tmp"
      cat "${TRAMPOLINE_FILE}" "${f}.tmp" > "${f}"
      rm "${f}.tmp"
    fi
  done < <(find "$1" -type f \( -path '*/bin/*' -o -path '*/scripts/*' \) -print0)
}
fix_shebangs "${ROOT}/opt/opensesame/env/bin"
fix_shebangs "${ROOT}/opt/opensesame/env/lib/python${PYTHON_VERSION}/site-packages"
rm "${TRAMPOLINE_FILE}"

# 2. Launcher, desktop entry, icon, MIME type.
ln -s /opt/opensesame/env/bin/opensesame "${ROOT}/usr/bin/opensesame"
cp "${REPO_ROOT}/mime/opensesame.desktop" "${ROOT}/usr/share/applications/"
cp "${REPO_ROOT}/mime/opensesame.svg" \
   "${ROOT}/usr/share/icons/hicolor/scalable/apps/opensesame.svg"
cp "${REPO_ROOT}/mime/x-opensesame-experiment.xml" \
   "${ROOT}/usr/share/mime/packages/"

# 3. DEBIAN metadata. Depends tracks the Ubuntu 24.04 runtime libraries
#    (same set as the CI apt step, incl. ffmpeg 6.x sonames for ffpyplayer).
cat > "${ROOT}/DEBIAN/control" <<EOF
Package: opensesame
Version: ${VERSION}
Architecture: ${DEB_ARCH}
Maintainer: OpenSesame developers <https://github.com/open-cogsci/OpenSesame>
Section: science
Priority: optional
Depends: libgtk-3-0, libgl1, libegl1, libxkbcommon0, libdbus-1-3, libfontconfig1, libxcb-cursor0, libavcodec60, libavformat60, libavutil58, libswscale7, libasound2, libportaudio2, libusb-1.0-0, libx11-6, libxi6
Description: Graphical experiment builder for the social sciences
 OpenSesame is a tool for creating experiments in psychology, neuroscience,
 and linguistics without having to worry about the low-level details.
EOF

cat > "${ROOT}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
update-desktop-database /usr/share/applications 2>/dev/null || true
update-mime-database /usr/share/mime 2>/dev/null || true
gtk-update-icon-cache /usr/share/icons/hicolor 2>/dev/null || true
EOF
chmod 755 "${ROOT}/DEBIAN/postinst"

dpkg-deb --root-owner-group --build "${ROOT}" "${OUT}"
echo "Created ${OUT}"
