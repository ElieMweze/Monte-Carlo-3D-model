"""Application entry point with splash screen."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_API", "pyside6")
# VTK renders through X11/GLX: on a Wayland desktop (Ubuntu's default) run Qt through XWayland.
if os.environ.get("WAYLAND_DISPLAY") and "QT_QPA_PLATFORM" not in os.environ:
    os.environ["QT_QPA_PLATFORM"] = "xcb"


def _splash_pixmap():
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap

    from .. import APP_LONG_NAME, APP_NAME, __version__
    from .icons import logo_pixmap

    w, h = 620, 340
    pm = QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor("#BFE6F7"))
    g.setColorAt(0.5, QColor("#87CEEB"))
    g.setColorAt(1, QColor("#2F7FB5"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(0, 0, w, h), 22, 22)
    p.drawPixmap(40, 90, logo_pixmap(150))
    p.setPen(QColor("#0B2540"))
    f = QFont()
    f.setPointSize(34)
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRectF(215, 95, 400, 60), Qt.AlignLeft | Qt.AlignVCenter, APP_NAME)
    f.setPointSize(14)
    f.setBold(False)
    p.setFont(f)
    p.drawText(QRectF(218, 152, 400, 30), Qt.AlignLeft | Qt.AlignVCenter, APP_LONG_NAME)
    f.setPointSize(10)
    p.setFont(f)
    p.setPen(QColor("#163B5C"))
    p.drawText(QRectF(218, 186, 380, 40), Qt.AlignLeft | Qt.TextWordWrap, "3D visualisation of MCNP and OpenMC models")
    p.setPen(QColor(255, 255, 255, 220))
    p.drawText(QRectF(0, h - 34, w - 24, 20), Qt.AlignRight, f"version {__version__}")
    p.end()
    return pm


def run(path: str | None = None) -> int:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QSplashScreen

    from .. import APP_NAME

    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setDesktopFileName("mwezemc3d")
    splash = QSplashScreen(_splash_pixmap())
    splash.show()
    app.processEvents()

    from .icons import app_icon
    from .main_window import MainWindow

    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    QTimer.singleShot(350, lambda: splash.finish(win))
    if path:
        QTimer.singleShot(50, lambda: win.open_path(path))
    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else None))
