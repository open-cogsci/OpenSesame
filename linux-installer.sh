#!/usr/bin/env bash
#
# linux-installer.sh
# ------------------
# Installs OpenSesame and Sigmund Analyst in a virtual environment and registers
# desktop entries.
#
# Usage:
#   ./linux-installer.sh --install    # Install or upgrade
#   ./linux-installer.sh --uninstall  # Remove the installation

set -euo pipefail

APP_NAME_OPENSESAME="opensesame-5-0"
APP_NAME_SIGMUND_ANALYST="sigmund-analyst"
VENV_DIR="$HOME/.local/venvs/$APP_NAME_OPENSESAME"
BIN_DIR="$HOME/.local/bin"
WRAPPER_OPENSESAME="$BIN_DIR/$APP_NAME_OPENSESAME-launch"
WRAPPER_SIGMUND_ANALYST="$BIN_DIR/$APP_NAME_SIGMUND_ANALYST-launch"
APPLICATIONS_DIR="$HOME/.local/share/applications"
DESKTOP_FILE_OPENSESAME="$APPLICATIONS_DIR/$APP_NAME_OPENSESAME.desktop"
DESKTOP_FILE_SIGMUND_ANALYST="$APPLICATIONS_DIR/$APP_NAME_SIGMUND_ANALYST.desktop"
ICON_DIR="$HOME/.local/share/icons"
ICON_OPENSESAME_PATH="$ICON_DIR/$APP_NAME_OPENSESAME.svg"
ICON_SIGMUND_ANALYST_PATH="$ICON_DIR/$APP_NAME_SIGMUND_ANALYST.png"
ICON_OPENSESAME_URL="https://github.com/open-cogsci/OpenSesame/raw/refs/heads/osgood/mime/opensesame.svg"
ICON_SIGMUND_ANALYST_URL="https://raw.githubusercontent.com/open-cogsci/opensesame-extension-sigmund/refs/heads/master/opensesame_extensions/sigmund/sigmund/sigmund.png"
MIME_DIR="$HOME/.local/share/mime"
MIME_FILE="$MIME_DIR/packages/opensesame.xml"
PYTHON_VERSION="3.14"

# TODO: Once OpenSesame 5.0 is on PyPI, replace this assignment with
# OPENSESAME_PACKAGE="opensesame-core"
OPENSESAME_PACKAGE="https://github.com/open-cogsci/OpenSesame/archive/osgood.zip"

refresh_desktop_databases() {
    if [[ -d "$MIME_DIR" ]] && command -v update-mime-database >/dev/null 2>&1; then
        update-mime-database "$MIME_DIR" 2>/dev/null || true
    fi
    if [[ -d "$APPLICATIONS_DIR" ]] && command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$APPLICATIONS_DIR" 2>/dev/null || true
    fi
}

create_wrapper() {
    local wrapper="$1"
    local executable="$2"

    cat > "$wrapper" << EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/$executable" "\$@"
EOF
    chmod +x "$wrapper"
}

