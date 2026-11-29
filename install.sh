#!/usr/bin/env bash
# =====================================================================
#  MwezeMC3D installer for Ubuntu (22.04, 24.04 and newer)
#
#      ./install.sh            install everything (asks for your password once)
#      ./install.sh --no-apt   skip the system packages (already installed)
#
#  Everything goes into your home folder:
#      ~/.local/share/mwezemc3d     private Python environment
#      ~/.local/bin/mwezemc3d       the command
#      application menu             "MwezeMC3D" launcher
# =====================================================================
set -euo pipefail

PREFIX="${MWEZEMC3D_HOME:-$HOME/.local/share/mwezemc3d}"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKIP_APT=0

for arg in "$@"; do
    case "$arg" in
        --no-apt) SKIP_APT=1 ;;
        -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
        *) echo "Unknown option: $arg (try --help)"; exit 1 ;;
    esac
done

blue()  { printf '\033[1;36m%s\033[0m\n' "$*"; }
green() { printf '\033[1;32m%s\033[0m\n' "$*"; }
step()  { printf '\n\033[1;36m[%s]\033[0m \033[1m%s\033[0m\n' "$1" "$2"; }
fail()  { printf '\n\033[1;31mError:\033[0m %s\n' "$*"; exit 1; }

blue "   __  __                        __  __  ____ _____ ____  "
blue "  |  \/  |_      _____ _______  |  \/  |/ ___|___ /|  _ \ "
blue "  | |\/| \ \ /\ / / _ \_  / _ \ | |\/| | |     |_ \| | | |"
blue "  | |  | |\ V  V /  __// /  __/ | |  | | |___ ___) | |_| |"
blue "  |_|  |_| \_/\_/ \___/___\___| |_|  |_|\____|____/|____/ "
echo "        Mweze Monte Carlo 3D  -  installer"

# ---------------------------------------------------------------- 1
step "1/4" "System libraries (OpenGL, Qt/X11) and Python"
if [ "$SKIP_APT" -eq 0 ]; then
    if command -v apt-get >/dev/null 2>&1; then
        SUDO=""
        if [ "$(id -u)" -ne 0 ]; then SUDO="sudo"; fi
        $SUDO apt-get update
        $SUDO apt-get install -y \
            python3 python3-venv python3-pip \
            libgl1 libegl1 libglu1-mesa libxrender1 libxi6 libxkbcommon-x11-0 \
            libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 \
            libxcb-randr0 libxcb-render-util0 libxcb-image0 libxcb-xkb1 \
            libdbus-1-3 libfontconfig1 fonts-dejavu-core
    else
        echo "apt-get not found: install python3-venv and the OpenGL/X11 libraries yourself, then run ./install.sh --no-apt"
    fi
else
    echo "skipped (--no-apt)"
fi

PY="$(command -v python3 || true)"
[ -n "$PY" ] || fail "python3 is not installed"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
    || fail "Python 3.9 or newer is needed (found $("$PY" --version 2>&1)). Ubuntu 22.04 or newer is recommended."

# ---------------------------------------------------------------- 2
step "2/4" "Private Python environment in $PREFIX"
"$PY" -m venv "$PREFIX/venv" || fail "could not create the environment (is python3-venv installed?)"
"$PREFIX/venv/bin/python" -m pip install --upgrade --quiet pip wheel

# ---------------------------------------------------------------- 3
step "3/4" "MwezeMC3D and its packages (VTK, PyVista, Qt) - a few minutes the first time"
"$PREFIX/venv/bin/python" -m pip install --upgrade "$SRC"

# ---------------------------------------------------------------- 4
step "4/4" "Command and application-menu shortcut"
mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"
ln -sf "$PREFIX/venv/bin/mwezemc3d" "$BIN_DIR/mwezemc3d"
cp "$SRC/mwezemc3d/resources/mwezemc3d.svg" "$ICON_DIR/mwezemc3d.svg"
cat > "$APPS_DIR/mwezemc3d.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=MwezeMC3D
GenericName=Monte Carlo 3D model viewer
Comment=Visualise MCNP and OpenMC geometries in 3D
Exec=$PREFIX/venv/bin/mwezemc3d gui %f
Icon=mwezemc3d
Terminal=false
Categories=Science;Physics;Education;Graphics;
Keywords=MCNP;OpenMC;Monte Carlo;nuclear;neutronics;geometry;3D;
StartupWMClass=mwezemc3d
DESKTOP
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true

# make sure ~/.local/bin is on the PATH
NEED_NEW_SHELL=0
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        if ! grep -qs 'HOME/.local/bin' "$HOME/.bashrc"; then
            printf '\n# added by the MwezeMC3D installer\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.bashrc"
        fi
        NEED_NEW_SHELL=1 ;;
esac

# quick self-test (no window needed)
"$PREFIX/venv/bin/mwezemc3d" info "$SRC/mwezemc3d/examples/mcnp/pwr_assembly.i" >/dev/null \
    || fail "the self-test failed; please report the message above"

echo
green "MwezeMC3D is installed."
echo
echo "  Start it from the application menu (search \"MwezeMC3D\"), or type:"
echo
echo "      mwezemc3d                      # open the viewer"
echo "      mwezemc3d my_model.i           # open an MCNP input directly"
echo "      mwezemc3d --help               # command-line tools"
if [ "$NEED_NEW_SHELL" -eq 1 ]; then
    echo
    echo "  (open a new terminal first, so that the 'mwezemc3d' command is found)"
fi
echo
