"""Side panels: model browser (cells / materials) and display controls."""
from __future__ import annotations

from typing import Optional

import numpy as np
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..render.colors import SCHEMES
from ..render.voxel import QUALITY_PRESETS
from .icons import icon as _icon

ACCENT = "#4FA9D6"


def icon(name, color=ACCENT):
    return _icon(name, color)
from .theme import BACKGROUNDS

UID_ROLE = Qt.UserRole + 1
KIND_ROLE = Qt.UserRole + 2


def swatch(rgb, size: int = 14) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(int(rgb[0]), int(rgb[1]), int(rgb[2])))
    p.setPen(QColor(0, 0, 0, 90))
    p.drawRoundedRect(1, 1, size - 2, size - 2, 4, 4)
    p.end()
    return QIcon(pm)


# ======================================================================
class ModelPanel(QWidget):
    visibility_edited = Signal(object)  # dict uid -> bool
    selected = Signal(int)
    activated = Signal(int)
    request = Signal(str, int)  # action, uid

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.model = None
        self.colors = None
        self._items: dict[int, QTreeWidgetItem] = {}
        self._mat_items: dict[int, QTreeWidgetItem] = {}
        self._updating = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        card = QFrame()
        card.setObjectName("InfoCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 10, 12, 10)
        top = QHBoxLayout()
        self.title = QLabel("No model loaded")
        self.title.setStyleSheet("font-weight: 700; font-size: 11pt;")
        self.title.setWordWrap(True)
        top.addWidget(self.title, 1)
        self.badge = QLabel("")
        self.badge.setObjectName("Badge")
        self.badge.hide()
        top.addWidget(self.badge, 0, Qt.AlignTop)
        cl.addLayout(top)
        self.stats = QLabel("Open an MCNP input or an OpenMC XML model.")
        self.stats.setObjectName("Muted")
        self.stats.setWordWrap(True)
        cl.addWidget(self.stats)
        lay.addWidget(card)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter cells, materials, names…")
        self.search.addAction(icon("search", "#8CA0B8"), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)

        self.tabs = QTabWidget()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Cell", "Material"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setIconSize(QSize(14, 14))
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tree.setColumnWidth(0, 170)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.currentItemChanged.connect(self._current_changed)
        self.tree.itemDoubleClicked.connect(self._double_clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tabs.addTab(self.tree, icon("layers"), "Cells")

        self.mats = QTreeWidget()
        self.mats.setHeaderLabels(["Material", "Cells", "Density"])
        self.mats.setAlternatingRowColors(True)
        self.mats.setRootIsDecorated(False)
        self.mats.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.mats.itemChanged.connect(self._mat_changed)
        self.tabs.addTab(self.mats, icon("palette"), "Materials")
        lay.addWidget(self.tabs, 1)

        row = QHBoxLayout()
        for text, act, tip in (
            ("Show all", "show_all", "Show every material and void cell"),
            ("Default", "default", "Show material cells, hide voids"),
            ("Hide all", "hide_all", "Hide every cell"),
            ("Invert", "invert", "Invert the visibility"),
        ):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, a=act: self.request.emit(a, -1))
            row.addWidget(b)
        lay.addLayout(row)

    # ------------------------------------------------------------------
    def set_model(self, model, colors, visible):
        self.model = model
        self.colors = colors
        self._updating = True
        self.tree.clear()
        self.mats.clear()
        self._items.clear()
        self._mat_items.clear()
        if model is None:
            self._updating = False
            return
        from pathlib import Path

        self.title.setText(Path(model.filename).name)
        self.badge.setText(model.code)
        self.badge.show()
        self.stats.setText(
            f"{len(model.cells)} cells · {len(model.surfaces)} surfaces · {len(model.universes)} universes · "
            f"{len({c.material for c in model.cell_list if c.material > 0})} materials"
            + (f"\n⚠ {len(model.warnings)} warning(s) — see Tools ▸ Warnings" if model.warnings else "")
        )
        order = model.visible_universes() + [u for u in sorted(model.universes) if u not in model.visible_universes()]
        for u in order:
            uni = model.universes[u]
            title = "Universe 0 — real world" if u == model.root else f"Universe {u}"
            top = QTreeWidgetItem([title, f"{len(uni.cells)} cells"])
            top.setData(0, KIND_ROLE, "universe")
            top.setFlags(top.flags() | Qt.ItemIsAutoTristate | Qt.ItemIsUserCheckable)
            top.setIcon(0, icon("layers", "#87CEEB"))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.tree.addTopLevelItem(top)
            for c in uni.cells:
                if c.lattice is not None:
                    mat = f"lattice ({c.lattice.kind}) → u{', u'.join(str(x) for x in sorted(c.lattice.universes_used())[:6])}"
                elif c.fill is not None:
                    mat = f"filled with universe {c.fill}"
                elif c.graveyard:
                    mat = "graveyard (outside)"
                else:
                    mat = model.material_name(c.material)
                dens = "" if c.density is None else f"{c.density:g}"
                label = f"{c.id}" + (f"  {c.name}" if c.name else "")
                it = QTreeWidgetItem([label, mat])
                it.setData(0, UID_ROLE, c.uid)
                it.setData(0, KIND_ROLE, "cell")
                tip = (c.card[:400] if c.card else str(c.region)) + (f"\ndensity: {dens}" if dens else "")
                it.setToolTip(0, tip)
                it.setToolTip(1, tip)
                if c.is_leaf:
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.Checked if visible[c.uid] else Qt.Unchecked)
                    it.setIcon(0, swatch(colors[c.uid]))
                else:
                    it.setIcon(0, icon("cube", "#8CA0B8"))
                top.addChild(it)
                self._items[c.uid] = it
            top.setExpanded(u == model.root or len(uni.cells) < 12)
        # materials
        counts: dict[int, list] = {}
        for c in model.cell_list:
            if c.is_leaf and not c.graveyard:
                counts.setdefault(c.material, []).append(c)
        for mid in sorted(counts):
            cells = counts[mid]
            mat = model.materials.get(mid)
            dens = ""
            ds = sorted({c.density for c in cells if c.density is not None})
            if ds:
                dens = f"{ds[0]:g}" if len(ds) == 1 else f"{ds[0]:g} … {ds[-1]:g}"
            it = QTreeWidgetItem([model.material_name(mid), str(len(cells)), dens])
            it.setIcon(0, swatch(colors[cells[0].uid]))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked if any(visible[c.uid] for c in cells) else Qt.Unchecked)
            it.setData(0, UID_ROLE, mid)
            if mat is not None and mat.composition:
                it.setToolTip(0, mat.composition[:500])
            self.mats.addTopLevelItem(it)
            self._mat_items[mid] = it
        self._updating = False

    def refresh(self, colors, visible):
        """Update check boxes and swatches without rebuilding the tree."""
        if self.model is None:
            return
        self.colors = colors
        self._updating = True
        for uid, it in self._items.items():
            c = self.model.cell_list[uid]
            if c.is_leaf:
                it.setCheckState(0, Qt.Checked if visible[uid] else Qt.Unchecked)
                it.setIcon(0, swatch(colors[uid]))
        for mid, it in self._mat_items.items():
            uids = [c.uid for c in self.model.cell_list if c.material == mid and c.is_leaf and not c.graveyard]
            if uids:
                it.setIcon(0, swatch(colors[uids[0]]))
                n = sum(bool(visible[u]) for u in uids)
                it.setCheckState(0, Qt.Checked if n == len(uids) else (Qt.PartiallyChecked if n else Qt.Unchecked))
        self._updating = False

    def select_uid(self, uid: int):
        it = self._items.get(uid)
        if it is None:
            self.tree.clearSelection()
            return
        self._updating = True
        self.tabs.setCurrentIndex(0)
        self.tree.setCurrentItem(it)
        self.tree.scrollToItem(it)
        self._updating = False

    # ------------------------------------------------------------------
    def _item_changed(self, item, col):
        if self._updating or col != 0:
            return
        if item.data(0, KIND_ROLE) == "cell":
            uid = item.data(0, UID_ROLE)
            self.visibility_edited.emit({uid: item.checkState(0) == Qt.Checked})
        elif item.data(0, KIND_ROLE) == "universe":
            # Qt propagates the tristate to the children; collect them
            state = item.checkState(0)
            if state == Qt.PartiallyChecked:
                return
            edits = {}
            for k in range(item.childCount()):
                ch = item.child(k)
                if ch.data(0, KIND_ROLE) == "cell" and (ch.flags() & Qt.ItemIsUserCheckable):
                    edits[ch.data(0, UID_ROLE)] = state == Qt.Checked
            if edits:
                self.visibility_edited.emit(edits)

    def _mat_changed(self, item, col):
        if self._updating or col != 0:
            return
        mid = item.data(0, UID_ROLE)
        state = item.checkState(0) == Qt.Checked
        edits = {c.uid: state for c in self.model.cell_list if c.material == mid and c.is_leaf and not c.graveyard}
        self.visibility_edited.emit(edits)

    def _current_changed(self, cur, prev):
        if self._updating or cur is None:
            return
        if cur.data(0, KIND_ROLE) == "cell":
            self.selected.emit(int(cur.data(0, UID_ROLE)))

    def _double_clicked(self, item, col):
        if item.data(0, KIND_ROLE) == "cell":
            self.activated.emit(int(item.data(0, UID_ROLE)))

    def _context_menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is None or it.data(0, KIND_ROLE) != "cell":
            return
        uid = int(it.data(0, UID_ROLE))
        m = QMenu(self)
        for text, act, ic in (
            ("Isolate (show only this cell)", "isolate", "isolate"),
            ("Hide", "hide", "eye_off"),
            ("Show", "show", "eye"),
            ("Show only this material", "only_material", "palette"),
            ("Hide this material", "hide_material", "eye_off"),
            ("Zoom to cell", "zoom", "target"),
            ("Copy cell card", "copy", "info"),
        ):
            a = m.addAction(icon(ic), text)
            a.triggered.connect(lambda _=False, x=act: self.request.emit(x, uid))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _filter(self, text):
        t = text.strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            any_vis = False
            for k in range(top.childCount()):
                ch = top.child(k)
                show = not t or any(t in ch.text(c).lower() for c in range(2))
                ch.setHidden(not show)
                any_vis |= show
            top.setHidden(not any_vis and bool(t))
            if t and any_vis:
                top.setExpanded(True)
        for i in range(self.mats.topLevelItemCount()):
            it = self.mats.topLevelItem(i)
            it.setHidden(bool(t) and t not in it.text(0).lower())


