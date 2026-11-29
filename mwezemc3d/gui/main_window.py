"""MwezeMC3D main window."""
from __future__ import annotations

import csv
import html
from pathlib import Path
from typing import Optional

import numpy as np
from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QDesktopServices,
    QGuiApplication,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from .. import APP_LONG_NAME, APP_NAME, __version__
from ..cli import examples_dir
from ..geometry import load_model
from ..render.colors import cell_colors
from ..render.scene import default_visibility, make_cell_mesh
from . import workers
from .icons import app_icon, icon, logo_pixmap
from .panels import ControlsPanel, ModelPanel
from .slice_view import SliceView
from .theme import NAVY, SKY, palette, stylesheet
from .viewer3d import Viewer3D

MODEL_FILTER = (
    "Monte Carlo models (*.i *.inp *.mcnp *.txt *.xml *.in *.dat);;"
    "MCNP input (*.i *.inp *.mcnp *.txt *.in *.dat *);;"
    "OpenMC XML (geometry.xml model.xml *.xml);;All files (*)"
)

EXAMPLES = [
    ("PWR fuel assembly", "mcnp/pwr_assembly.i", "MCNP · square lattice, control rod"),
    ("Transport cask", "mcnp/cask.i", "MCNP · macrobodies, LIKE BUT, TRCL, torus"),
    ("Hexagonal core", "mcnp/hex_core.i", "MCNP · LAT=2 hexagonal lattice"),
    ("OpenMC pin lattice", "openmc/pin_lattice", "OpenMC · rect lattice, materials.xml"),
    ("OpenMC hex bundle", "openmc/hex_assembly/model.xml", "OpenMC · hex lattice, model.xml"),
]


