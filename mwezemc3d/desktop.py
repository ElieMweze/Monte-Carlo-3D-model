"""Add MwezeMC3D to the Ubuntu application menu (and optionally the desktop).

    mwezemc3d desktop                      menu entry + icons
    mwezemc3d desktop --shortcut           ... and an icon on the Desktop
    mwezemc3d desktop --remove             remove them again

Follows the freedesktop.org standards used by GNOME (Ubuntu), KDE, Xfce, ...:
the launcher goes to ~/.local/share/applications and the icon to the hicolor
theme in ~/.local/share/icons. Nothing outside your home folder is touched.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import APP_NAME

APP_ID = "mwezemc3d"
PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def _data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _desktop_dir() -> Path:
    try:
        out = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.home() / "Desktop"


def svg_source() -> Path:
    return Path(__file__).resolve().parent / "resources" / "mwezemc3d.svg"


def launcher_command() -> str:
    """Absolute command that starts the GUI from this installation."""
    script = Path(sys.executable).parent / APP_ID
    if script.exists():
        return f'"{script}" gui %f'
    return f'"{sys.executable}" -m mwezemc3d gui %f'


def desktop_entry() -> str:
    return f"""[Desktop Entry]
Type=Application
Version=1.0
Name={APP_NAME}
GenericName=Monte Carlo 3D model viewer
Comment=Visualise MCNP and OpenMC geometries in 3D
Exec={launcher_command()}
Icon={APP_ID}
Terminal=false
Categories=Science;Physics;
Keywords=MCNP;OpenMC;Monte Carlo;nuclear;neutronics;reactor;geometry;3D;
StartupWMClass={APP_ID}
StartupNotify=true
"""


def _render_pngs(icon_root: Path) -> list[Path]:
    """Raster icons at the usual sizes (rendered from the SVG with Qt, no window needed)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841 - needed by QPainter
    from .gui.icons import logo_pixmap

    written = []
    for size in PNG_SIZES:
        d = icon_root / f"{size}x{size}" / "apps"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{APP_ID}.png"
        if logo_pixmap(size).save(str(path), "PNG"):
            written.append(path)
    return written


def _refresh_caches(apps: Path, icons: Path) -> None:
    for cmd in (
        ["update-desktop-database", str(apps)],
        ["gtk-update-icon-cache", "-f", "-t", str(icons)],
        ["xdg-desktop-menu", "forceupdate"],
    ):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, capture_output=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                pass


def install(shortcut: bool = False, quiet: bool = False) -> list[Path]:
    data = _data_home()
    apps = data / "applications"
    icons = data / "icons" / "hicolor"
    apps.mkdir(parents=True, exist_ok=True)
    svg_dir = icons / "scalable" / "apps"
    svg_dir.mkdir(parents=True, exist_ok=True)

    written = []
    shutil.copyfile(svg_source(), svg_dir / f"{APP_ID}.svg")
    written.append(svg_dir / f"{APP_ID}.svg")
    try:
        written += _render_pngs(icons)
    except Exception as exc:  # the SVG alone is enough for GNOME/KDE
        if not quiet:
            print(f"note: PNG icons skipped ({exc}); the SVG icon is installed")

    entry = apps / f"{APP_ID}.desktop"
    entry.write_text(desktop_entry())
    entry.chmod(0o755)
    written.append(entry)

    if shortcut:
        desk = _desktop_dir()
        desk.mkdir(parents=True, exist_ok=True)
        link = desk / f"{APP_ID}.desktop"
        link.write_text(desktop_entry())
        link.chmod(0o755)
        if shutil.which("gio"):  # GNOME: mark as trusted so it can be launched
            subprocess.run(["gio", "set", str(link), "metadata::trusted", "true"], capture_output=True)
        written.append(link)

    _refresh_caches(apps, icons)
    if not quiet:
        print(f"{APP_NAME} added to the application menu:")
        for p in written:
            print("  ", p)
        print("\nPress the Super key and type “MwezeMC3D”. "
              "Right-click the icon in the dock and choose “Pin to Dash” to keep it there.")
        print("(If the icon does not show up at once, log out and back in.)")
    return written


def remove(quiet: bool = False) -> list[Path]:
    data = _data_home()
    icons = data / "icons" / "hicolor"
    targets = [data / "applications" / f"{APP_ID}.desktop", icons / "scalable" / "apps" / f"{APP_ID}.svg"]
    targets += [icons / f"{s}x{s}" / "apps" / f"{APP_ID}.png" for s in PNG_SIZES]
    targets.append(_desktop_dir() / f"{APP_ID}.desktop")
    removed = []
    for t in targets:
        if t.exists():
            t.unlink()
            removed.append(t)
    _refresh_caches(data / "applications", icons)
    if not quiet:
        print(f"{APP_NAME} removed from the application menu ({len(removed)} file(s)).")
    return removed
