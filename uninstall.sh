#!/usr/bin/env bash
# Remove MwezeMC3D (your models and settings are not touched).
set -eu
PREFIX="${MWEZEMC3D_HOME:-$HOME/.local/share/mwezemc3d}"
if [ -x "$PREFIX/venv/bin/mwezemc3d" ]; then
    "$PREFIX/venv/bin/mwezemc3d" desktop --remove || true
fi
rm -rf "$PREFIX"
rm -f "$HOME/.local/bin/mwezemc3d" \
      "$HOME/.local/share/applications/mwezemc3d.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/mwezemc3d.svg" \
      "$HOME"/.local/share/icons/hicolor/*/apps/mwezemc3d.png
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
echo "MwezeMC3D has been removed."