install() {
    echo "🚀 Installing OpenSesame 5.0 and Sigmund Analyst ..."

    if ! command -v uv >/dev/null 2>&1; then
        echo "❌ Error: uv is required but was not found." >&2
        echo "   Install uv and re-run this script." >&2
        exit 1
    fi

    echo "▶ Creating a Python $PYTHON_VERSION environment in $VENV_DIR ..."
    mkdir -p "$(dirname -- "$VENV_DIR")"
    uv venv --no-project --python "$PYTHON_VERSION" --clear "$VENV_DIR"

    echo "▶ Installing packages ..."
    # We exclude a number of dependencies that aren't available for Python
    # 3.14 and aren't necessary. pygame-ce is a drop-in replacement for
    # pygame.
    uv pip install --python "$VENV_DIR/bin/python" \
        --excludes <(printf '%s\n' pygame ffpyplayer) \
        "$OPENSESAME_PACKAGE" \
        opensesame-extension-sigmund \
        opensesame-extension-updater \
        opensesame-extension-osweb \
        opensesame-plugin-psychopy \
        opensesame-plugin-media_player_mpy \
        opensesame-plugin-psychopy \
        opensesame-plugin-titta-eyetracking \
        opensesame-plugin-eyelink \
        opensesame-plugin-audio-direct \
        opensesame-plugin-parallel-port-trigger \
        pygame-ce \
        expyriment \
        psychopy \
        psychopy-visionscience \
        psychopy-sounddevice

    echo "▶ Downloading icons ..."
    mkdir -p "$ICON_DIR"
    curl --fail --location --silent --show-error \
        --output "$ICON_OPENSESAME_PATH" "$ICON_OPENSESAME_URL"
    curl --fail --location --silent --show-error \
        --output "$ICON_SIGMUND_ANALYST_PATH" "$ICON_SIGMUND_ANALYST_URL"

    echo "▶ Creating launchers ..."
    mkdir -p "$BIN_DIR" "$APPLICATIONS_DIR"
    create_wrapper "$WRAPPER_OPENSESAME" opensesame
    create_wrapper "$WRAPPER_SIGMUND_ANALYST" sigmund-analyst

    cat > "$DESKTOP_FILE_OPENSESAME" << EOF
[Desktop Entry]
Type=Application
Name=OpenSesame 5.0
Comment=OpenSesame experiment builder
Exec="$WRAPPER_OPENSESAME" %F
Icon=$ICON_OPENSESAME_PATH
Terminal=false
Categories=Development;IDE;
StartupNotify=true
MimeType=application/x-opensesame-experiment;
EOF

    cat > "$DESKTOP_FILE_SIGMUND_ANALYST" << EOF
[Desktop Entry]
Type=Application
Name=Sigmund Analyst
Comment=AI-enhanced code editor for data analysis
Exec="$WRAPPER_SIGMUND_ANALYST"
Icon=$ICON_SIGMUND_ANALYST_PATH
Terminal=false
Categories=Development;IDE;
StartupNotify=true
EOF

    echo "▶ Registering the .osexp MIME type ..."
    mkdir -p "$(dirname -- "$MIME_FILE")"
    cat > "$MIME_FILE" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-opensesame-experiment">
    <comment>OpenSesame Experiment</comment>
    <glob pattern="*.osexp"/>
    <icon name="$ICON_OPENSESAME_PATH"/>
  </mime-type>
</mime-info>
EOF
    refresh_desktop_databases

    echo
    echo "✅ Installation complete!"
    echo "   OpenSesame 5.0:  $WRAPPER_OPENSESAME"
    echo "   Sigmund Analyst: $WRAPPER_SIGMUND_ANALYST"
    echo "   Both applications are also available in your application menu."
}

uninstall() {
    echo "🗑️  Removing OpenSesame 5.0 and Sigmund Analyst ..."
    rm -rf -- "$VENV_DIR"
    rm -f -- \
        "$WRAPPER_OPENSESAME" \
        "$WRAPPER_SIGMUND_ANALYST" \
        "$DESKTOP_FILE_OPENSESAME" \
        "$DESKTOP_FILE_SIGMUND_ANALYST" \
        "$ICON_OPENSESAME_PATH" \
        "$ICON_SIGMUND_ANALYST_PATH" \
        "$MIME_FILE"
    refresh_desktop_databases
    echo "✅ Uninstallation complete!"
}

show_usage() {
    cat << EOF
Usage: $0 OPTION

Options:
  --install     Install or upgrade OpenSesame and Sigmund Analyst
  --uninstall   Remove OpenSesame and Sigmund Analyst
  -h, --help    Show this help message
EOF
}

if [[ $# -ne 1 ]]; then
    show_usage >&2
    exit 1
fi

case "$1" in
    --install)
        install
        ;;
    --uninstall)
        uninstall
        ;;
    -h|--help)
        show_usage
        ;;
    *)
        echo "❌ Error: Unknown option: $1" >&2
        show_usage >&2
        exit 1
        ;;
esac