# ======================================================================
class WelcomePage(QWidget):
    def __init__(self, win: "MainWindow") -> None:
        super().__init__()
        self.win = win
        self.dark = True
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        card = QFrame()
        card.setObjectName("Card")
        card.setMaximumWidth(880)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(36, 30, 36, 30)
        cl.setSpacing(14)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(logo_pixmap(112))
        head.addWidget(logo)
        tl = QVBoxLayout()
        t = QLabel(APP_NAME)
        t.setObjectName("H1")
        tl.addWidget(t)
        s = QLabel(f"{APP_LONG_NAME}  ·  version {__version__}")
        s.setObjectName("H2")
        tl.addWidget(s)
        d = QLabel(
            "See your MCNP and OpenMC geometries in 3D. Cut them open, browse cells and materials, "
            "plot exact slices and overlay mesh tally results."
        )
        d.setWordWrap(True)
        d.setObjectName("Muted")
        tl.addWidget(d)
        head.addLayout(tl, 1)
        cl.addLayout(head)

        b = QPushButton(icon("open", NAVY), "   Open a model…   (Ctrl+O)")
        b.setObjectName("Primary")
        b.setMinimumHeight(44)
        b.clicked.connect(win.open_dialog)
        cl.addWidget(b)
        hint = QLabel("…or drag & drop an MCNP input, an OpenMC geometry.xml / model.xml, or a folder anywhere in this window.")
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        cl.addWidget(hint)

        lab = QLabel("Try an example")
        lab.setStyleSheet("font-weight: 700; margin-top: 6px;")
        cl.addWidget(lab)
        grid = QGridLayout()
        grid.setSpacing(10)
        for k, (name, rel, desc) in enumerate(EXAMPLES):
            btn = QPushButton(icon("cube", SKY), f"  {name}\n  {desc}")
            btn.setObjectName("Big")
            btn.setIconSize(QSize(26, 26))
            btn.clicked.connect(lambda _=False, r=rel: win.open_path(str(examples_dir() / r)))
            grid.addWidget(btn, k // 2, k % 2)
        cl.addLayout(grid)
        self.recent_label = QLabel("Recent")
        self.recent_label.setStyleSheet("font-weight: 700; margin-top: 6px;")
        cl.addWidget(self.recent_label)
        self.recent_box = QVBoxLayout()
        cl.addLayout(self.recent_box)
        row.addWidget(card, 4)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(1)
        foot = QLabel("Left-drag: rotate  ·  Right-drag / wheel: zoom  ·  Middle-drag / Shift+drag: pan  ·  Click: pick a cell")
        foot.setAlignment(Qt.AlignCenter)
        foot.setObjectName("Muted")
        outer.addWidget(foot)

    def set_recent(self, files: list[str]):
        while self.recent_box.count():
            w = self.recent_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.recent_label.setVisible(bool(files))
        for f in files[:5]:
            b = QPushButton(icon("open"), f"  {Path(f).name}   —   {f}")
            b.setStyleSheet("text-align: left;")
            b.clicked.connect(lambda _=False, p=f: self.win.open_path(p))
            self.recent_box.addWidget(b)

    def paintEvent(self, e):
        p = QPainter(self)
        r = self.rect()
        g = QLinearGradient(0, 0, 0, r.height())
        if self.dark:
            g.setColorAt(0, QColor("#163B5C"))
            g.setColorAt(0.45, QColor("#0F1F33"))
            g.setColorAt(1, QColor("#0A121E"))
        else:
            g.setColorAt(0, QColor("#CFEFFC"))
            g.setColorAt(1, QColor("#EEF4F9"))
        p.fillRect(r, g)
        rg = QRadialGradient(r.width() * 0.5, -r.height() * 0.15, r.width() * 0.6)
        c = QColor(SKY)
        c.setAlpha(70 if self.dark else 110)
        rg.setColorAt(0, c)
        rg.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(r, rg)
        p.end()


# ======================================================================
class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.theme = self.settings.value("theme", "dark")
        self.model = None
        self.cm = None
        self.colors = None
        self.visible = None
        self.selected = -1
        self.scheme = "Realistic"
        self.tallies = []
        self._load_task = None
        self._mesh_task = None
        self.setWindowTitle(f"{APP_NAME} — {APP_LONG_NAME}")
        self.setWindowIcon(app_icon())
        self.setAcceptDrops(True)
        self.resize(1500, 920)
        self._build()
        self.apply_theme(self.theme)
        self._refresh_recent()
        geo = self.settings.value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    # ------------------------------------------------------------------ building
    def _build(self):
        self.stack = QStackedWidget()
        self.welcome = WelcomePage(self)
        self.stack.addWidget(self.welcome)
        self.splitter = QSplitter(Qt.Horizontal)
        self.viewer = Viewer3D()
        self.slice = SliceView()
        self.splitter.addWidget(self.viewer)
        self.splitter.addWidget(self.slice)
        self.splitter.setSizes([900, 600])
        self.stack.addWidget(self.splitter)
        self.setCentralWidget(self.stack)

        self.model_panel = ModelPanel()
        self.left = QDockWidget("MODEL", self)
        self.left.setObjectName("ModelDock")
        self.left.setWidget(self.model_panel)
        self.left.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.left)
        self.controls = ControlsPanel()
        self.right = QDockWidget("CONTROLS", self)
        self.right.setObjectName("ControlsDock")
        self.right.setWidget(self.controls)
        self.right.setFeatures(self.left.features())
        self.addDockWidget(Qt.RightDockWidgetArea, self.right)
        self.left.setMinimumWidth(300)
        self.right.setMinimumWidth(350)
        self.resizeDocks([self.left, self.right], [360, 360], Qt.Horizontal)

        self._actions()
        self._menus()
        self._toolbar()
        self._statusbar()

        self.model_panel.visibility_edited.connect(self._edit_visibility)
        self.model_panel.selected.connect(lambda uid: self.select(uid, None, from_tree=True))
        self.model_panel.activated.connect(lambda uid: self._request("isolate", uid))
        self.model_panel.request.connect(self._request)
        self.controls.changed.connect(self._control_changed)
        self.controls.action.connect(self._control_action)
        self.viewer.picked.connect(self._picked3d)
        self.slice.hovered.connect(self._hover_slice)
        self.slice.picked.connect(lambda uid: self.select(uid, None))
        self.slice.plane_changed.connect(self._slice_plane_changed)
        self.set_layout("3d")
        self.stack.setCurrentIndex(0)

    def _act(self, text, slot, shortcut=None, ic=None, tip=None, checkable=False):
        a = QAction(text, self)
        if ic:
            a.setData(ic)
            a.setIcon(icon(ic))
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setToolTip(tip)
            a.setStatusTip(tip)
        a.setCheckable(checkable)
        if slot is not None:
            a.triggered.connect(slot)
        return a

    def _actions(self):
        A = self._act
        self.a_open = A("&Open model…", self.open_dialog, "Ctrl+O", "open", "Open an MCNP input or an OpenMC model")
        self.a_reload = A("&Reload", self.reload, "F5", "reload", "Reload the model from disk")
        self.a_shot = A("Save 3D &screenshot…", self.save_screenshot, "Ctrl+S", "camera", "Save a high-resolution picture of the 3D view")
        self.a_slice_png = A("Save s&lice image…", self.save_slice, "Ctrl+Shift+S", "slice")
        self.a_export = A("&Export 3D surfaces…", self.export_mesh, "Ctrl+E", "export", "VTK, STL, PLY, OBJ or glTF")
        self.a_csv = A("Export cell &table (CSV)…", self.export_csv, None, "layers")
        self.a_tally = A("Load &mesh tally (meshtal)…", self.load_tally, "Ctrl+M", "heat")
        self.a_quit = A("&Quit", self.close, "Ctrl+Q")
        self.a_rebuild = A("&Rebuild 3D", self.rebuild, "Ctrl+B", "wand", "Rebuild the 3D surfaces with the current quality settings")
        self.a_iso = A("Isometric", lambda: self.viewer.view("iso"), "0", "iso", "Isometric view (key 0)")
        self.a_x = A("Look along X", lambda: self.viewer.view("+x"), "1", "view_x", "View from +X (key 1)")
        self.a_y = A("Look along Y", lambda: self.viewer.view("+y"), "2", "view_y", "View from +Y (key 2)")
        self.a_z = A("Look along Z", lambda: self.viewer.view("+z"), "3", "view_z", "View from +Z, top (key 3)")
        self.a_cut = A("Cut-away", lambda v: self.controls.cb_clip.setChecked(v), "C", "cut", "Cut the model open (C)", True)
        self.a_full = A("Full screen", self._toggle_full, "F11")
        self.a_locate = A("&Locate a point…", self.locate_dialog, "Ctrl+L", "target", "Cell and material at a point")
        self.a_info = A("Model &information", self.info_dialog, "Ctrl+I", "info")
        self.a_warn = A("&Warnings", self.warnings_dialog, None, "warning")
        self.a_guide = A("&Quick guide", self.guide_dialog, "F1", "help")
        self.a_about = A(f"&About {APP_NAME}", self.about_dialog, None, "info")
        self.layout_group = QActionGroup(self)
        self.a_l3d = A("3D view", lambda: self.set_layout("3d"), "Ctrl+1", "monitor", "3D view only", True)
        self.a_lsplit = A("Split view", lambda: self.set_layout("split"), "Ctrl+2", "split", "3D and slice side by side", True)
        self.a_l2d = A("Slice view", lambda: self.set_layout("2d"), "Ctrl+3", "slice", "Exact 2D slice only", True)
        for a in (self.a_l3d, self.a_lsplit, self.a_l2d):
            self.layout_group.addAction(a)
        self.a_l3d.setChecked(True)
        self.theme_group = QActionGroup(self)
        self.a_dark = A("Dark", lambda: self.apply_theme("dark"), None, None, None, True)
        self.a_light = A("Light", lambda: self.apply_theme("light"), None, None, None, True)
        self.theme_group.addAction(self.a_dark)
        self.theme_group.addAction(self.a_light)
        for a in (self.a_reload, self.a_shot, self.a_slice_png, self.a_export, self.a_csv, self.a_rebuild,
                  self.a_locate, self.a_info, self.a_warn, self.a_tally, self.a_cut):
            a.setEnabled(False)
        self.model_actions = [self.a_reload, self.a_shot, self.a_slice_png, self.a_export, self.a_csv,
                              self.a_rebuild, self.a_locate, self.a_info, self.a_warn, self.a_tally, self.a_cut]

    def _menus(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        m.addAction(self.a_open)
        self.m_examples = m.addMenu(icon("cube"), "Open &example")
        for name, rel, desc in EXAMPLES:
            a = self.m_examples.addAction(f"{name}  —  {desc}")
            a.triggered.connect(lambda _=False, r=rel: self.open_path(str(examples_dir() / r)))
        self.m_recent = m.addMenu(icon("reload"), "Open &recent")
        m.addAction(self.a_reload)
        m.addSeparator()
        m.addAction(self.a_tally)
        m.addSeparator()
        m.addAction(self.a_shot)
        m.addAction(self.a_slice_png)
        m.addAction(self.a_export)
        m.addAction(self.a_csv)
        m.addSeparator()
        m.addAction(self.a_quit)

        m = mb.addMenu("&View")
        for a in (self.a_l3d, self.a_lsplit, self.a_l2d):
            m.addAction(a)
        m.addSeparator()
        for a in (self.a_iso, self.a_x, self.a_y, self.a_z):
            m.addAction(a)
        m.addAction(self._act("Look from below", lambda: self.viewer.view("-z")))
        m.addSeparator()
        m.addAction(self.a_cut)
        m.addSeparator()
        m.addAction(self.left.toggleViewAction())
        m.addAction(self.right.toggleViewAction())
        tm = m.addMenu(icon("sun"), "Theme")
        tm.addAction(self.a_dark)
        tm.addAction(self.a_light)
        m.addAction(self.a_full)

        m = mb.addMenu("&Tools")
        m.addAction(self.a_rebuild)
        m.addAction(self.a_locate)
        m.addSeparator()
        m.addAction(self.a_info)
        m.addAction(self.a_warn)

        m = mb.addMenu("&Help")
        m.addAction(self.a_guide)
        m.addAction(self._act("Project on GitHub", lambda: QDesktopServices.openUrl(QUrl("https://github.com/ElieMweze/Monte-Carlo-3D-model"))))
        m.addSeparator()
        m.addAction(self.a_about)

    def _toolbar(self):
        tb = QToolBar("Main")
        tb.setObjectName("MainToolbar")
        tb.setMovable(False)
        tb.setIconSize(QSize(22, 22))
        tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.addToolBar(Qt.TopToolBarArea, tb)
        for a in (self.a_open, self.a_reload):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_l3d, self.a_lsplit, self.a_l2d):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_iso, self.a_x, self.a_y, self.a_z, self.a_cut):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_rebuild, self.a_locate, self.a_tally):
            tb.addAction(a)
        tb.addSeparator()
        for a in (self.a_shot, self.a_export):
            tb.addAction(a)
        spacer = QWidget()
        spacer.setSizePolicy(spacer.sizePolicy().horizontalPolicy().Expanding, spacer.sizePolicy().verticalPolicy().Preferred)
        tb.addWidget(spacer)
        self.brand = QLabel(f"  {APP_NAME}  ")
        tb.addWidget(self.brand)
        self.toolbar = tb

    def _statusbar(self):
        sb = self.statusBar()
        self.st_msg = QLabel("Ready")
        sb.addWidget(self.st_msg, 1)
        self.st_progress = QProgressBar()
        self.st_progress.setMaximumWidth(220)
        self.st_progress.setRange(0, 1000)
        self.st_progress.hide()
        sb.addPermanentWidget(self.st_progress)
        self.st_cancel = QPushButton("Cancel")
        self.st_cancel.hide()
        self.st_cancel.clicked.connect(self._cancel_mesh)
        sb.addPermanentWidget(self.st_cancel)
        self.st_point = QLabel("")
        sb.addPermanentWidget(self.st_point)

    # ------------------------------------------------------------------ theme & layout
    def apply_theme(self, name: str):
        self.theme = name
        self.settings.setValue("theme", name)
        QApplication.instance().setStyleSheet(stylesheet(name))
        pal = palette(name)
        (self.a_dark if name == "dark" else self.a_light).setChecked(True)
        color = pal["text"]
        for a in self.findChildren(QAction):
            ic = a.data()
            if isinstance(ic, str):
                a.setIcon(icon(ic, color))
        self.slice.set_ui_colors(pal)
        self.brand.setStyleSheet(f"font-weight: 800; color: {pal['accent']}; letter-spacing: 1px; font-size: 11pt;")
        self.welcome.dark = name == "dark"
        self.welcome.update()
        if name == "light" and self.viewer.background == "Midnight sky":
            self.controls.background.setCurrentText("Blue sky")
        elif name == "dark" and self.viewer.background == "Blue sky":
            self.controls.background.setCurrentText("Midnight sky")

    def set_layout(self, mode: str):
        self.viewer.setVisible(mode in ("3d", "split"))
        self.slice.setVisible(mode in ("2d", "split"))
        {"3d": self.a_l3d, "split": self.a_lsplit, "2d": self.a_l2d}[mode].setChecked(True)
        if mode == "split":
            def sizes():
                w = max(self.splitter.width(), 400)
                self.splitter.setSizes([int(w * 0.55), int(w * 0.45)])

            QTimer.singleShot(0, sizes)
        if mode in ("2d", "split"):
            self.slice.schedule()

    def _toggle_full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    # ------------------------------------------------------------------ loading
    def open_dialog(self):
        start = self.settings.value("last_dir", str(Path.home()))
        path, _ = QFileDialog.getOpenFileName(self, "Open a Monte Carlo model", start, MODEL_FILTER)
        if path:
            self.open_path(path)

    def reload(self):
        if self.model is not None:
            self.open_path(self.model.filename, keep_camera=True)

    def open_path(self, path: str, keep_camera: bool = False):
        path = str(path)
        if not Path(path).exists():
            QMessageBox.warning(self, APP_NAME, f"File not found:\n{path}")
            return
        self._busy(f"Reading {Path(path).name} …", 0.02)

        def job(task):
            return load_model(path)

        t = workers.Task(job)
        t.signals.done.connect(lambda m: self._loaded(m, path, keep_camera))
        t.signals.failed.connect(lambda err: self._failed("Could not read the model", err))
        self._load_task = workers.start(t)

    def _loaded(self, model, path, keep_camera):
        self._idle()
        if model is None:
            return
        if not model.cell_list:
            QMessageBox.warning(self, APP_NAME, "No cells were found in this file.\n\n" + "\n".join(model.warnings[:20]))
            return
        self.settings.setValue("last_dir", str(Path(path).parent))
        self._add_recent(path)
        self.model = model
        self.selected = -1
        self.tallies = []
        self.controls.tally.blockSignals(True)
        self.controls.tally.clear()
        self.controls.tally.addItem("— none —", None)
        self.controls.tally.blockSignals(False)
        self.visible = default_visibility(model)
        if self.controls.cb_void.isChecked():
            self._apply_void(True, update=False)
        self.colors = cell_colors(model, self.scheme)
        self.stack.setCurrentIndex(1)
        for a in self.model_actions:
            a.setEnabled(True)
        self.setWindowTitle(f"{Path(path).name} — {APP_NAME}")
        self.model_panel.set_model(model, self.colors, self.visible)
        self.controls.set_bounds(model.bounds())
        self.controls.show_selection("Click a cell in 3D, in the slice or in the tree", "")
        self.viewer.set_model(model)
        self.viewer.colors, self.viewer.visible = self.colors, self.visible
        self.slice.set_model(model)
        self.slice.set_colors(self.colors, self.visible)
        self._sync_clip_from_controls()
        self.st_msg.setText(
            f"{model.code} model loaded: {len(model.cells)} cells, {len(model.surfaces)} surfaces"
            + (f" — {len(model.warnings)} warning(s)" if model.warnings else "")
        )
        self.rebuild(reset_camera=not keep_camera)
        if model.warnings:
            self.a_warn.setText(f"&Warnings ({len(model.warnings)})")

    def rebuild(self, reset_camera: bool = False):
        if self.model is None:
            return
        if self._mesh_task is not None:
            self._mesh_task.cancel()
        settings = self.controls.mesh_settings()
        model = self.model

        def job(task):
            return make_cell_mesh(model, settings, progress=task.report, cancel=task.is_cancelled)

        t = workers.Task(job)
        t.signals.progress.connect(lambda f, msg: self._busy(msg + " …", f, cancellable=True))
        t.signals.done.connect(lambda cm: self._meshed(cm, model, reset_camera))
        t.signals.failed.connect(lambda err: self._failed("Could not build the 3D surfaces", err))
        self._mesh_task = workers.start(t)
        self._busy("Building 3D surfaces …", 0.0, cancellable=True)

    def _meshed(self, cm, model, reset_camera):
        self._idle()
        if model is not self.model:
            return
        if cm is None:
            self.st_msg.setText("Nothing to show in 3D for this region")
            return
        self.cm = cm
        self.viewer.colors, self.viewer.visible = self.colors, self.visible
        self.viewer.set_cell_mesh(cm, reset_camera=reset_camera or self.viewer._actor is None)
        self.viewer.set_display(self.colors, self.visible, highlight=self.selected)
        if self.controls.cb_outline.isChecked():
            self.viewer.set_outline(True)
        if self.controls.cb_ssao.isChecked():
            self.viewer.set_ssao(True)
        nx, ny, nz = cm.grid.labels.shape
        self.st_msg.setText(
            f"3D ready — {cm.n_faces:,} triangles from a {nx}×{ny}×{nz} voxel grid "
            f"(voxel ≈ {cm.grid.spacing.max():.3g} cm). Slices and caps are exact."
        )

    def _cancel_mesh(self):
        if self._mesh_task is not None:
            self._mesh_task.cancel()
        self._idle()
        self.st_msg.setText("3D build cancelled")

    def _busy(self, msg, frac, cancellable=False):
        self.st_msg.setText(msg)
        self.st_progress.show()
        self.st_progress.setValue(int(1000 * max(0.0, min(1.0, frac))))
        self.st_cancel.setVisible(cancellable)

    def _idle(self):
        self.st_progress.hide()
        self.st_cancel.hide()

    def _failed(self, title, err):
        self._idle()
        first = err.strip().splitlines()[0] if err.strip() else "unknown error"
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle(APP_NAME)
        box.setText(f"<b>{html.escape(title)}</b><br><br>{html.escape(first)}")
        box.setDetailedText(err)
        box.exec()
        self.st_msg.setText(title)

    # ------------------------------------------------------------------ recent files
    def _add_recent(self, path):
        files = [f for f in (self.settings.value("recent", []) or []) if f != path]
        files.insert(0, path)
        self.settings.setValue("recent", files[:10])
        self._refresh_recent()

    def _refresh_recent(self):
        files = [f for f in (self.settings.value("recent", []) or []) if Path(f).exists()]
        if isinstance(files, str):
            files = [files]
        self.m_recent.clear()
        for f in files:
            a = self.m_recent.addAction(f)
            a.triggered.connect(lambda _=False, p=f: self.open_path(p))
        self.m_recent.setEnabled(bool(files))
        self.welcome.set_recent(files)

    # ------------------------------------------------------------------ display updates
    def _push_display(self, tree=True):
        if self.model is None:
            return
        self.viewer.set_display(self.colors, self.visible, highlight=self.selected)
        self.slice.set_colors(self.colors, self.visible, self.selected)
        if tree:
            self.model_panel.refresh(self.colors, self.visible)

    def _edit_visibility(self, edits: dict):
        for uid, v in edits.items():
            self.visible[uid] = v
        self._push_display(tree=len(edits) > 1)

    def _apply_void(self, show, update=True):
        for c in self.model.cell_list:
            if c.is_void and c.is_leaf and not c.graveyard:
                self.visible[c.uid] = show
        if update:
            self._push_display()

    def _request(self, act, uid):
        m = self.model
        if m is None:
            return
        if act == "show_all":
            self.visible[:] = [c.is_leaf and not c.graveyard for c in m.cell_list]
        elif act == "hide_all":
            self.visible[:] = False
        elif act == "default":
            self.visible[:] = default_visibility(m)
        elif act == "invert":
            ok = np.array([c.is_leaf and not c.graveyard for c in m.cell_list])
            self.visible[:] = ok & ~self.visible
        elif act == "isolate":
            self.visible[:] = False
            self.visible[uid] = True
            self.select(uid, None)
        elif act == "hide":
            self.visible[uid] = False
        elif act == "show":
            self.visible[uid] = True
        elif act in ("only_material", "hide_material"):
            mat = m.cell_list[uid].material
            for c in m.cell_list:
                if c.material == mat and c.is_leaf and not c.graveyard:
                    self.visible[c.uid] = act == "only_material"
                elif act == "only_material":
                    self.visible[c.uid] = False
        elif act == "zoom":
            self.viewer.zoom_to(uid)
            return
        elif act == "copy":
            QGuiApplication.clipboard().setText(m.cell_list[uid].card or str(m.cell_list[uid].region))
            self.st_msg.setText("Cell card copied to the clipboard")
            return
        self._push_display()

    def select(self, uid: int, point, from_tree=False):
        m = self.model
        if m is None:
            return
        self.selected = uid
        if uid < 0:
            txt = "No cell here (outside the model or undefined)"
            if point is not None:
                txt += f"\nx={point[0]:.4g}  y={point[1]:.4g}  z={point[2]:.4g}"
            self.controls.show_selection("Nothing selected", txt)
            self._push_display(tree=False)
            return
        c = m.cell_list[uid]
        lines = [
            f"<b>Material</b>: {html.escape(m.material_name(c.material))}",
            f"<b>Density</b>: {c.density:g}" + (" g/cm³" if c.density < 0 else " atoms/b·cm") if c.density is not None else "<b>Density</b>: —",
            f"<b>Universe</b>: {c.universe}",
        ]
        if c.importance is not None:
            lines.append(f"<b>Importance</b>: {c.importance:g}")
        if c.transform is not None:
            lines.append("<b>Transform</b>: TRCL")
        region = str(c.region)
        lines.append(f"<b>Region</b>: <code>{html.escape(region[:220])}{'…' if len(region) > 220 else ''}</code>")
        if point is not None:
            lines.append(f"<b>Point</b>: ({point[0]:.4g}, {point[1]:.4g}, {point[2]:.4g}) cm")
        title = f"Cell {c.id}" + (f" — {c.name}" if c.name else "")
        self.controls.show_selection(title, "<br>".join(lines))
        self.controls.sel_body.setTextFormat(Qt.RichText)
        if not from_tree:
            self.model_panel.select_uid(uid)
        self._push_display(tree=False)
        self.st_msg.setText(f"Selected cell {c.id} ({m.material_name(c.material)})")

    def _picked3d(self, uid, point):
        self.select(uid, point)

    def _hover_slice(self, info):
        if not info:
            self.st_point.setText("")
            return
        p = info["point"]
        txt = f"x {p[0]:.4g}   y {p[1]:.4g}   z {p[2]:.4g} cm"
        uid = info.get("uid", -1)
        if uid >= 0 and self.model is not None:
            c = self.model.cell_list[uid]
            txt += f"    │  cell {c.id} (u{c.universe}) · {self.model.material_name(c.material)}"
        if "tally" in info and np.isfinite(info["tally"]):
            txt += f"    │  tally {info['tally']:.4e}"
        self.st_point.setText(txt)

    # ------------------------------------------------------------------ controls
    def _control_changed(self, name, value):
        v = self.viewer
        if name == "scheme":
            self.scheme = value
            if self.model is not None:
                self.colors = cell_colors(self.model, value)
                self._push_display()
        elif name == "opacity":
            v.opacity = value
            if self.model is not None:
                v.set_display(self.colors, self.visible)
        elif name == "background":
            v.set_background(value)
        elif name == "show_void" and self.model is not None:
            self._apply_void(value)
        elif name == "axes":
            v.set_axes(value)
        elif name == "outline":
            v.set_outline(value)
        elif name == "parallel":
            v.set_parallel(value)
        elif name == "ssao":
            v.set_ssao(value)
        elif name in ("clip", "clip_axis", "clip_flip", "cap", "clip_slider", "clip_pos"):
            if name == "clip":
                self.a_cut.setChecked(bool(value))
            if name == "clip_axis":
                self._set_clip_axis_default()
            elif name == "clip_slider" and self.model is not None:
                b = self._clip_box()
                ax = self.controls.clip_axis.checkedId()
                pos = b.lo[ax] + value * (b.hi[ax] - b.lo[ax])
                self.controls.set_clip_pos(pos, value)
            elif name == "clip_pos" and self.model is not None:
                b = self._clip_box()
                ax = self.controls.clip_axis.checkedId()
                self.controls.set_clip_pos(value, (value - b.lo[ax]) / max(b.hi[ax] - b.lo[ax], 1e-12))
            self._sync_clip_from_controls()
            if self.controls.cb_sync.isChecked() and self.model is not None and name != "cap":
                self.slice.blockSignals(True)
                if self.slice.axis != v.clip_axis:
                    self.slice.set_axis(v.clip_axis)
                self.slice.set_position(v.clip_pos)
                self.slice.blockSignals(False)
        elif name == "tally":
            v.set_tally(value, show3d=self.controls.cb_tally3d.isChecked())
            self.slice.set_tally(value)
        elif name == "tally3d":
            v.set_tally(v.tally, show3d=value)
        elif name == "tally_opacity":
            v.set_tally(v.tally, opacity=value)

    def _clip_box(self):
        return self.cm.grid.box if self.cm is not None else self.model.bounds()

    def _set_clip_axis_default(self):
        if self.model is None:
            return
        b = self._clip_box()
        ax = self.controls.clip_axis.checkedId()
        self.controls.set_clip_pos(float(b.center[ax]), 0.5)

    def _sync_clip_from_controls(self):
        c = self.controls
        if self.model is not None and c.clip_spin.value() == 0.0 and c.clip_slider.value() == 500:
            b = self.model.bounds()
            c.set_clip_pos(float(b.center[c.clip_axis.checkedId()]), 0.5)
        self.viewer.set_clip(c.cb_clip.isChecked(), c.clip_axis.checkedId(), c.clip_spin.value(),
                             c.cb_flip.isChecked(), c.cb_cap.isChecked())

    def _slice_plane_changed(self, axis, pos):
        c = self.controls
        if not c.cb_sync.isChecked() or self.model is None or not c.cb_clip.isChecked():
            return
        c.clip_axis.button(axis).setChecked(True)
        b = self._clip_box()
        c.set_clip_pos(pos, (pos - b.lo[axis]) / max(b.hi[axis] - b.lo[axis], 1e-12))
        self._sync_clip_from_controls()

    def _control_action(self, name):
        if name == "rebuild":
            self.rebuild()
        elif name == "load_tally":
            self.load_tally()
        elif self.selected >= 0:
            if name == "sel_hide":
                self._request("hide", self.selected)
            elif name == "sel_isolate":
                self._request("isolate", self.selected)
            elif name == "sel_zoom":
                self.viewer.zoom_to(self.selected)

    # ------------------------------------------------------------------ tallies
    def load_tally(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load an MCNP mesh tally", self.settings.value("last_dir", ""),
                                              "MCNP meshtal (meshtal* *.msht *.txt);;All files (*)")
        if not path:
            return
        from ..geometry.meshtal import read_meshtal

        try:
            tallies = read_meshtal(path)
        except Exception as exc:
            self._failed("Could not read the mesh tally file", str(exc))
            return
        if not tallies:
            QMessageBox.information(self, APP_NAME, "No rectangular mesh tally in column format was found in this file.")
            return
        for t in tallies:
            self.tallies.append(t)
            self.controls.tally.addItem(f"{t.label} — {Path(path).name}", t)
        self.controls.tally.setCurrentIndex(self.controls.tally.count() - len(tallies))
        self.st_msg.setText(f"{len(tallies)} mesh tally(ies) loaded")

    # ------------------------------------------------------------------ export
    def save_screenshot(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save 3D screenshot", self._suggest(".png"), "PNG image (*.png);;JPEG (*.jpg)")
        if path:
            self.viewer.screenshot(path)
            self.st_msg.setText(f"Saved {path}")

    def save_slice(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save slice image", self._suggest("_slice.png"), "PNG image (*.png)")
        if path:
            if not self.slice.isVisible():
                self.set_layout("split")
                QApplication.processEvents()
            self.slice.current_image().save(path)
            self.st_msg.setText(f"Saved {path}")

    def export_mesh(self):
        if self.cm is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export visible cells", self._suggest(".vtp"),
            "VTK PolyData (*.vtp);;Legacy VTK (*.vtk);;STL (*.stl);;PLY (*.ply);;OBJ (*.obj);;glTF binary (*.glb)",
        )
        if not path:
            return
        mesh = self.cm.submesh(self.visible)
        uids = mesh.cell_data["uid"]
        mesh.cell_data["cell"] = np.array([self.model.cell_list[u].id for u in uids])
        mesh.cell_data["material"] = np.array([self.model.cell_list[u].material for u in uids])
        mesh.cell_data["RGB"] = self.colors[uids]
        suffix = Path(path).suffix.lower()
        try:
            if suffix in (".obj", ".glb", ".gltf"):
                import pyvista as pv

                p = pv.Plotter(off_screen=True)
                p.add_mesh(mesh, scalars="RGB", rgb=True)
                (p.export_obj if suffix == ".obj" else p.export_gltf)(path)
                p.close()
            else:
                mesh.save(path)
        except Exception as exc:
            self._failed("Export failed", str(exc))
            return
        self.st_msg.setText(f"Exported {mesh.n_cells:,} triangles to {path}")

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export cell table", self._suggest("_cells.csv"), "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["cell", "universe", "material", "material_name", "density", "importance", "fill", "lattice", "graveyard", "name"])
            for c in self.model.cell_list:
                w.writerow([c.id, c.universe, c.material, self.model.material_name(c.material), c.density, c.importance,
                            c.fill, c.lattice.kind if c.lattice else "", c.graveyard, c.name])
        self.st_msg.setText(f"Saved {path}")

    def _suggest(self, suffix):
        base = Path(self.model.filename) if self.model else Path.home() / "mwezemc3d"
        if base.name in ("geometry.xml", "model.xml"):
            base = base.parent / base.parent.name
        return str(base.with_suffix("")) + suffix

    # ------------------------------------------------------------------ dialogs
    def _text_dialog(self, title, text, rich=False):
        d = QDialog(self)
        d.setWindowTitle(title)
        d.resize(760, 560)
        lay = QVBoxLayout(d)
        if rich:
            w = QTextBrowser()
            w.setOpenExternalLinks(True)
            w.setHtml(text)
        else:
            w = QPlainTextEdit(text)
            w.setReadOnly(True)
            w.setStyleSheet("font-family: monospace;")
        lay.addWidget(w)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec()

    def info_dialog(self):
        if self.model is not None:
            self._text_dialog("Model information", self.model.summary())

    def warnings_dialog(self):
        if self.model is not None:
            text = "\n".join(self.model.warnings) or "No warnings — every card was understood."
            self._text_dialog("Warnings", text)

    def locate_dialog(self):
        if self.model is None:
            return
        d = QDialog(self)
        d.setWindowTitle("Locate a point")
        lay = QVBoxLayout(d)
        form = QFormLayout()
        c = self.model.bounds().center
        spins = []
        for k, ax in enumerate("xyz"):
            s = QDoubleSpinBox()
            s.setRange(-1e9, 1e9)
            s.setDecimals(4)
            s.setValue(float(c[k]))
            s.setSuffix(" cm")
            form.addRow(ax, s)
            spins.append(s)
        lay.addLayout(form)
        out = QLabel("")
        out.setTextFormat(Qt.RichText)
        out.setWordWrap(True)
        lay.addWidget(out)

        def go():
            p = np.array([s.value() for s in spins])
            lab, mat = self.model.classify(p[None, :])
            uid = int(lab[0])
            if uid < 0:
                out.setText("<b>Undefined</b> — this point is in no cell (outside the model or a geometry error).")
            else:
                cell = self.model.cell_list[uid]
                out.setText(
                    f"<b>Cell {cell.id}</b> (universe {cell.universe})<br>"
                    f"Material: {html.escape(self.model.material_name(int(mat[0])))}"
                    + ("<br><i>graveyard / outside</i>" if cell.graveyard else "")
                )
                self.select(uid, p)

        bb = QDialogButtonBox()
        b = bb.addButton("Locate", QDialogButtonBox.AcceptRole)
        b.setObjectName("Primary")
        bb.addButton(QDialogButtonBox.Close)
        bb.accepted.connect(go)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        d.exec()

    def guide_dialog(self):
        sky = SKY
        self._text_dialog(
            "Quick guide",
            f"""
<h2 style="color:{sky}">{APP_NAME} quick guide</h2>
<h3>Opening models</h3>
<ul><li><b>MCNP</b>: any input file (cells, surfaces, data blocks).</li>
<li><b>OpenMC</b>: <code>geometry.xml</code> (with <code>materials.xml</code> next to it), a single <code>model.xml</code>,
or a folder containing them. From Python, write them with <code>model.export_to_xml()</code>.</li>
<li>Drag &amp; drop a file or folder onto the window.</li></ul>
<h3>3D view</h3>
<table cellpadding=3>
<tr><td><b>Left drag</b></td><td>rotate</td></tr>
<tr><td><b>Right drag / wheel</b></td><td>zoom</td></tr>
<tr><td><b>Middle drag, Shift + left drag</b></td><td>pan</td></tr>
<tr><td><b>Click</b></td><td>select the cell under the mouse</td></tr>
<tr><td><b>0 1 2 3</b></td><td>isometric, X, Y, Z views</td></tr>
<tr><td><b>C</b></td><td>toggle the cut-away</td></tr>
<tr><td><b>Ctrl+1 / 2 / 3</b></td><td>3D, split, slice layouts</td></tr>
<tr><td><b>Ctrl+B</b></td><td>rebuild the 3D surfaces</td></tr>
<tr><td><b>Ctrl+L</b></td><td>locate a point</td></tr>
<tr><td><b>Ctrl+S</b></td><td>save a high-resolution screenshot</td></tr></table>
<h3>How the pictures are made</h3>
<p>The <b>2D slice</b> and the <b>cut-away cap</b> are exact: every pixel is classified against the real
surfaces, universes, lattices and transforms. The <b>3D surfaces</b> are extracted from a voxel grid
(SurfaceNets) and then each vertex is snapped onto the true surface. Use a higher <i>Quality</i>
or a <i>Region of interest</i> to see thin layers in 3D.</p>
<h3>Cells</h3>
<p>Tick cells or whole materials on and off in the left panel. Right-click a cell to isolate it,
hide its material or zoom to it. Double-click isolates.</p>
<h3>Mesh tallies</h3>
<p>Load an MCNP <code>meshtal</code> file (rectangular FMESH, column format). The values are drawn
in 3D as translucent voxels, over the slice, and on the cut-away cap.</p>
""",
            rich=True,
        )

    def about_dialog(self):
        d = QDialog(self)
        d.setWindowTitle(f"About {APP_NAME}")
        lay = QVBoxLayout(d)
        lay.setContentsMargins(30, 24, 30, 20)
        row = QHBoxLayout()
        lg = QLabel()
        lg.setPixmap(logo_pixmap(96))
        row.addWidget(lg)
        col = QVBoxLayout()
        t = QLabel(APP_NAME)
        t.setObjectName("H1")
        col.addWidget(t)
        s = QLabel(f"{APP_LONG_NAME} · version {__version__}")
        s.setObjectName("H2")
        col.addWidget(s)
        row.addLayout(col, 1)
        lay.addLayout(row)
        body = QLabel(
            "A 3D viewer for MCNP and OpenMC geometries, for nuclear engineers.<br><br>"
            "Exact constructive-solid-geometry engine · universes, lattices, transforms, macrobodies · "
            "SurfaceNets surfaces snapped to the true geometry · exact slices and cut-away caps · mesh tallies.<br><br>"
            "Inspired by <a href='https://github.com/Fusion4Energy/llevant'>llevant</a> (Fusion for Energy).<br>"
            "Built with Python, NumPy, VTK, PyVista and Qt.<br><br>"
            "<a href='https://github.com/ElieMweze/Monte-Carlo-3D-model'>github.com/ElieMweze/Monte-Carlo-3D-model</a>"
        )
        body.setWordWrap(True)
        body.setOpenExternalLinks(True)
        body.setTextFormat(Qt.RichText)
        lay.addWidget(body)
        bb = QDialogButtonBox(QDialogButtonBox.Ok)
        bb.accepted.connect(d.accept)
        lay.addWidget(bb)
        d.resize(560, 360)
        d.exec()

    # ------------------------------------------------------------------ drag & drop, close
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if urls:
            self.open_path(urls[0].toLocalFile())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.selected >= 0:
            self.select(-1, None)
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        for t in (self._mesh_task, self._load_task):
            if t is not None:
                t.cancel()
        workers.pool().waitForDone(3000)
        try:
            self.viewer.plotter.close()
        except Exception:  # pragma: no cover
            pass
        super().closeEvent(e)