# ======================================================================
class ControlsPanel(QScrollArea):
    """All the knobs. Emits ``changed(name, value)``."""

    changed = Signal(str, object)
    action = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(10, 6, 10, 10)
        lay.setSpacing(4)

        # ---------------- selection
        g = QGroupBox("Selection")
        gl = QVBoxLayout(g)
        self.sel_title = QLabel("Click a cell in 3D, in the slice or in the tree")
        self.sel_title.setWordWrap(True)
        self.sel_title.setStyleSheet("font-weight: 700;")
        gl.addWidget(self.sel_title)
        self.sel_body = QLabel("")
        self.sel_body.setObjectName("Muted")
        self.sel_body.setWordWrap(True)
        self.sel_body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gl.addWidget(self.sel_body)
        row = QHBoxLayout()
        for text, act, ic in (("Hide", "sel_hide", "eye_off"), ("Isolate", "sel_isolate", "isolate"), ("Zoom", "sel_zoom", "target")):
            b = QPushButton(icon(ic), text)
            b.clicked.connect(lambda _=False, a=act: self.action.emit(a))
            row.addWidget(b)
        gl.addLayout(row)
        lay.addWidget(g)

        # ---------------- appearance
        g = QGroupBox("Appearance")
        fl = QFormLayout(g)
        fl.setLabelAlignment(Qt.AlignRight)
        self.scheme = QComboBox()
        self.scheme.addItems(SCHEMES)
        self.scheme.setCurrentText("Realistic")
        self.scheme.currentTextChanged.connect(lambda v: self.changed.emit("scheme", v))
        fl.addRow("Colour by", self.scheme)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(5, 100)
        self.opacity.setValue(100)
        self.opacity.valueChanged.connect(lambda v: self.changed.emit("opacity", v / 100.0))
        fl.addRow("Opacity", self.opacity)
        self.background = QComboBox()
        self.background.addItems(list(BACKGROUNDS))
        self.background.currentTextChanged.connect(lambda v: self.changed.emit("background", v))
        fl.addRow("Background", self.background)
        grid = QGridLayout()
        self.cb_void = QCheckBox("Void cells")
        self.cb_void.toggled.connect(lambda v: self.changed.emit("show_void", v))
        self.cb_axes = QCheckBox("Axes")
        self.cb_axes.setChecked(True)
        self.cb_axes.toggled.connect(lambda v: self.changed.emit("axes", v))
        self.cb_outline = QCheckBox("Bounding box")
        self.cb_outline.toggled.connect(lambda v: self.changed.emit("outline", v))
        self.cb_parallel = QCheckBox("Orthographic")
        self.cb_parallel.toggled.connect(lambda v: self.changed.emit("parallel", v))
        self.cb_ssao = QCheckBox("Ambient occlusion")
        self.cb_ssao.setToolTip("Screen-space ambient occlusion: deeper, more realistic shading (needs a decent GPU)")
        self.cb_ssao.toggled.connect(lambda v: self.changed.emit("ssao", v))
        for k, w in enumerate((self.cb_void, self.cb_axes, self.cb_outline, self.cb_parallel, self.cb_ssao)):
            grid.addWidget(w, k // 2, k % 2)
        fl.addRow(grid)
        lay.addWidget(g)

        # ---------------- cut-away
        g = QGroupBox("Cut-away")
        vl = QVBoxLayout(g)
        self.cb_clip = QCheckBox("Cut the model open")
        self.cb_clip.toggled.connect(lambda v: self.changed.emit("clip", v))
        vl.addWidget(self.cb_clip)
        hl = QHBoxLayout()
        hl.addWidget(QLabel("Normal"))
        self.clip_axis = QButtonGroup(self)
        for k, n in enumerate("XYZ"):
            r = QRadioButton(n)
            self.clip_axis.addButton(r, k)
            hl.addWidget(r)
        self.clip_axis.button(1).setChecked(True)
        self.clip_axis.idClicked.connect(lambda k: self.changed.emit("clip_axis", k))
        self.cb_flip = QCheckBox("Flip")
        self.cb_flip.toggled.connect(lambda v: self.changed.emit("clip_flip", v))
        hl.addStretch(1)
        hl.addWidget(self.cb_flip)
        vl.addLayout(hl)
        hl = QHBoxLayout()
        self.clip_slider = QSlider(Qt.Horizontal)
        self.clip_slider.setRange(0, 1000)
        self.clip_slider.setValue(500)
        self.clip_slider.valueChanged.connect(lambda v: self.changed.emit("clip_slider", v / 1000.0))
        hl.addWidget(self.clip_slider, 1)
        self.clip_spin = QDoubleSpinBox()
        self.clip_spin.setDecimals(2)
        self.clip_spin.setRange(-1e9, 1e9)
        self.clip_spin.setSuffix(" cm")
        self.clip_spin.setKeyboardTracking(False)
        self.clip_spin.valueChanged.connect(lambda v: self.changed.emit("clip_pos", v))
        hl.addWidget(self.clip_spin)
        vl.addLayout(hl)
        self.cb_cap = QCheckBox("Solid cap (exact slice on the cut)")
        self.cb_cap.setChecked(True)
        self.cb_cap.toggled.connect(lambda v: self.changed.emit("cap", v))
        vl.addWidget(self.cb_cap)
        self.cb_sync = QCheckBox("Link with the 2D slice")
        self.cb_sync.setChecked(True)
        self.cb_sync.toggled.connect(lambda v: self.changed.emit("sync", v))
        vl.addWidget(self.cb_sync)
        lay.addWidget(g)

        # ---------------- 3D mesh
        g = QGroupBox("3D surfaces")
        fl = QFormLayout(g)
        fl.setLabelAlignment(Qt.AlignRight)
        self.quality = QComboBox()
        for name, n in QUALITY_PRESETS.items():
            self.quality.addItem(f"{name}  ({n / 1e6:.1f} M voxels)", name)
        self.quality.setCurrentIndex(1)
        fl.addRow("Quality", self.quality)
        self.smoothing = QSlider(Qt.Horizontal)
        self.smoothing.setRange(0, 40)
        self.smoothing.setValue(16)
        fl.addRow("Smoothing", self.smoothing)
        self.cb_snap = QCheckBox("Snap to exact surfaces")
        self.cb_snap.setChecked(True)
        self.cb_snap.setToolTip("Move every vertex onto the true CSG boundary (slower, much more accurate)")
        fl.addRow(self.cb_snap)
        self.cb_roi = QCheckBox("Region of interest")
        self.cb_roi.setToolTip("Mesh only a box (finer detail for the same number of voxels)")
        fl.addRow(self.cb_roi)
        roi = QGridLayout()
        self.roi = []
        for i, ax in enumerate("xyz"):
            roi.addWidget(QLabel(ax), i, 0)
            pair = []
            for j in range(2):
                s = QDoubleSpinBox()
                s.setRange(-1e9, 1e9)
                s.setDecimals(2)
                s.setEnabled(False)
                roi.addWidget(s, i, 1 + j)
                pair.append(s)
            self.roi.append(pair)
        self.cb_roi.toggled.connect(lambda v: [s.setEnabled(v) for p in self.roi for s in p])
        fl.addRow(roi)
        b = QPushButton(icon("build", "#0B2540"), "  Rebuild 3D")
        b.setObjectName("Primary")
        b.clicked.connect(lambda: self.action.emit("rebuild"))
        fl.addRow(b)
        lay.addWidget(g)

        # ---------------- tallies
        g = QGroupBox("Mesh tally results")
        fl = QFormLayout(g)
        b = QPushButton(icon("heat"), "Load meshtal…")
        b.clicked.connect(lambda: self.action.emit("load_tally"))
        fl.addRow(b)
        self.tally = QComboBox()
        self.tally.addItem("— none —", None)
        self.tally.currentIndexChanged.connect(lambda i: self.changed.emit("tally", self.tally.currentData()))
        fl.addRow("Tally", self.tally)
        self.cb_tally3d = QCheckBox("Show voxels in 3D")
        self.cb_tally3d.setChecked(True)
        self.cb_tally3d.toggled.connect(lambda v: self.changed.emit("tally3d", v))
        fl.addRow(self.cb_tally3d)
        self.tally_opacity = QSlider(Qt.Horizontal)
        self.tally_opacity.setRange(5, 100)
        self.tally_opacity.setValue(35)
        self.tally_opacity.valueChanged.connect(lambda v: self.changed.emit("tally_opacity", v / 100.0))
        fl.addRow("Opacity", self.tally_opacity)
        lay.addWidget(g)
        lay.addStretch(1)

    # ------------------------------------------------------------------
    def mesh_settings(self):
        from ..geometry.bbox import BBox
        from ..render.scene import MeshSettings

        box = None
        if self.cb_roi.isChecked():
            lo = [self.roi[i][0].value() for i in range(3)]
            hi = [self.roi[i][1].value() for i in range(3)]
            if all(h > l for l, h in zip(lo, hi)):
                box = BBox(lo, hi)
        return MeshSettings(
            quality=self.quality.currentData(),
            smoothing=self.smoothing.value(),
            snap=self.cb_snap.isChecked(),
            box=box,
        )

    def set_bounds(self, box):
        for i in range(3):
            for j, v in enumerate((box.lo[i], box.hi[i])):
                self.roi[i][j].blockSignals(True)
                self.roi[i][j].setValue(float(v))
                self.roi[i][j].blockSignals(False)

    def set_clip_pos(self, pos: float, frac: float):
        for w, v in ((self.clip_spin, pos), (self.clip_slider, int(round(frac * 1000)))):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)

    def show_selection(self, title: str, body: str):
        self.sel_title.setText(title)
        self.sel_body.setText(body)
